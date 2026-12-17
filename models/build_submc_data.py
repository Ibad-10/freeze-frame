"""Bundle what /submc needs from ../data/out into fixtures/submc_data.json (shipped in the web image).

Per match: duration, every shot (t, team, xG) and each player's 5-minute load series.
Metrica shots have no xG, so they get the fitted location xG (same formula as pc_core.xg).
"""
import json
import math
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "out")


def xg_loc(x, y, goal_x):
    dx, dy = abs(goal_x - x), y - 34.0
    dist = max(0.5, math.hypot(dx, dy))
    angle = abs(math.atan2(dy + 3.66, dx) - math.atan2(dy - 3.66, dx))
    return 1 / (1 + math.exp(-(-1.53436 + 1.55834 * angle - 0.10128 * dist)))


def main():
    data = {}
    # Metrica Game 1: tracking load (distance vs own first 15 min), shots from events
    ev = pd.read_parquet(os.path.join(OUT, "metrica_events.parquet"))
    sh = ev[ev.type == "SHOT"]
    load = pd.read_parquet(os.path.join(OUT, "metrica_load.parquet"))
    data["metrica_g1"] = {
        "duration_min": float(max(load.minute_start + load.minutes_on)),
        "load_metric": "distance per 5 min vs own first 15 min (pct_vs_first15)",
        "shots": [{"t": float(r.t), "team": r.team,
                   "xg": round(xg_loc(r.x, r.y, 105.0 if r.team == "home" else 0.0), 4)}
                  for r in sh.itertuples() if pd.notna(r.x)],
        "players": {pid: {"team": g.team.iloc[0], "name": g.name.iloc[0],
                          "series": [{"minute_start": float(w.minute_start), "pct": float(w.pct_vs_first15)}
                                     for w in g.sort_values(["period", "minute_start"]).itertuples()
                                     if pd.notna(w.pct_vs_first15)]}
                    for pid, g in load.groupby("id")},
    }
    # StatsBomb final: event xG, activity load (passes+pressures+duels+carries) vs own first 15 min
    sev = pd.read_parquet(os.path.join(OUT, "sb_events.parquet"))
    ssh = sev[(sev.type == "Shot") & sev.xg.notna()]
    sl = pd.read_parquet(os.path.join(OUT, "sb_load.parquet"))
    sl["act"] = sl.passes + sl.pressures + sl.duels + sl.carries
    players = {}
    for pid, g in sl.groupby("id"):
        g = g.sort_values("t_start")
        first = g[g.t_start < 900].act.mean()  # t_start is in seconds
        series = [{"minute_start": float(w.t_start) / 60.0, "pct": round((w.act / first - 1) * 100, 1)}
                  for w in g.itertuples() if first and first > 0]
        players[pid] = {"team": g.team.iloc[0], "name": g.name.iloc[0], "series": series}
    side = ssh.team_side if "team_side" in ssh else ssh.team
    data["3943043"] = {
        "duration_min": float(sev.t.max() / 60.0) if sev.t.max() > 200 else float(sev.minute.max() + 1),
        "load_metric": "on-ball + pressing actions per 5 min vs own first 15 min",
        "shots": [{"t": float(r.t), "team": s, "xg": round(float(r.xg), 4)} for r, s in zip(ssh.itertuples(), side)],
        "players": players,
    }
    data["metrica_game1"] = data["metrica_g1"]
    data["sb_final"] = data["3943043"]
    os.makedirs(os.path.join(HERE, "fixtures"), exist_ok=True)
    json.dump(data, open(os.path.join(HERE, "fixtures", "submc_data.json"), "w"))
    for k in ("metrica_g1", "3943043"):
        d = data[k]
        print(k, "duration", round(d["duration_min"], 1), "shots", len(d["shots"]), "players", len(d["players"]),
              "teams", sorted({s["team"] for s in d["shots"]}))


if __name__ == "__main__":
    main()
