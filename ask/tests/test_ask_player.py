"""Unit tests for the ask-player agent and router. Run from ask/: ../.venv/Scripts/python -m pytest tests -q"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))
import config  # noqa: E402,F401
from agent import ask_player_agent as a  # noqa: E402

M, NOW = "3943043", 1015.7


# ---- SQL scoping: no peeking ahead, read-only, allowed tables only --------------------------------
def test_scope_wraps_tables_with_match_and_now():
    s = a.scope_sql("SELECT count() FROM frames WHERE id = '#P4'", M, NOW)
    assert "FROM (SELECT * FROM default.frames WHERE match_id = '3943043' AND t <= 1015.70) AS frames" in s


def test_scope_keeps_aliases_and_joins():
    s = a.scope_sql("SELECT a.id FROM frames AS a JOIN events e ON a.id = e.id", M, NOW)
    assert ") AS a JOIN (SELECT * FROM default.events" in s and ") AS e ON" in s


def test_scope_load_5min_only_finished_windows():
    s = a.scope_sql("SELECT * FROM load_5min", M, NOW)
    assert "t + 300 <= 1015.70" in s


def test_scope_allows_ctes_and_subqueries():
    s = a.scope_sql("WITH x AS (SELECT id FROM events) SELECT * FROM x JOIN (SELECT id FROM frames) f USING id", M, NOW)
    assert s.count("match_id = '3943043'") == 2


@pytest.mark.parametrize("sql", [
    "DROP TABLE frames", "SELECT 1; SELECT 2", "SELECT * FROM system.tables", "SELECT * FROM url('http://x', CSV)",
    "SELECT * FROM lf_traces", "INSERT INTO frames SELECT * FROM frames", "SELECT * FROM frames SETTINGS readonly=0"])
def test_scope_rejects_unsafe(sql):
    with pytest.raises(ValueError):
        a.scope_sql(sql, M, NOW)


@pytest.mark.parametrize("sql", [
    # comma joins, including ones hidden behind a reserved word used as a name
    "SELECT 1 FROM frames a, frames b WHERE a.id = '#P4' AND b.id = '#P5'", "SELECT * FROM frames, lf_traces",
    "SELECT * FROM (SELECT id FROM frames) a, lf_traces", "SELECT * FROM frames a JOIN events b USING id, lf_traces",
    "SELECT * FROM frames AS where, lf_traces",
    "WITH c AS (SELECT 1 AS x) SELECT * FROM c a JOIN c b ON a.x = limit, lf_traces",
    # quoted names, comments and table functions
    'SELECT * FROM "lf_traces"', "SELECT * FROM `lf_traces`", "SELECT * FROM/**/lf_traces",
    "SELECT * FROM frames -- '\n, lf_traces -- '", "SELECT * FROM merge('default', '.*')", "SELECT * FROM numbers(5)",
    "SELECT 1. FROM lf_traces", "SELECT * FROM (lf_traces)",
    # a CTE only covers its own name, after its own definition
    "WITH lf_traces AS (SELECT * FROM lf_traces) SELECT * FROM lf_traces",
    "WITH LF_TRACES AS (SELECT 1) SELECT * FROM lf_traces",
    "SELECT * FROM (WITH lf_traces AS (SELECT 1 AS x) SELECT x FROM lf_traces) a JOIN lf_traces b ON 1 = 1",
    # IN reads a table too
    "SELECT 1 FROM frames WHERE id IN lf_traces", "SELECT 1 FROM frames WHERE id IN (default.lf_traces)",
    "SELECT 1 FROM frames WHERE id IN (merge('default', '.*'))", "SELECT notIn(id, lf_traces) FROM frames"])
def test_scope_rejects_unscoped_sources(sql):
    with pytest.raises(ValueError):
        a.scope_sql(sql, M, NOW)


@pytest.mark.parametrize("sql,tables", [
    ("SELECT a.id, b.id FROM frames a CROSS JOIN frames b WHERE a.id IN ('#P4', '#P5') ORDER BY a.t, b.t LIMIT 1, 2", 2),
    ("WITH p AS (SELECT id, t FROM events), q AS (SELECT id FROM p) SELECT id, count() FROM q WHERE id IN (SELECT id FROM p) "
     "GROUP BY id, 1 UNION ALL SELECT id, 1 FROM p", 1),
    ("SELECT round(sqrt(pow(a.x - b.x, 2)), 1) AS d FROM frames AS a INNER JOIN frames AS b ON a.t = b.t AND b.id = '#P5' "
     "WHERE a.t = (SELECT max(t) FROM frames) -- latest, now\nGROUP BY a.x, b.x", 3),
    ("SELECT 'from lf_traces, \\'x\\'; \"y\"' AS note, t FROM frames", 1)])
def test_scope_keeps_ordinary_queries(sql, tables):
    s = a.scope_sql(sql, M, NOW)
    assert s.count("match_id = '3943043'") == tables


# ---- verifier: every number must come from a tool result ----------------------------------------
EV = [dict(ref="r0", tool="query_clickhouse", result={"rows": [{"id": "#P4", "x": 31.7, "y": 12.0}]}),
      dict(ref="r1", tool="player_monitor", result={"fatigue": {"pct_vs_first15": -31.7}, "live": {"sprints": 4}}),
      dict(ref="r2", tool="run_python", result={"kmh": 25.92})]
IDS = {"#P4", "#P5", "#B"}


def final(answer, say=None, draw=None, numbers=None):
    return dict(answer=answer, say=say or answer, draw=draw or [], numbers=numbers or [])


def test_verify_accepts_backed_and_rounded_numbers():
    r = a.verify(final("He's 32% below his first 15 minutes, with 4 sprints at 25.9 km/h."), EV, IDS, "Is he tired?")
    assert r["ok"], r["errors"]
    assert {n["ref"] for n in r["numbers"]} == {"r1", "r2"}


def test_verify_rejects_invented_number():
    r = a.verify(final("He has covered 9.4 km."), EV, IDS, "q")
    assert not r["ok"] and "9.4" in r["errors"][0]


def test_verify_units_must_match_the_field():
    ev = EV + [dict(ref="r3", tool="player_monitor", result={"live": {"hsr_m": 0, "speed_kmh": 18.4}})]
    assert not a.verify(final("HSR 0% vs his first 15 mins."), ev, IDS, "q")["ok"]
    assert a.verify(final("Running at 18.4 km/h."), ev, IDS, "q")["ok"]
    assert not a.verify(final("Running at 4 km/h."), ev, IDS, "q")["ok"]


def test_verify_ignores_scene_coordinates_as_evidence():
    r = a.verify(final("He is 12 metres from goal."), EV, IDS, "q")
    assert not r["ok"]


def test_verify_prefers_declared_ref():
    r = a.verify(final("Down 31.7%.", numbers=[{"label": "HSR vs first 15", "value": -31.7, "ref": "r1"}]), EV, IDS, "q")
    assert r["ok"] and r["numbers"][0]["ref"] == "r1" and r["numbers"][0]["label"] == "HSR vs first 15"


def test_verify_marks_ids_kinds_and_at_word():
    d = [dict(kind="ring", refs=["#P4"], tone="bad", at_word=99), dict(kind="ring", refs=["#P99"], tone="bad", at_word=0)]
    r = a.verify(final("Watch him.", say="Watch Rodri here", draw=d), EV, IDS, "q")
    assert not r["ok"] and any("#P99" in e for e in r["errors"])
    assert r["draw"][0]["at_word"] == 2 and r["draw"][0]["color"] == "danger"


def test_verify_no_injury_wording_and_no_ids_in_text():
    r = a.verify(final("No injury worries."), EV, IDS, "q")
    assert "injury" not in r["answer"].lower()
    assert not a.verify(final("#P4 is fine"), EV, IDS, "q")["ok"]


# ---- router -------------------------------------------------------------------------------------
class FakeStore:
    match_id, t0, t1, source = "test", 0.0, 5000.0, "statsbomb"
    pinfo = {"#P4": {"name": "Rodri", "num": 16, "team": "home"}}

    def frame(self, t):
        return {"ball": {"x": 50, "y": 34}, "players": [{"id": "#P4", "x": 50, "y": 30}]}


@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import ask_player
    import data

    monkeypatch.setattr(data, "store", lambda: FakeStore())
    monkeypatch.setattr(ask_player, "CACHE_FILE", tmp_path / "answers.jsonl")
    ask_player._cache.clear()
    calls = []

    def fake_ask(pid, q, t, on_step=None, history=None):
        calls.append((pid, q, t, history))
        if on_step:
            on_step("query", "Querying ClickHouse")
        return dict(id=pid, question=q, t=t, answer="ok", say="ok", draw=[], numbers=[], verified=True, trace_url=None)

    monkeypatch.setattr(a, "ask", fake_ask)
    monkeypatch.setattr(ask_player, "_submit", lambda *x: None)
    monkeypatch.setattr(ask_player, "_with_voice", lambda o: o)
    app = FastAPI()
    app.include_router(ask_player.router)
    return TestClient(app), calls


def test_router_ask_and_cache_reuse_never_ahead(client):
    c, calls = client
    r = c.post("/api/player/P4/ask", json={"question": "Is he tired?", "t": 1000})
    assert r.status_code == 200 and r.json()["answer"] == "ok"
    assert c.post("/api/player/%23P4/ask", json={"question": "is he tired", "t": 1060}).json()["cached"]
    c.post("/api/player/P4/ask", json={"question": "Is he tired?", "t": 990})  # earlier t: must not reuse t=1000
    assert len(calls) == 2 and calls[1][2] == 990


def test_submit_dedupes_player_question_while_queued(monkeypatch):
    import ask_player

    class Fut:
        def done(self):
            return False

    monkeypatch.setattr(ask_player._pool, "submit", lambda fn: Fut())
    ask_player._inflight.clear()
    first = ask_player._submit("#P4", "Is he tired?", 100.0)
    assert ask_player._submit("#P4", "is he tired", 130.0) is first
    assert ask_player._submit("#P4", "Is he tired?", 130.0, cap=False) is not first
    ask_player._inflight.clear()


def test_router_history_bypasses_cache_and_reaches_agent(client):
    c, calls = client
    c.post("/api/player/P4/ask", json={"question": "Is he tired?", "t": 1000})
    hist = [{"q": "Is he tired?", "a": "A bit."}]
    c.post("/api/player/P4/ask", json={"question": "Is he tired?", "t": 1000, "history": hist})
    assert len(calls) == 2 and calls[1][3] == hist


def test_verify_follow_ups_drop_numbers_and_ids():
    f = final("Fine.")
    f["follow_ups"] = ["Who covers that gap?", "Is #P4 next?", "Does he hit 30 km/h?", "Has he done this before?"]
    assert a.verify(f, EV, IDS, "q")["follow_ups"] == ["Who covers that gap?", "Has he done this before?"]


def test_router_404_and_400(client):
    c, _ = client
    assert c.post("/api/player/P99/ask", json={"question": "x", "t": 1}).status_code == 404
    assert c.post("/api/player/P4/ask", json={"question": " ", "t": 1}).status_code == 400


def test_router_suggest_and_stream(client):
    c, _ = client
    s = c.get("/api/player/P4/ask/suggest?t=100").json()
    assert [x["question"] for x in s["suggestions"]] == ["Is he tired?", "Should he come off?", "Who's he marking?"]
    body = c.get("/api/player/P4/ask/stream?q=Why%3F&t=100").text
    assert "event: step" in body and "event: answer" in body
