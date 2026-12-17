"""Checks on the pipeline output in video/out/. Run: .venv/Scripts/python -m pytest test_video.py -q"""
import json
from pathlib import Path

import pandas as pd
import pytest

OUT = Path(__file__).parent / "out"


@pytest.fixture(scope="module")
def video():
    return json.loads((OUT / "video.json").read_text())


@pytest.fixture(scope="module")
def rows(video):
    return pd.read_parquet(OUT / video["rows_url"])


def test_columns(rows):
    assert {"frame", "t", "track_id", "team", "px", "py", "x", "y", "conf"} <= set(rows.columns)


def test_positions_are_pitch_metres(rows):
    assert rows.x.between(-5, 110).all(), rows.x.describe()
    assert rows.y.between(-5, 73).all(), rows.y.describe()
    people = rows[rows.team.isin(["home", "away"])]
    assert people.x.max() - people.x.min() > 20, "players span too little of the pitch for metres"


def test_middle_frame_has_15_tracks(rows):
    middle = (rows.frame.min() + rows.frame.max()) // 2
    tracks = rows[(rows.frame == middle) & (rows.team != "ball")].track_id.nunique()
    assert tracks >= 15, tracks


def test_both_teams_present(rows):
    counts = rows.team.value_counts()
    assert counts.get("home", 0) > 0 and counts.get("away", 0) > 0, counts.to_dict()
    per_frame = rows[rows.team.isin(["home", "away"])].groupby("frame").team.nunique()
    assert (per_frame == 2).mean() > 0.9, "both teams should be visible in nearly every frame"


def test_track_ids_are_namespaced_by_chunk(rows, video):
    chunks = video["timings"]["chunks"]
    for c in chunks:
        ids = rows[(rows.frame >= c["start_frame"]) & (rows.frame < c["end_frame"])].track_id
        assert (ids // 100000 == c["chunk"]).all(), c["chunk"]


def test_every_frame_processed(rows, video):
    assert video["frames_processed"] == rows.frame.nunique() == len(video["overlay_frames"])
    assert rows.t.is_monotonic_increasing


def test_video_json_contract(video):
    for key in ("clip_url", "fps", "gpu_containers", "frames_processed", "ms", "rows_url", "status", "overlay_frames"):
        assert key in video, key
    assert video["status"] in ("done", "running")
    assert 1 <= video["gpu_containers"] <= 10
    assert video["ms"] > 0
    player = video["overlay_frames"][len(video["overlay_frames"]) // 2]["players"][0]
    assert set(player) >= {"track_id", "team", "px", "py", "x", "y"}
    assert player["team"] in ("home", "away")
    assert "sample" in video["label"]


def test_overlay_exists(video):
    overlay = OUT / video["overlay_url"]
    assert overlay.exists() and overlay.stat().st_size > 100_000
