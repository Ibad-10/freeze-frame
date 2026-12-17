"""Candidate moments computed from the data -> out/moment_candidates.json (input for a curated moment list).

- goals and shots (StatsBomb events)
- biggest back-line gaps (same definition as v_backline), sampled at 1 Hz, best tick per 5-minute window,
  only while the ball is in the defending team's half
- possession losses where the losing team is outnumbered or level in its own half (same definition as v_rest_defence)
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from reference_checks import backline, rest_defence

OUT = Path(__file__).parent / "out"


def clock(t):
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def gaps(fr, ball, mid, top=12):
    fr = fr[np.isclose(fr.t % 1.0, 0) | np.isclose(fr.t % 1.0, 1.0)]
    ball = ball.set_index(np.round(ball.t, 1))
    rows = []
    for t, ft in fr.groupby("t"):
        if round(t, 1) not in ball.index:
            continue
        bx = float(ball.loc[round(t, 1), "x"])
        for team in ("home", "away"):
            if (team == "home" and bx > 52.5) or (team == "away" and bx < 52.5):
                continue
            r = backline(ft, team)
            if r:
                vis = int(ft[ft.id.isin(r["back4_ids"])].get("visible", pd.Series(True, index=ft.index)).sum())
                rows.append(dict(match_id=mid, t=float(t), clock=clock(t), kind="line_gap", team=team, ball_x=bx,
                                 max_gap_m=r["max_gap_m"], refs=[r["gap_a_id"], r["gap_b_id"]],
                                 line_height_m=r["line_height_m"], back4_visible=vis))
    df = pd.DataFrame(rows)
    if df.empty:
        return []
    df["w"] = (df.t // 300).astype(int)
    best = df.loc[df.groupby("w").max_gap_m.idxmax()].sort_values("max_gap_m", ascending=False).head(top)
    return best.drop(columns="w").sort_values("t").to_dict("records")


def losses(fr, loss_rows, mid):
    out = []
    for r in loss_rows.itertuples():
        tick = round(r.t * 10) / 10
        ft = fr[np.isclose(fr.t, tick)]
        if ft.empty:
            continue
        d = rest_defence(ft, r.losing, r.x)
        if d["attackers_goal_side"] >= max(d["rest_defenders"], 1):
            out.append(dict(match_id=mid, t=float(r.t), clock=clock(r.t), kind="rest_defence",
                            ball_x=round(float(r.x), 2), ball_y=round(float(r.y), 2), **d))
    return out


def main():
    res = {"note": "Computed from data by moment_candidates.py. StatsBomb positions are pseudo-tracking estimates.",
           "goals_shots": [], "line_gap": [], "rest_defence": []}
    ev = pd.read_parquet(OUT / "sb_events.parquet")
    for r in ev[ev.type == "Shot"].itertuples():
        res["goals_shots"].append(dict(match_id="3943043", t=float(r.t), clock=clock(r.t), team=r.team_side,
                                       ref=r.pid, player=r.player_name, outcome=r.outcome,
                                       xg=None if pd.isna(r.xg) else round(float(r.xg), 3)))

    mf, mb = pd.read_parquet(OUT / "metrica_frames.parquet"), pd.read_parquet(OUT / "metrica_ball.parquet")
    sf, sbb = pd.read_parquet(OUT / "sb_frames.parquet"), pd.read_parquet(OUT / "sb_ball.parquet")
    res["line_gap"] = gaps(mf, mb, "metrica_game1") + gaps(sf, sbb, "3943043")

    me = pd.read_parquet(OUT / "metrica_events.parquet")
    ml = me[(me.type == "BALL LOST") & me.x.notna()].rename(columns={"team": "losing"})
    e = ev[(ev.possession_side != "") & ev.x.notna()].sort_values(["t", "idx"])
    e = e.assign(prev=e.possession_side.shift(1))
    sl = e[e.prev.notna() & (e.possession_side != e.prev)].rename(columns={"prev": "losing"})
    res["rest_defence"] = losses(mf, ml, "metrica_game1") + losses(sf, sl, "3943043")

    (OUT / "moment_candidates.json").write_text(json.dumps(res, indent=1, default=str), "utf-8")
    print({k: len(v) for k, v in res.items() if isinstance(v, list)})
    for k in ("line_gap", "rest_defence"):
        for r in res[k][:4]:
            print(k, {kk: r[kk] for kk in ("match_id", "clock") if kk in r},
                  r.get("max_gap_m", r.get("label")), r.get("refs", r.get("rest_ids")))


if __name__ == "__main__":
    main()
