"""Pandas re-implementation of the metrics.sql views for a few sample ticks -> out/reference_checks.json.

Whoever runs the SQL can compare, e.g.:
  SELECT * FROM team_shape_at(mid = 'metrica_game1', t = 630.0)
against the matching entry here. Same definitions as metrics.sql.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "out"


def backline(fr_t: pd.DataFrame, team: str):
    p = fr_t[fr_t.team == team].copy()
    if len(p) < 5:
        return None
    p["depth"] = p.x if team == "home" else 105 - p.x
    p = p.sort_values("depth", kind="stable")
    gk = p.iloc[0].id
    b = p.iloc[1:5].sort_values("y", kind="stable")
    gaps = np.hypot(np.diff(b.x.to_numpy()), np.diff(b.y.to_numpy()))
    i = int(np.argmax(gaps))
    return dict(team=team, gk_id=gk, back4_ids=b.id.tolist(), line_height_m=round(float(b.depth.mean()), 2),
                line_x=round(float(b.x.mean()), 2), gaps=[round(float(g), 2) for g in gaps],
                max_gap_m=round(float(gaps.max()), 2), gap_a_id=b.iloc[i].id, gap_b_id=b.iloc[i + 1].id)


def rest_defence(fr_t: pd.DataFrame, losing: str, ball_x: float):
    depth = (fr_t.x if losing == "home" else 105 - fr_t.x)
    bd = min(ball_x if losing == "home" else 105 - ball_x, 52.5)  # zone capped at the halfway line
    lose = fr_t[(fr_t.team == losing)]
    gk = lose.loc[depth[lose.index].idxmin(), "id"]
    rest = lose[depth[lose.index] < bd]
    win = fr_t[(fr_t.team != losing) & (depth < bd)]
    n_rest = max(len(rest) - 1, 0)
    return dict(losing_side=losing, gk_id=gk, rest_defenders=n_rest, attackers_goal_side=len(win),
                rest_ids=[i for i in rest.id if i != gk], attacker_ids=win.id.tolist(),
                label=f"{n_rest} v {len(win)}")


def main():
    out = {"backline": [], "rest_defence": []}
    sources = {"metrica_game1": pd.read_parquet(OUT / "metrica_frames.parquet"),
               "3943043": pd.read_parquet(OUT / "sb_frames.parquet")}
    for mid, fr in sources.items():
        for t in (630.0, 1800.0, 3600.0, 4500.0):
            ft = fr[np.isclose(fr.t, t)]
            for team in ("home", "away"):
                r = backline(ft, team)
                if r:
                    out["backline"].append(dict(match_id=mid, t=t, **r))

    ev = pd.read_parquet(OUT / "sb_events.parquet")
    e = ev[(ev.possession_side != "") & ev.x.notna()].sort_values(["t", "idx"])
    e = e.assign(prev=e.possession_side.shift(1))
    losses = e[e.prev.notna() & (e.possession_side != e.prev)].head(8)
    fr = sources["3943043"]
    for r in losses.itertuples():
        tick = round(r.t * 10) / 10
        ft = fr[np.isclose(fr.t, tick)]
        out["rest_defence"].append(dict(match_id="3943043", t=r.t, idx=int(r.idx), ball_x=round(float(r.x), 2),
                                        **rest_defence(ft, r.prev, r.x)))
    (OUT / "reference_checks.json").write_text(json.dumps(out, indent=1), "utf-8")
    print(f"wrote reference_checks.json: {len(out['backline'])} backline rows, {len(out['rest_defence'])} losses")
    print(json.dumps(out["backline"][0]), "\n", json.dumps(out["rest_defence"][0]))


if __name__ == "__main__":
    main()
