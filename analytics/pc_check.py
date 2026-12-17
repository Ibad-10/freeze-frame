"""Pitch control cross-check: models/pc_core.control_at vs Shaw's Metrica_PitchControl.

python pc_check.py  -> writes pc_check.json

Two comparisons on the same 20 Metrica Sample Game 1 pass frames, on our 21x14 grid:
  A. algorithm: identical positions, velocities (Shaw's Savitzky-Golay) and ball for both;
     the only differences are the maths (integration scheme, GK lambda, shortcuts).
  B. pipeline: what the app actually computes (our 10 Hz parquet, 105 m pitch, velocity from
     the frame 0.4 s earlier, as in models/real_frames.py) vs Shaw on the raw 25 Hz files.
"""
import csv
import json
import os

import numpy as np
import pandas as pd
import torch

import pc_patch
from pc_ref import ROOT, HERE, pc_core, shaw_io, shaw_pc, shaw_vel

RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "out")
N_FRAMES = 20


def read_tracking(teamname):
    """Shaw's Metrica_IO.tracking_data, with our flat file layout."""
    path = os.path.join(RAW, f"Sample_Game_1_RawTrackingData_{teamname}_Team.csv")
    with open(path, "r") as fh:
        reader = csv.reader(fh)
        next(reader)
        jerseys = [x for x in next(reader) if x != ""]
        columns = next(reader)
    for i, j in enumerate(jerseys):
        columns[i * 2 + 3] = f"{teamname}_{j}_x"
        columns[i * 2 + 4] = f"{teamname}_{j}_y"
    columns[-2], columns[-1] = "ball_x", "ball_y"
    return pd.read_csv(path, names=columns, index_col="Frame", skiprows=3)


# Shaw's code calls Series.idxmax(2) / idxmax(axis=1), which pandas >= 2 rejects. These three are
# line-for-line ports with only that call changed; everything else is his code, unmodified.

def to_single_playing_direction(home, away, events):
    for team in [home, away, events]:
        second_half_idx = team.Period.idxmax()
        columns = [c for c in team.columns if c[-1].lower() in ["x", "y"]]
        team.loc[second_half_idx:, columns] *= -1
    return home, away, events


def calc_player_velocities(team, window=7, polyorder=1, maxspeed=12):
    import scipy.signal as signal
    team = shaw_vel.remove_player_velocities(team)
    player_ids = np.unique([c[:-2] for c in team.columns if c[:4] in ["Home", "Away"]])
    dt = team["Time [s]"].diff()
    second_half_idx = team.Period.idxmax()
    new = {}
    for player in player_ids:
        vx = team[player + "_x"].diff() / dt
        vy = team[player + "_y"].diff() / dt
        raw_speed = np.sqrt(vx ** 2 + vy ** 2)
        vx[raw_speed > maxspeed] = np.nan
        vy[raw_speed > maxspeed] = np.nan
        # mode="nearest": current scipy refuses NaN in the edge polyfit; only the 3 frames at each
        # end of a half differ from Shaw's original, and none of the test frames are there.
        for v in (vx, vy):
            for sl in (slice(None, second_half_idx), slice(second_half_idx, None)):
                v.loc[sl] = signal.savgol_filter(v.loc[sl], window_length=window, polyorder=polyorder, mode="nearest")
        new[player + "_vx"], new[player + "_vy"] = vx, vy
        new[player + "_speed"] = np.sqrt(vx ** 2 + vy ** 2)
    return pd.concat([team, pd.DataFrame(new)], axis=1)


def find_goalkeeper(team):
    x_columns = [c for c in team.columns if c[-2:].lower() == "_x" and c[:4] in ["Home", "Away"]]
    return team.iloc[0][x_columns].abs().idxmax().split("_")[1]


def load_shaw():
    home, away = read_tracking("Home"), read_tracking("Away")
    events = pd.read_csv(os.path.join(RAW, "Sample_Game_1_RawEventsData.csv"))
    home, away, events = (shaw_io.to_metric_coordinates(d) for d in (home, away, events))
    home, away, events = to_single_playing_direction(home, away, events)
    home, away = calc_player_velocities(home), calc_player_velocities(away)
    gks = (find_goalkeeper(home), find_goalkeeper(away))
    return home, away, events, gks


def pick_frames(home, away, events, n=N_FRAMES):
    """n passes spread evenly over the match, all 22 players on the pitch, frame on a 0.1 s tick."""
    passes = events[(events.Type == "PASS") & events["Start X"].notna()]
    ch = [c for c in home.columns if c[-2:] in ("_x", "_y") and c[:4] == "Home"]
    ca = [c for c in away.columns if c[-2:] in ("_x", "_y") and c[:4] == "Away"]
    n_on = home[ch].notna().sum(axis=1) + away[ca].notna().sum(axis=1)
    ok = [eid for eid, f in passes["Start Frame"].astype(int).items() if f % 5 == 0 and n_on.get(f, 0) == 44]
    idx = np.linspace(0, len(ok) - 1, n).round().astype(int)
    return [ok[i] for i in idx]


def grid_shaw():
    """Our 21x14 cell centres (x 0..105, y 0..68 top-down) in Shaw's centred metres (y up)."""
    pts = pc_core.grid_points(torch.device("cpu")).numpy()
    return pts, np.stack([pts[:, 0] - 52.5, 34.0 - pts[:, 1]], -1)


def shaw_surface(eid, events, home, away, gks, params, targets):
    e = events.loc[eid]
    f = int(e["Start Frame"])
    team = e.Team
    hp = shaw_pc.initialise_players(home.loc[f], "Home", params, gks[0])
    ap = shaw_pc.initialise_players(away.loc[f], "Away", params, gks[1])
    att, dfn = (hp, ap) if team == "Home" else (ap, hp)
    ball = np.array([e["Start X"], e["Start Y"]])
    out = np.zeros(len(targets))
    for q, t in enumerate(targets):
        pa, pd_ = shaw_pc.calculate_pitch_control_at_target(t, att, dfn, ball, params)
        out[q] = pa if team == "Home" else pd_
    return out, hp, ap, ball


def ours_same_inputs(hp, ap, ball_s, pts, gks, use_gk, team):
    """pc_core / pc_patch on Shaw's player objects, mapped to our axes (isometry)."""
    pl = [(p, True) for p in hp] + [(p, False) for p in ap]
    pos = torch.tensor([[[p.position[0] + 52.5, 34.0 - p.position[1]] for p, _ in pl]], dtype=torch.float32)
    vel = torch.tensor([[[p.velocity[0], -p.velocity[1]] for p, _ in pl]], dtype=torch.float32)
    home = torch.tensor([[h for _, h in pl]])
    valid = torch.ones_like(home)
    def_home = team != "Home"
    gk = torch.tensor([[h == def_home and p.id == (gks[0] if h else gks[1]) for p, h in pl]])
    ball = torch.tensor([[ball_s[0] + 52.5, 34.0 - ball_s[1]]], dtype=torch.float32)
    P = torch.tensor(pts, dtype=torch.float32)[None]
    with torch.no_grad():
        if not use_gk:
            c = pc_core.control_at(pos, vel, home, valid, ball, P)
        else:
            c = pc_patch.control_at(pos, vel, home, valid, ball, P, gk=gk)
    return c[0].numpy()


def ours_pipeline(fr, ball_df, t, use_gk, team):
    """What the app serves: contract frames from our parquet, prev frame 0.4 s earlier."""
    def frame(tt):
        k = int(round(tt * 10))
        rows = fr.get_group(k) if k in fr.groups else fr.obj.iloc[:0]
        b = ball_df.get(k, (None, None))
        return {"t": tt, "ball": {"x": b[0], "y": b[1]},
                "players": [{"id": r.id, "team": r.team, "x": float(r.x), "y": float(r.y)} for r in rows.itertuples() if pd.notna(r.x)]}
    f, p = frame(round(t, 1)), frame(round(t - 0.4, 1))
    _, pos, vel, home, valid, ball = pc_core.stack_frames([f], torch.device("cpu"), [p])
    pts = pc_core.grid_points(torch.device("cpu"))[None]
    with torch.no_grad():
        if use_gk:
            ids = pc_core.frame_arrays(f)[0]
            byid = {q["id"]: q for q in f["players"]}
            flags = pc_patch.gk_mask([byid[i] for i in ids], "away" if team == "Home" else "home")
            c = pc_patch.control_at(pos, vel, home, valid, ball, pts, gk=torch.tensor([flags]))
        else:
            c = pc_core.control_at(pos, vel, home, valid, ball, pts)
    return c[0].numpy()


def summarise(diffs):
    d = np.abs(np.stack(diffs))
    return {"mae_per_cell": round(float(d.mean()), 4), "p95_abs": round(float(np.quantile(d, 0.95)), 4),
            "max_abs": round(float(d.max()), 4), "frames_mae": [round(float(x), 4) for x in d.mean(1)]}


def run(n=N_FRAMES):
    home, away, events, gks = load_shaw()
    eids = pick_frames(home, away, events, n)
    pts, targets = grid_shaw()
    p_gk = shaw_pc.default_model_params()
    p_nogk = dict(p_gk, lambda_gk=p_gk["lambda_def"])
    fr = pd.read_parquet(os.path.join(OUT, "metrica_frames.parquet"))
    fr = fr.groupby((fr.t * 10).round().astype(int))
    b = pd.read_parquet(os.path.join(OUT, "metrica_ball.parquet")).dropna(subset=["x", "y"])
    ball_df = dict(zip((b.t * 10).round().astype(int), zip(b.x.astype(float), b.y.astype(float))))
    res = {k: [] for k in ("pc_core_vs_shaw_same_lambda", "pc_core_vs_shaw_default", "patched_gk3_vs_shaw_default",
                           "pipeline_pc_core_vs_shaw_default", "pipeline_patched_vs_shaw_default")}
    frames = []
    for eid in eids:
        s_gk, hp, ap, ball = shaw_surface(eid, events, home, away, gks, p_gk, targets)
        s_nogk, *_ = shaw_surface(eid, events, home, away, gks, p_nogk, targets)
        team = events.loc[eid].Team
        o = ours_same_inputs(hp, ap, ball, pts, gks, False, team)
        o_gk = ours_same_inputs(hp, ap, ball, pts, gks, True, team)
        t = float(events.loc[eid]["Start Time [s]"])
        pipe = ours_pipeline(fr, ball_df, t, False, team)
        pipe_gk = ours_pipeline(fr, ball_df, t, True, team)
        res["pc_core_vs_shaw_same_lambda"].append(o - s_nogk)
        res["pc_core_vs_shaw_default"].append(o - s_gk)
        res["patched_gk3_vs_shaw_default"].append(o_gk - s_gk)
        res["pipeline_pc_core_vs_shaw_default"].append(pipe - s_gk)
        res["pipeline_patched_vs_shaw_default"].append(pipe_gk - s_gk)
        frames.append({"event_id": int(eid), "frame": int(events.loc[eid]["Start Frame"]), "t": t, "team": events.loc[eid].Team})
    out = {"n_frames": len(eids), "grid": "21x14", "frames": frames, "goalkeepers": {"home": gks[0], "away": gks[1]},
           "reference": "LaurieOnTracking Metrica_PitchControl.py (Shaw), default_model_params()",
           "target_mae": 0.05, **{k: summarise(v) for k, v in res.items()}}
    with open(os.path.join(HERE, "pc_check.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    return out


if __name__ == "__main__":
    o = run()
    for k, v in o.items():
        if isinstance(v, dict) and "mae_per_cell" in v:
            print(f"{k:36s} MAE {v['mae_per_cell']:.4f}  p95 {v['p95_abs']:.4f}  max {v['max_abs']:.4f}")
