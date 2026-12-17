import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import ch
import config
import data
import moments
from agent import verifier

CONTRACT = json.loads((config.MOCK / "match.json").read_text())
MOMENT = json.loads((config.MOCK / "moment.json").read_text())


@pytest.fixture(scope="module")
def st():
    return data.store()


@pytest.fixture(scope="module")
def frame_pair(st):
    t = st.t0 + 60
    r = st.rows_at(t)
    a, b = r.iloc[0], r.iloc[1]
    import numpy as np

    return t, a["id"], b["id"], float(np.hypot(a.x - b.x, a.y - b.y)), set(r["id"]) | {"#B"}


def _script(refs, value, say="Gap there."):
    return {"beats": [{"beat": 1, "say": say, "draw": [
        {"type": "link", "refs": refs, "label": f"{value:.1f} m", "color": "danger",
         "claim": {"kind": "distance", "refs": refs, "value": value}}]}]}


def test_degraded_mode_without_clickhouse():
    assert not config.ch_configured()
    assert ch.mode() == "degraded"
    df = ch.q("SELECT 1 AS x", fallback=lambda: pd.DataFrame({"x": [1]}), tag="test")
    assert df["x"].iloc[0] == 1
    assert ch.QUERY_LOG[-1]["engine"] == "pandas" and ch.QUERY_LOG[-1]["sql"] == "SELECT 1 AS x"


def test_verifier_rejects_unknown_id(st, frame_pair):
    t, a, b, d, ids = frame_pair
    res = verifier.verify(_script([a, "#P999"], d), ids, t, st)
    assert not res["ok"]
    assert any("#P999" in e for e in res["errors"])


def test_verifier_accepts_correct_number(st, frame_pair):
    t, a, b, d, ids = frame_pair
    res = verifier.verify(_script([a, b], round(d, 1), say=f"That gap is {d:.1f} metres."), ids, t, st)
    assert res["ok"], res["errors"]


def test_verifier_corrects_number_off_by_2m(st, frame_pair):
    t, a, b, d, ids = frame_pair
    wrong = round(d + 2.0, 1)
    res = verifier.verify(_script([a, b], wrong, say=f"That gap is {wrong:.1f} metres."), ids, t, st)
    assert not res["ok"]
    draw = res["script"]["beats"][0]["draw"][0]
    assert abs(draw["claim"]["value"] - d) <= 0.3
    assert draw["_check"]["corrected"] and not draw["_check"]["verified"]
    assert f"{d:.1f}" in draw["label"] and f"{d:.1f}" in res["script"]["beats"][0]["say"]


def test_injury_wording_rewritten():
    assert "injur" not in verifier.rewrite_wording("High injury risk for Walker, he looks injured").lower()
    assert verifier.rewrite_wording("Injury risk is up") == "Load is up"
    res = verifier.verify({"beats": [{"beat": 1, "say": "Big injury risk here.", "draw": []}]}, set(), 0.0)
    assert "injury" not in res["script"]["beats"][0]["say"].lower()


def test_unbacked_number_in_speech_is_rejected(st, frame_pair):
    t, a, b, d, ids = frame_pair
    res = verifier.verify({"beats": [{"beat": 1, "say": "He has run 42.7 km today.", "draw": []}]}, ids, t, st)
    assert not res["ok"]


@pytest.fixture(scope="module")
def client():
    from main import app

    with TestClient(app) as c:
        yield c


def test_match_contract_keys(client):
    r = client.get("/api/match")
    assert r.status_code == 200
    j = r.json()
    assert set(CONTRACT) - {"_synthetic"} <= set(j)
    assert j["moments_index"], "detector found no moments"
    assert set(CONTRACT["moments_index"][0]) <= set(j["moments_index"][0])


def test_moment_contract_keys(client):
    mid = client.get("/api/match").json()["moments_index"][0]["moment_id"]
    j = client.get(f"/api/moment/{mid}").json()
    assert set(MOMENT) - {"_synthetic"} <= set(j)
    assert set(MOMENT["freeze_frame"]) <= set(j["freeze_frame"])
    assert set(MOMENT["freeze_frame"]["players"][0]) <= set(j["freeze_frame"]["players"][0])
    ids = {p["id"] for p in j["freeze_frame"]["players"]} | {"#B"}
    for b in j["beats"]:
        assert {"beat", "say", "draw"} <= set(b)
        for d in b["draw"]:
            assert {"type", "refs", "why_id"} <= set(d)
            assert set(d["refs"]) <= ids
            w = client.get(f"/api/why/{d['why_id']}").json()
            assert set(json.loads((config.MOCK / "why.json").read_text())) - {"_synthetic"} <= set(w)
