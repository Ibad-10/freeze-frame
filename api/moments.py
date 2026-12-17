"""Moment detector. Three detectors over the frame store, ranked by score, written to the `moments` table.

Conventions: home attacks towards x=105, away towards x=0. "Goal-side of the ball" for a team means
between the ball and that team's own goal.
"""
import json
import logging
import threading

import numpy as np
import pandas as pd

import config
import ch
import data

log = logging.getLogger("moments")

POSS_RADIUS = 3.0
HOLD_TICKS = 10
GAP_MIN = 10.0
PRESS_RADIUS = 5.0
PRESS_WINDOW = 50
VERSION = 4


def own_goal_x(team: str) -> float:
    return 0.0 if team == "home" else 105.0


def goal_side(team: str, x, ball_x):
    return x < ball_x if team == "home" else x > ball_x


def other(team: str) -> str:
    return "away" if team == "home" else "home"


def goalkeepers(st: data.Store) -> dict:
    df = st.df.groupby(["team", "id"])["x"].mean().reset_index()
    gk = {}
    for team in ("home", "away"):
        d = df[df["team"] == team]
        if d.empty:
            continue
        gk[team] = d.loc[d["x"].idxmin() if team == "home" else d["x"].idxmax(), "id"]
    return gk


NON_PLAY = {"Starting XI", "Half Start", "Half End", "Tactical Shift", "Substitution", "Injury Stoppage",
            "Referee Ball-Drop", "Bad Behaviour", "Player Off", "Player On"}


def possession_changes(st: data.Store) -> list:
    """[(tick index, losing team, winning team, carrier id)] for possession switches that hold >= 1 s."""
    cols, teams, X, Y, S, BX, BY = st.matrices()
    out = []
    ev = st.events
    if ev is not None and "possession_team" in ev.columns:
        e = ev[~ev["type"].isin(NON_PLAY) & ev["possession_team"].notna()].sort_values("t")
        e = e.assign(pside=np.where(e["possession_team"] == e.loc[e["side"] == "home", "team"].mode().iloc[0], "home", "away"))
        prev_side, prev_t = None, None
        rows = e[["t", "pside", "pid", "team", "possession"]].to_numpy()
        for k, (t, side, pid, team, poss) in enumerate(rows):
            if prev_side is not None and side != prev_side:
                nxt = next((r[0] for r in rows[k:] if r[1] != side), st.t1)
                carrier = next((r[2] for r in rows[k:k + 4] if r[1] == side and isinstance(r[2], str) and r[2] in st.pinfo), None)
                if nxt - t >= 1.0 and carrier:
                    out.append((st.tick_index(float(t)), prev_side, side, carrier))
            prev_side = side
        return out
    D = np.hypot(X - BX[:, None], Y - BY[:, None])
    D = np.where(np.isnan(D), np.inf, D)
    j = np.argmin(D, axis=1)
    d = D[np.arange(len(j)), j]
    held = d <= POSS_RADIUS
    team_now = np.where(held, teams[j], "")
    cur, cur_i = "", -1
    for i in np.flatnonzero(held):
        tm = team_now[i]
        if tm != cur:
            if cur and np.all(team_now[i:i + HOLD_TICKS][held[i:i + HOLD_TICKS]] == tm) and held[i:i + HOLD_TICKS].sum() >= 3:
                out.append((int(i), cur, tm, cols[j[i]]))
            cur = tm
    return out


# ---- pure geometry (shared with the verifier) ------------------------------------------------
def rest_defence(rows: pd.DataFrame, ball: dict, losing: str, gk: dict) -> dict:
    out = rows[(rows["team"] != "ball")]
    ours = out[(out["team"] == losing) & (out["id"] != gk.get(losing))]
    theirs = out[(out["team"] == other(losing)) & (out["id"] != gk.get(other(losing)))]
    behind = ours[goal_side(losing, ours["x"], ball["x"])]
    ahead = theirs[goal_side(losing, theirs["x"], ball["x"]) & goal_side(losing, theirs["x"], 52.5)]
    return dict(behind=int(len(behind)), attackers=int(len(ahead)), behind_ids=list(behind["id"]),
                attacker_ids=list(ahead["id"]))


def back_line(rows: pd.DataFrame, defending: str, gk: dict, n: int = 4) -> pd.DataFrame:
    d = rows[(rows["team"] == defending) & (rows["id"] != gk.get(defending))]
    d = d.sort_values("x", ascending=(defending == "home")).head(n)
    return d.sort_values("y")


def line_gap(rows: pd.DataFrame, defending: str, gk: dict) -> dict:
    bl = back_line(rows, defending, gk)
    if len(bl) < 2:
        return {}
    deep = bl["x"].min() if defending == "home" else bl["x"].max()
    bl = bl[(bl["x"] - deep).abs() <= 15.0]
    if len(bl) < 2:
        return {}
    ys = bl["y"].to_numpy()
    xs = bl["x"].to_numpy()
    gaps = np.hypot(np.diff(xs), np.diff(ys))
    j = int(np.argmax(gaps))
    a, b = bl.iloc[j], bl.iloc[j + 1]
    line_x = float(xs.min() if defending == "home" else xs.max())
    att = rows[(rows["team"] == other(defending)) & (rows["id"] != gk.get(other(defending)))]
    level = att[(att["x"] <= line_x + 1.0) if defending == "home" else (att["x"] >= line_x - 1.0)]
    runner = None
    if not level.empty:
        mid_y = (a["y"] + b["y"]) / 2
        r = level.iloc[int(np.argmin(np.abs(level["y"].to_numpy() - mid_y)))]
        runner = dict(id=r["id"], speed=float(r["speed"]), x=float(r["x"]), y=float(r["y"]))
    return dict(gap_m=float(gaps[j]), pair=[a["id"], b["id"]], line_x=line_x, line_ids=list(bl["id"]), runner=runner)


def pressers(rows: pd.DataFrame, carrier: str, pressing_team: str) -> list:
    c = rows[rows["id"] == carrier]
    if c.empty:
        return []
    cx, cy = float(c["x"].iloc[0]), float(c["y"].iloc[0])
    p = rows[rows["team"] == pressing_team]
    d = np.hypot(p["x"] - cx, p["y"] - cy)
    return list(p[d <= PRESS_RADIUS]["id"])


# ---- detection -----------------------------------------------------------------------------
def _rows_at_index(st, i):
    ids, tm, x, y, sp = st.arrays_at_index(i)
    return pd.DataFrame(dict(id=ids, team=tm, x=x, y=y, speed=sp))


def defenders_mask(st, cols, teams, defending, gkid):
    pos = st.positions
    if pos:
        m = np.array([teams[k] == defending and "Back" in pos.get(c, "") for k, c in enumerate(cols)])
        if m.sum() >= 3:
            return m, True
    return np.array([teams[k] == defending and c != gkid for k, c in enumerate(cols)]), False


def _gap_at(st, i, defending, cols, teams, X, Y, S, gk, masks):
    m, by_pos = masks[defending]
    x, y = X[i], Y[i]
    idx = np.flatnonzero(m & ~np.isnan(x))
    if len(idx) < 3:
        return None
    if not by_pos:
        idx = idx[np.argsort(x[idx] if defending == "home" else -x[idx])][:4]
    deep = x[idx].min() if defending == "home" else x[idx].max()
    idx = idx[np.abs(x[idx] - deep) <= 15.0]
    if len(idx) < 3:
        return None
    idx = idx[np.argsort(y[idx])]
    gaps = np.hypot(np.diff(x[idx]), np.diff(y[idx]))
    g = int(np.argmax(gaps))
    if not (GAP_MIN < gaps[g] <= 30.0):
        return None
    a, b = idx[g], idx[g + 1]
    opp = other(defending)
    att = np.flatnonzero((teams == opp) & ~np.isnan(x) & (np.array(cols) != gk.get(opp)))
    lvl = att[(x[att] <= deep + 1.0) if defending == "home" else (x[att] >= deep - 1.0)]
    lo, hi = min(y[a], y[b]) - 2, max(y[a], y[b]) + 2
    lvl = lvl[(y[lvl] >= lo) & (y[lvl] <= hi) & (np.nan_to_num(S[i][lvl]) <= 10.0)]
    if len(lvl) == 0:
        return None
    r = lvl[int(np.argmax(np.nan_to_num(S[i][lvl])))]
    return dict(gap_m=float(gaps[g]), pair=[cols[a], cols[b]], line_x=float(deep), line_ids=[cols[k] for k in idx],
                runner=dict(id=cols[r], speed=float(np.nan_to_num(S[i][r])), x=float(x[r]), y=float(y[r])))


def detect(st: data.Store) -> list:
    cols, teams, X, Y, S, BX, BY = st.matrices()
    colarr = np.array(cols)
    gk = goalkeepers(st)
    cands = []
    for i, prev, new, carrier in possession_changes(st):
        t = st.ticks[i] / 10
        rows = _rows_at_index(st, i)
        ball = dict(x=float(BX[i]), y=float(BY[i]))
        rd = rest_defence(rows, ball, prev, gk)
        in_attacking_half = ball["x"] > 52.5 if prev == "home" else ball["x"] < 52.5
        if in_attacking_half and rd["attackers"] >= 2 and rd["attackers"] >= rd["behind"] - 1:
            cands.append(dict(kind="rest_defence", t=t, team=prev, score=3.0 + rd["attackers"] - rd["behind"],
                              facts=dict(losing=prev, **rd),
                              title=f"Ball lost: {rd['behind']} behind the ball v {rd['attackers']} attackers"))
        if carrier not in cols:
            continue
        c = cols.index(carrier)
        sl = slice(i, min(i + PRESS_WINDOW + 1, len(st.ticks)))
        pm = (teams == prev)
        d = np.hypot(X[sl][:, pm] - X[sl, c][:, None], Y[sl][:, pm] - Y[sl, c][:, None])
        near = np.nan_to_num(d, nan=99) <= PRESS_RADIUS
        counts = near.sum(axis=1)
        best = int(counts.max()) if len(counts) else 0
        if best >= 2:
            first = int(np.argmax(counts > 0))
            ids_seen = sorted(set(colarr[pm][near.any(axis=0)]))
            fs = round(first / 10, 1)
            cands.append(dict(kind="counter_press", t=t, team=prev, score=2.0 + best - 0.3 * fs,
                              facts=dict(pressing=prev, carrier=carrier, n_pressers=best, first_s=fs,
                                         presser_ids=ids_seen, window_s=PRESS_WINDOW / 10),
                              title=f"Counter-press: {best} players on the ball within 5 s"))
    # possession per tick for the gap detector (who is attacking)
    poss = np.full(len(st.ticks), "", dtype=object)
    ch_list = possession_changes(st)
    for (i, _, new, _), nxt in zip(ch_list, ch_list[1:] + [(len(st.ticks), None, None, None)]):
        poss[i:nxt[0]] = new
    masks = {tm: defenders_mask(st, cols, teams, tm, gk.get(tm)) for tm in ("home", "away")}
    for i in range(0, len(st.ticks), 5):
        if not poss[i]:
            continue
        defending = other(poss[i])
        if (BX[i] > 52.5) if defending == "home" else (BX[i] < 52.5):
            continue
        g = _gap_at(st, i, defending, cols, teams, X, Y, S, gk, masks)
        if g:
            cands.append(dict(kind="line_gap", t=st.ticks[i] / 10, team=defending,
                              score=g["gap_m"] / 5 + g["runner"]["speed"] / 2,
                              facts=dict(defending=defending, **g),
                              title=f"{g['gap_m']:.1f} m gap in the back line, runner level"))
    return cands


def rank(cands: list, per_kind: int = 6, top: int = 16, window: float = 25.0) -> list:
    kept = []
    for kind in ("line_gap", "rest_defence", "counter_press"):
        n = 0
        for c in sorted([c for c in cands if c["kind"] == kind], key=lambda c: -c["score"]):
            if n >= per_kind:
                break
            if all(abs(c["t"] - k["t"]) > window for k in kept):
                kept.append(c)
                n += 1
    kept = sorted(kept, key=lambda c: -c["score"])[:top]
    for c in kept:
        c["moment_id"] = f"m_{c['kind']}_{int(round(c['t'] * 10))}"
        c["score"] = round(float(c["score"]), 3)
    return sorted(kept, key=lambda c: c["t"])


_cache = {}
_lock = threading.Lock()


def _cache_file(st):
    return config.CACHE / f"moments_{st.source}_{st.match_id}.json"


def compute(st: data.Store = None, force: bool = False) -> list:
    st = st or data.store()
    key = (st.source, st.match_id, len(st.ticks))
    with _lock:
        if not force and key in _cache:
            return _cache[key]
        f = _cache_file(st)
        if not force and f.exists():
            got = json.loads(f.read_text())
            if got.get("n_ticks") == len(st.ticks) and got.get("version") == VERSION:
                _cache[key] = got["moments"]
                return got["moments"]
        ms = rank(detect(st))
        f.write_text(json.dumps(dict(n_ticks=len(st.ticks), version=VERSION, moments=ms), default=str))
        _cache[key] = ms
    store_moments(st, ms)
    log.info("detected %d moments (%s)", len(ms), ", ".join(sorted({m['kind'] for m in ms})))
    return ms


def store_moments(st, ms):
    if not ch.enabled() or not ms:
        return
    df = pd.DataFrame([dict(match_id=st.match_id, moment_id=m["moment_id"], t=m["t"], kind=m["kind"], title=m["title"],
                            score=m["score"], team=m["team"], facts=json.dumps(m["facts"], default=str),
                            source=st.source) for m in ms])
    try:
        ch.command(f"ALTER TABLE moments DELETE WHERE match_id = '{st.match_id}'", tag="moments")
    except Exception:  # noqa: BLE001
        pass
    ch.insert_df("moments", df)


def get(moment_id: str):
    for m in compute():
        if m["moment_id"] == moment_id:
            return m
    return None


def index() -> list:
    return [dict(moment_id=m["moment_id"], t=m["t"], kind=m["kind"], title=m["title"]) for m in compute()]
