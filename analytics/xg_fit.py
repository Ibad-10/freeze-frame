"""Fit a logistic xG model on StatsBomb open data shots.

python xg_fit.py  -> writes xg_coef.json (and caches shots in cache/sb_shots.parquet)

Features (pitch metres, StatsBomb 120x80 yards scaled to 105x68 as in the app):
distance to goal centre, goal-mouth angle (radians), header, other body part.
Open-play shots only (no penalties, free kicks or corners). Train on three tournaments,
test on a held-out one; compare with StatsBomb's own shot_statsbomb_xg on the same shots.
"""
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests
from scipy.optimize import minimize
from scipy.stats import rankdata

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
GOAL_HALF = 3.66
# (competition_id, season_id, label). Free StatsBomb open data.
TRAIN = [(43, 3, "FIFA World Cup 2018"), (55, 43, "UEFA Euro 2020"), (55, 282, "UEFA Euro 2024")]
TEST = [(43, 106, "FIFA World Cup 2022")]
FEATURES = ["distance_m", "angle_rad", "is_head", "is_other_body"]


def _get(url):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.json()


def _shots(match_id, label):
    rows = []
    for e in _get(f"{BASE}/events/{match_id}.json"):
        if e.get("type", {}).get("name") != "Shot":
            continue
        s = e["shot"]
        x, y = e["location"][:2]
        rows.append({"match_id": match_id, "competition": label, "x_sb": x, "y_sb": y,
                     "shot_type": s.get("type", {}).get("name"), "body_part": s.get("body_part", {}).get("name"),
                     "outcome": s.get("outcome", {}).get("name"), "statsbomb_xg": s.get("statsbomb_xg")})
    return rows


def fetch():
    path = os.path.join(CACHE, "sb_shots.parquet")
    if os.path.exists(path):
        return pd.read_parquet(path)
    jobs = []
    for cid, sid, label in TRAIN + TEST:
        jobs += [(m["match_id"], label) for m in _get(f"{BASE}/matches/{cid}/{sid}.json")]
    with ThreadPoolExecutor(16) as ex:
        rows = [r for rs in ex.map(lambda j: _shots(*j), jobs) for r in rs]
    df = pd.DataFrame(rows)
    os.makedirs(CACHE, exist_ok=True)
    df.to_parquet(path)
    return df


def features(df):
    """Same geometry as models/pc_core.xg: metres, goal at x=105, goal mouth +-3.66 m."""
    x = df.x_sb.to_numpy() * 105.0 / 120.0
    y = df.y_sb.to_numpy() * 68.0 / 80.0
    dx = np.abs(105.0 - x)
    dy = y - 34.0
    out = pd.DataFrame(index=df.index)
    out["distance_m"] = np.sqrt(dx * dx + dy * dy).clip(0.5)
    out["angle_rad"] = np.abs(np.arctan2(dy + GOAL_HALF, dx) - np.arctan2(dy - GOAL_HALF, dx)).clip(0, math.pi)
    out["is_head"] = (df.body_part == "Head").astype(float)
    out["is_other_body"] = (df.body_part == "Other").astype(float)
    return out


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


def logit_fit(X, y):
    """Unpenalised maximum-likelihood logistic regression (L-BFGS, analytic gradient)."""
    X1 = np.column_stack([np.ones(len(X)), np.asarray(X, float)])
    y = np.asarray(y, float)

    def nll(b):
        z = X1 @ b
        return float(np.sum(np.logaddexp(0.0, z) - y * z)), X1.T @ (sigmoid(z) - y)

    res = minimize(nll, np.zeros(X1.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 5000, "gtol": 1e-8})
    assert res.success, res.message
    return res.x[0], res.x[1:]


def auc(y, p):
    """Mann-Whitney U / (n_pos * n_neg), ties counted half."""
    y = np.asarray(y, bool)
    r = rankdata(p)
    n1, n0 = y.sum(), (~y).sum()
    return (r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def scores(y, p):
    y, p = np.asarray(y, float), np.clip(np.asarray(p, float), 1e-12, 1 - 1e-12)
    ll = -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))
    return {"auc": round(float(auc(y, p)), 4), "brier": round(float(np.mean((p - y) ** 2)), 4),
            "log_loss": round(float(ll), 4), "mean_pred": round(float(np.mean(p)), 4)}


def old_xg(f):
    """The illustrative coefficients currently in pc_core.xg, for comparison."""
    return 1.0 / (1.0 + np.exp(-(-1.745 + 1.338 * f.angle_rad - 0.110 * f.distance_m)))


def fit(df=None):
    df = fetch() if df is None else df
    df = df[(df.shot_type == "Open Play") & df.statsbomb_xg.notna()].copy()
    df["goal"] = (df.outcome == "Goal").astype(int)
    f = features(df)
    test_labels = {t[2] for t in TEST}
    te = df.competition.isin(test_labels).to_numpy()
    b0, b = logit_fit(f[FEATURES][~te], df.goal[~te])
    p = sigmoid(b0 + f[FEATURES][te].to_numpy() @ b)
    y = df.goal[te].to_numpy()
    coef = dict(zip(FEATURES, (round(float(c), 5) for c in b)))
    fb0, fb = logit_fit(f[FEATURES], df.goal)
    out = {
        "model": "logistic regression, logit = intercept + sum(coef * feature)",
        "data": "StatsBomb open data, open-play shots",
        "train": [t[2] for t in TRAIN], "test": [t[2] for t in TEST],
        "n_train": int((~te).sum()), "n_test": int(te.sum()), "goal_rate_test": round(float(y.mean()), 4),
        "features": {"distance_m": "metres to goal centre", "angle_rad": "goal-mouth angle, goal 7.32 m wide",
                     "is_head": "1 if header", "is_other_body": "1 if other body part (not foot, not head)"},
        "intercept": round(float(b0), 5), "coef": coef,
        "test_scores": {"ours": scores(y, p), "statsbomb_xg": scores(y, df.statsbomb_xg[te].to_numpy()),
                        "old_illustrative_pc_core": scores(y, old_xg(f[te]))},
        "corr_with_statsbomb_xg_test": round(float(np.corrcoef(p, df.statsbomb_xg[te])[0, 1]), 4),
        "all_data_fit": {"n": int(len(df)), "intercept": round(float(fb0), 5),
                         "coef": dict(zip(FEATURES, (round(float(c), 5) for c in fb)))},
        "note": "Use all_data_fit in the app. For real StatsBomb shots show shot_statsbomb_xg directly.",
    }
    with open(os.path.join(HERE, "xg_coef.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps(fit(), indent=1))
