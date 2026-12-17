"""Plain-assert checks on data/out. Run: python test_data.py"""
from pathlib import Path

import pandas as pd

OUT = Path(__file__).parent / "out"


def read(name):
    return pd.read_parquet(OUT / f"{name}.parquet")


def test_bounds():
    for name in ("sb_events", "sb_360", "sb_frames", "sb_ball", "metrica_frames", "metrica_ball", "metrica_events"):
        df = read(name)
        for col, hi in (("x", 105), ("y", 68), ("end_x", 105), ("end_y", 68)):
            if col in df:
                v = df[col].dropna()
                assert v.between(0, hi).all(), f"{name}.{col} outside [0, {hi}]: {v.min()}..{v.max()}"
        print(f"ok bounds {name} ({len(df):,} rows)")


def test_metrica_coverage():
    fr = read("metrica_frames")
    span = fr.t.max() - fr.t.min()
    assert span >= 5400, f"Metrica covers only {span:.0f} s"
    assert fr.groupby(["t", "team"]).size().max() <= 11
    print(f"ok metrica covers {span:.0f} s")


def test_sb_frames_max_11():
    fr = read("sb_frames")
    per = fr.groupby(["t", "team"]).size()
    assert per.max() <= 11, f"a time step has {per.max()} rows for one team"
    assert set(fr.team.unique()) == {"home", "away"}
    assert not fr.duplicated(["t", "id"]).any()
    print(f"ok sb_frames max {per.max()} rows per team per step, {fr.t.nunique():,} steps")


def test_final_score():
    ev = read("sb_events")
    goals = ev[((ev.type == "Shot") & (ev.outcome == "Goal")) | (ev.type == "Own Goal For")]
    score = goals.team.value_counts().to_dict()
    assert score.get("Spain", 0) == 2 and score.get("England", 0) == 1, score
    print(f"ok final score from events: Spain {score['Spain']} England {score['England']}")


def test_orientation():
    ev = read("sb_events")
    shots = ev[ev.type == "Shot"].groupby("team_side").x.mean()
    assert shots["home"] > 70 and shots["away"] < 35, shots  # home attacks right, away attacks left
    fr = read("metrica_frames")
    gk = fr[fr.id == "#P11"].groupby("period").x.mean()  # Metrica home goalkeeper
    assert (gk < 30).all(), gk
    print("ok orientation: home attacks right in both halves")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ALL PASSED")
