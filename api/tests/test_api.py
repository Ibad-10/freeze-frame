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


# ---- security regressions ------------------------------------------------------------------------
def test_no_public_route_switches_the_match(client):
    assert client.post("/api/admin/reload?source=metrica").status_code == 404


def test_ask_and_speak_are_rate_limited_per_client(client, monkeypatch):
    import ask_player
    from agent import sandbox

    monkeypatch.setattr(sandbox, "ask", lambda q, t=None: {"answer": q})
    monkeypatch.setattr(ask_player, "_with_voice", lambda o: o)
    for path, body in (("/api/ask", {"question": "x"}), ("/api/ask/speak", {"text": "x"})):
        codes = [client.post(path, json=body).status_code for _ in range(40)]
        assert codes[0] == 200 and codes[-1] == 429


def test_sandbox_is_used_once_and_output_is_scrubbed(monkeypatch):
    from types import SimpleNamespace

    from agent import sandbox

    monkeypatch.setenv("CLICKHOUSE_READONLY_PASSWORD", 'pw"secret')
    made = []

    class Box:
        def __init__(self):
            self.object_id, self.dead = f"sb{len(made)}", False
            made.append(self)

        def exec(self, *a, **k):
            out = "__RESULT__" + json.dumps({"answer": 'it is pw"secret', "rows": []})
            return SimpleNamespace(stdout=SimpleNamespace(read=lambda: out), wait=lambda: None, returncode=0,
                                   stderr=SimpleNamespace(read=lambda: 'boom pw"secret'))

        def terminate(self):
            self.dead = True

    monkeypatch.setattr(sandbox, "_new_sandbox", Box)
    monkeypatch.setattr(sandbox, "warm", lambda: None)
    monkeypatch.setitem(sandbox._warm, "sb", None)
    a, b = sandbox.run_code("answer = 1", 0), sandbox.run_code("answer = 1", 0)
    assert a["sandbox_id"] != b["sandbox_id"] and all(m.dead for m in made)
    assert "secret" not in json.dumps(a) and a["result"]["answer"] == "it is [redacted]"


def test_voice_stops_at_the_daily_character_budget(monkeypatch, tmp_path):
    import base64

    import httpx

    import commentary
    import tts

    calls = []

    def post(url, json=None, **k):
        calls.append(json["text"])
        return httpx.Response(200, json={"audio_base64": base64.b64encode(b"mp3").decode()},
                              request=httpx.Request("POST", url))

    monkeypatch.setenv("ELEVENLABS_API_KEY", "test")
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(tts, "DIR", tmp_path)
    monkeypatch.setattr(tts, "MIN_GAP_S", 0)
    monkeypatch.setattr(tts, "DAILY_CHARS", 10)
    monkeypatch.setattr(tts, "_spent", {"day": None, "chars": 0})
    assert tts.speak("12345678")
    assert tts.speak("abcdefgh") is None and commentary.speak("abcdefgh") is None
    assert tts.speak("12345678"), "a cached line is free"
    assert commentary.speak("12") and calls == ["12345678", "12"]


def test_commentary_window_is_capped(client, monkeypatch):
    import commentary

    monkeypatch.setattr(commentary, "build", lambda m: [dict(t=float(t), say="x") for t in range(0, 600, 10)])
    monkeypatch.setattr(commentary, "speak", lambda text: None)
    lines = client.get("/api/commentary?from_t=100&to_t=100000").json()
    assert [l["t"] for l in lines] == [100, 110, 120, 130, 140, 150]


def test_models_calls_carry_the_modal_proxy_token(monkeypatch):
    import httpx

    import models_client

    sent = {}

    def post(url, headers=None, **k):
        sent.update(headers or {})
        return httpx.Response(200, json={}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setenv("MODAL_PROXY_TOKEN_ID", "wk-test")
    monkeypatch.setenv("MODAL_PROXY_TOKEN_SECRET", "ws-test")
    models_client._post("/warm", {})
    assert sent == {"Modal-Key": "wk-test", "Modal-Secret": "ws-test"}
