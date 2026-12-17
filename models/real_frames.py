"""Build contract-shaped frames from the real Metrica tracking in ../data/out.

python real_frames.py  -> writes fixtures/real_frames.json (frames a few seconds before shots,
each with a prev_frame 0.4 s earlier so velocities can be estimated).
"""
import json
import os

import pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "out")


def load():
    fr = pd.read_parquet(os.path.join(OUT, "metrica_frames.parquet"))
    ball = pd.read_parquet(os.path.join(OUT, "metrica_ball.parquet"))
    ev = pd.read_csv(os.path.join(OUT, "metrica_events.csv"))
    return fr, ball, ev


def frame_at(fr, ball, t):
    t = round(float(t), 1)
    rows = fr[(fr.t - t).abs() < 0.05]
    b = ball[(ball.t - t).abs() < 0.05]
    bx, by = (float(b.x.iloc[0]), float(b.y.iloc[0])) if len(b) and pd.notna(b.x.iloc[0]) else (None, None)
    m, s = divmod(int(t), 60)
    players = [
        {"id": r.id, "name": r.name, "num": int(r.num), "team": r.team, "x": round(float(r.x), 2),
         "y": round(float(r.y), 2), "speed": round(float(r.speed), 2) if pd.notna(r.speed) else 0.0, "visible": True}
        for r in rows.itertuples() if pd.notna(r.x)
    ]
    return {"t": t, "clock": f"{m:02d}:{s:02d}", "period": int(rows.period.iloc[0]) if len(rows) else 1,
            "ball": {"x": bx, "y": by}, "players": players}


def main():
    fr, ball, ev = load()
    shots = ev[ev.type == "SHOT"]
    out = []
    for e in shots.itertuples():
        for lead in (3.0, 5.0):
            t = round(e.t - lead, 1)
            f, p = frame_at(fr, ball, t), frame_at(fr, ball, t - 0.4)
            if f["ball"]["x"] is None or len(f["players"]) < 20:
                continue
            out.append({"label": f"{lead:.0f}s before {e.team} shot at t={e.t}", "shot_team": e.team,
                        "frame": f, "prev_frame": p})
    os.makedirs(os.path.join(os.path.dirname(__file__), "fixtures"), exist_ok=True)
    with open(os.path.join(os.path.dirname(__file__), "fixtures", "real_frames.json"), "w") as fh:
        json.dump(out, fh)
    print(len(out), "frames")


if __name__ == "__main__":
    main()
