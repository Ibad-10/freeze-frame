"""Tests for moment-models. Run: ../.venv/Scripts/python -m pytest -q test_models.py

The pundit checks in pundit_core run locally. The model tests call the deployed
Modal app over HTTP (torch is not loadable on this laptop), so the app must be
deployed. Set MODELS_API_URL to override the URL.
"""
import asyncio
import json
import os
from types import SimpleNamespace

import pytest

import client
import pundit_core as pc

HERE = os.path.dirname(os.path.abspath(__file__))
MOCK = json.load(open(os.path.join(HERE, "..", "contracts", "mock", "frames.json")))


def cell_at(ctrl, x, y):
    i = min(ctrl["w"] - 1, int(x / 105 * ctrl["w"]))
    j = min(ctrl["h"] - 1, int(y / 68 * ctrl["h"]))
    return ctrl["cells"][j * ctrl["w"] + i]


# ---------------------------------------------------------------- pitch control

def test_pitch_control_home_gk_vs_away_gk():
    f = MOCK[0]
    ctrl = client.post("/pitch_control", {"frame": f})
    assert ctrl["w"] == 21 and ctrl["h"] == 14 and len(ctrl["cells"]) == 294
    assert all(0.0 <= v <= 1.0 for v in ctrl["cells"])
    gk = {p["team"]: p for p in f["players"] if "GK" in p["name"]}
    near_home = cell_at(ctrl, gk["home"]["x"], gk["home"]["y"])
    near_away = cell_at(ctrl, gk["away"]["x"], gk["away"]["y"])
    assert near_home > near_away, (near_home, near_away)


def test_pitch_control_batch():
    out = client.post("/pitch_control", {"frames": MOCK[:50]})
    assert out["n_frames"] == 50 and len(out["controls"]) == 50
    assert all(len(c["cells"]) == 294 for c in out["controls"])


# ---------------------------------------------------------------- what-if

def test_defender_onto_ball_carrier_lowers_p_concede():
    fx = os.path.join(HERE, "fixtures", "real_frames.json")
    if not os.path.exists(fx):
        pytest.skip("run real_frames.py first")
    it = json.load(open(fx))[-2]  # real Metrica frame 3 s before a shot
    f, att = it["frame"], it["shot_team"]
    w = client.post("/whatif", {"frame": f, "prev_frame": it["prev_frame"], "attacking": att,
                                "moves": client.defender_onto_ball(f, att), "n": 10000})
    assert w["n_rollouts"] == 10000 and w["containers"] >= 1 and w["gpu"] == "L4"
    assert w["after"]["p_concede"] < w["before"]["p_concede"], w
    assert w["delta"]["ci95"][1] < 0  # the drop is outside the Monte Carlo noise
    assert len(w["before"]["control"]["cells"]) == 294
    assert 0.0 <= w["baseline"]["p_concede"] <= 1.0


# ---------------------------------------------------------------- pundit

SCENE = client.SCENE


def test_check_rejects_unknown_id_and_number():
    assert pc.check("#P4 and #P5 must close that 11.4 m gap.", SCENE)[0]
    assert not pc.check("#P9 is asleep.", SCENE)[0]
    assert not pc.check("#P4 is 30 metres off.", SCENE)[0]
    assert not pc.check(" ".join(["#P4"] * 30), SCENE)[0]
    assert not pc.check("#P4 and #P5 leave a gap between #", SCENE)[0]


def test_template_uses_scene_ids_only():
    text, refs = pc.template(SCENE)
    ok, _, why = pc.check(text, SCENE)
    assert ok, why
    assert set(refs) <= pc.scene_ids(SCENE)


def test_vllm_pundit_calls_carry_the_modal_proxy_token(monkeypatch):
    import modal_models as mm

    async def url():
        return "https://vllm.test"

    monkeypatch.setattr(mm, "PUNDIT_BACKEND", "vllm")
    monkeypatch.setattr(mm, "_llm_url", url)
    monkeypatch.setenv("MODAL_PROXY_TOKEN_ID", "wk-test")
    monkeypatch.setenv("MODAL_PROXY_TOKEN_SECRET", "ws-test")
    headers = asyncio.run(mm._llm_target())[2]
    assert headers["Modal-Key"] == "wk-test" and headers["Modal-Secret"] == "ws-test"


def test_best_move_search_size_is_capped(monkeypatch):
    import modal_models as mm

    seen = {}

    class Stop(Exception):
        pass

    def fan_out(frames, pids, n_search, *rest):
        seen.update(players=len(pids), n_search=max(n_search))
        raise Stop

    model = SimpleNamespace(best_moves_player=SimpleNamespace(map=SimpleNamespace(aio=fan_out)))
    monkeypatch.setattr(mm, "PitchModel", lambda: model)
    with pytest.raises(Stop):
        asyncio.run(mm.run_best_move(MOCK[0], attacking="home", n_search=10**9, max_players=10**9))
    assert seen["n_search"] == 2000 and seen["players"] <= 10


def test_pundit_endpoint_ids_in_scene():
    out = client.post("/pundit", {"scene": SCENE, "wait_s": 60}, timeout=180)
    assert out["text"]
    assert set(out["refs"]) <= pc.scene_ids(SCENE)
    assert set(pc.ID_RE.findall(out["text"])) <= pc.scene_ids(SCENE)
    assert pc.check(out["text"], SCENE)[0]


# ---------------------------------------------------------------- substitution + forecast

def test_submc_shapes_and_interval():
    r = client.post("/submc", {"match_id": "metrica_g1", "t": 4200, "team": "home", "off_id": "#P10",
                               "on_id": "#P12", "n_sims": 20000})
    assert r["n_sims"] == 20000 and r["label"] == "model estimate"
    assert 0 <= r["p_score_before"] <= 1 and 0 <= r["p_score_after"] <= 1
    assert r["ci95"][0] <= r["delta"] <= r["ci95"][1]
    assert "#P10" in r["explain"] and "#P12" in r["explain"]


def test_forecast_bands_ordered():
    fx = os.path.join(HERE, "fixtures", "forecast_players.json")
    if not os.path.exists(fx):
        pytest.skip("no forecast fixture")
    r = client.post("/forecast", {"players": json.load(open(fx)), "horizon_min": 15, "n_sims": 2000})
    for p in r["players"]:
        if p["p50"] is None:
            continue
        assert len(p["p50"]) == 3
        assert all(a <= b <= c for a, b, c in zip(p["p10"], p["p50"], p["p90"]))
