"""Ask the gaffer: the LLM writes pandas/SQL code, it runs in a Modal Sandbox with the read-only ClickHouse user,
network limited to the ClickHouse host, 60 s timeout. Answer, code, timing, rows and drawings come back.
"""
import json
import logging
import threading
import time

import pandas as pd

import ch
import config
import data
from agent import llm, tracing, verifier

log = logging.getLogger("sandbox")

APP_NAME = "moment-sandbox"
TIMEOUT_S = 60

PRELUDE = r'''
import json, os, sys
import pandas as pd
import clickhouse_connect
_c = clickhouse_connect.get_client(host=os.environ["CLICKHOUSE_HOST"], port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
                                   username=os.environ["CLICKHOUSE_USER"], password=os.environ["CLICKHOUSE_PASSWORD"],
                                   database=os.environ.get("CLICKHOUSE_DATABASE", "default"), secure=True)
MATCH_ID = os.environ["MATCH_ID"]
T = float(os.environ["T"])
_queries = []
import re as _re
def q(sql, params=None):
    sql = _re.sub(r"(?<![\w'])MATCH_ID(?![\w'])", "'" + MATCH_ID + "'", sql)
    sql = _re.sub(r"\{T\}", repr(T), sql)
    df = _c.query_df(sql, parameters=params or {})
    _queries.append({"sql": sql, "rows": len(df)})
    return df
_POS = """
SELECT f.t AS t, f.id AS id, if(pn.short_name = '', f.name, pn.short_name) AS name, f.team AS team,
       pn.position AS position, f.x AS x, f.y AS y, ifNull(f.speed, 0) AS speed
FROM frames AS f LEFT JOIN (SELECT id, short_name, position FROM player_names WHERE match_id = MATCH_ID) AS pn ON f.id = pn.id
WHERE f.match_id = MATCH_ID AND f.t >= {a:Float64} AND f.t <= {b:Float64}
ORDER BY f.t, f.id"""
def window(t0, t1):
    """All positions (players and the ball '#B') between t0 and t1, with short names and positions."""
    return q(_POS, {"a": round(float(t0), 1), "b": round(float(t1), 1)})
def frame(t=None):
    """Positions at the 10 Hz tick nearest t (default T). Goalkeepers have position 'Goalkeeper'."""
    t = round(float(T if t is None else t), 1)
    return window(t, t)
answer, rows, draw = "", [], []
'''

EPILOGUE = r'''
def _clean(v):
    try:
        if hasattr(v, "item"): v = v.item()
    except Exception: pass
    return v if isinstance(v, (str, int, float, bool, type(None))) else str(v)
if isinstance(rows, pd.DataFrame):
    rows = rows.head(20).to_dict(orient="records")
rows = [{k: _clean(v) for k, v in r.items()} for r in list(rows)[:20]]
print("__RESULT__" + json.dumps({"answer": str(answer), "rows": rows, "draw": draw, "queries": _queries}))
'''

TOOL = {
    "name": "run_analysis",
    "description": "Python code to run in a sandbox to answer the fan's question.",
    "strict": True,
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["code", "plan"],
        "properties": {
            "plan": {"type": "string", "description": "One sentence: how the code answers the question."},
            "code": {"type": "string", "description": "Python code. Use q(sql) for ClickHouse. Set answer, rows, draw."},
        },
    },
}

SYSTEM = """You are a football data analyst. Write Python that answers the fan's question from ClickHouse.
Environment: pandas as pd (import numpy yourself if needed). Helpers (prefer them, then do the maths in pandas):
- frame(t=None) -> DataFrame[t, id, name, team, position, x, y, speed] at the tick nearest t (default T), ball id '#B';
- window(t0, t1) -> the same columns for every 0.1 s tick between t0 and t1;
- q(sql, params=None) -> DataFrame for custom ClickHouse SQL (only for simple aggregates);
- MATCH_ID (str), T (float, current match second). `name` is already the player's short name.
Example start: df = frame(); ball = df[df.id == '#B'].iloc[0]; outfield = df[(df.team != 'ball') & (df.position != 'Goalkeeper')]
Keep the code short and avoid merges that rename columns. Set three variables:
- answer: one short spoken-style sentence with the result; every number in it must come from the query results;
  refer to players by name (no '#P' ids in the answer);
- rows: a list of dicts (or a DataFrame), at most 10 rows, the evidence;
- draw: a list of drawings {"type": "spotlight"|"ring"|"link", "refs": ["#P<n>", ...], "label": str, "color": "danger"|"safe"|"neutral"}
  using player ids from the data.
Inside SQL strings write the bare token MATCH_ID (q() replaces it with the quoted id) and {T} for the current time.
Tables (ClickHouse SQL; always filter match_id = MATCH_ID):
- frames(match_id, t Float64 seconds at 10 Hz, period, id '#P<n>' or '#B' ball, name, num, team 'home'|'away'|'ball',
  x Float32 metres 0-105 (home attacks right), y Float32 metres 0-68, speed Nullable(Float32) m/s, visible Bool)
- events(match_id, t, id, type, team, team_side, player_name, x, y, end_x, end_y, outcome, possession_team, xg)
- load_5min(match_id, t, id, name, team, minutes_on, ... ) per player per 5 minutes
- moments(match_id, moment_id, t, kind, title, score, team, facts)
- player_names(match_id, id, full_name, short_name, num, team, position, country): ALWAYS join it and use
  short_name for players in answer and rows (never the frames.name legal name)
Exclude goalkeepers (player_names.position = 'Goalkeeper') unless the question is about keepers. Sanity-check the
result makes football sense before writing the answer.
Keep queries small: aggregate in SQL (window functions welcome), use a t window around T when the question is
about "now" (for example T-600 to T). Never mention injuries; say load. No prints needed. Call run_analysis once."""


def _image():
    import modal

    return modal.Image.debian_slim(python_version="3.12").pip_install("pandas", "clickhouse-connect")


_warm = {"sb": None, "born": 0.0}
_sb_lock = threading.Lock()
WARM_TTL_S = 1500


def _new_sandbox():
    """A Sandbox for one run of agent-written code. It lives about 25 min at most, so a spare can wait warm."""
    import modal

    st = data.store()
    creds = ch.ro_credentials()
    creds["CLICKHOUSE_PORT"] = "443"  # ClickHouse Cloud serves HTTPS on 443 too; the TLS route allows 443 only
    app = modal.App.lookup(APP_NAME, create_if_missing=True)
    policy = modal.OutboundPolicy(routes=[modal.OutboundRoute.tls(domains=[creds["CLICKHOUSE_HOST"]]),
                                          modal.OutboundRoute.any().block()])
    return modal.Sandbox.create("sleep", "infinity", app=app, image=_image(), timeout=WARM_TTL_S + 120,
                                idle_timeout=600, outbound_policy=policy,
                                secrets=[modal.Secret.from_dict({**creds, "MATCH_ID": st.match_id, "T": "0"})])


def _terminate(sb):
    try:
        sb.terminate()
    except Exception:  # noqa: BLE001
        pass


def sandbox(fresh: bool = False):
    """A Sandbox no other run has used: the warm spare, or a new one. The caller terminates it."""
    with _sb_lock:
        sb, born = _warm["sb"], _warm["born"]
        _warm["sb"] = None
    if sb is not None:
        if not fresh and time.time() - born <= WARM_TTL_S:
            return sb
        _terminate(sb)
    return _new_sandbox()


def _scrub(text: str) -> str:
    """Drop the database host and password from what a script printed, as is or JSON-escaped."""
    creds = ch.ro_credentials()
    for v in (creds["CLICKHOUSE_PASSWORD"], creds["CLICKHOUSE_HOST"]):
        for shown in {v, json.dumps(v)[1:-1]} - {""}:
            text = text.replace(shown, "[redacted]")
    return text


def warm():
    """Keep one unused Sandbox ready for the next run."""
    def run():
        try:
            with _sb_lock:
                if _warm["sb"] is None:
                    _warm.update(sb=_new_sandbox(), born=time.time())
            log.info("warm sandbox ready")
        except Exception as e:  # noqa: BLE001
            log.warning("sandbox warm failed: %s", e)

    threading.Thread(target=run, daemon=True, name="sandbox-warm").start()


def run_code(code: str, t: float) -> dict:
    """Run code in its own Modal Sandbox. Returns {stdout, stderr, exit_code, ms, result, sandbox_id}."""
    t0 = time.perf_counter()
    src = PRELUDE.replace('T = float(os.environ["T"])', f"T = {float(t)!r}") + "\n" + code + "\n" + EPILOGUE
    for attempt in (0, 1):
        sb = sandbox(fresh=attempt == 1)
        try:
            p = sb.exec("python", "-c", src, timeout=TIMEOUT_S - 5)
            out, err = _scrub(p.stdout.read()), _scrub(p.stderr.read())
            p.wait()
            rc = p.returncode
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 1:
                raise
            log.warning("warm sandbox unusable, recreating: %s", str(e)[:120])
        finally:
            _terminate(sb)
    warm()
    ms = round((time.perf_counter() - t0) * 1000)
    result = None
    for line in out.splitlines():
        if line.startswith("__RESULT__"):
            result = json.loads(line[len("__RESULT__"):])
    return dict(stdout=out[-2000:], stderr=err[-2000:], exit_code=rc, ms=ms, result=result, sandbox_id=sb.object_id)


def ask(question: str, t=None) -> dict:
    st = data.store()
    t = float(t) if t is not None else st.t0 + 600
    ids = set(st.pinfo) | {"#B"}
    with tracing.trace("gaffer.ask", tags=[st.match_id, "ask", st.source], session_id=st.match_id,
                       input={"question": question, "t": t}) as tr:
        code, plan, run, err = "", "", None, None
        feedback = None
        for attempt in (1, 2, 3):
            msgs = [{"role": "user", "content": f"Question: {question}\nCurrent match time T = {t:.1f} s."}]
            if feedback:
                msgs += [{"role": "assistant", "content": f"Code:\n{code}"},
                         {"role": "user", "content": f"That failed:\n{feedback}\nFix the code and call run_analysis again."}]
            try:
                out = llm.call_tool("run_analysis", SYSTEM, msgs, TOOL, span_name="claude.plan", max_tokens=1500)
            except Exception as e:  # noqa: BLE001
                err = f"llm: {str(e)[:200]}"
                break
            code, plan = out.get("code", ""), out.get("plan", "")
            with tracing.span("sandbox.run", as_type="tool", input={"code": code, "t": t, "attempt": attempt}) as sp:
                try:
                    run = run_code(code, t)
                except Exception as e:  # noqa: BLE001
                    run = dict(stdout="", stderr=str(e)[:500], exit_code=-1, ms=0, result=None, sandbox_id=None)
                sp.update(output={"exit_code": run["exit_code"], "result": run["result"], "stderr": run["stderr"][-500:]},
                          metadata={"ms": run["ms"], "exit_code": run["exit_code"], "sandbox_id": run["sandbox_id"],
                                    "app": APP_NAME, "network": "ClickHouse host only", "timeout_s": TIMEOUT_S})
            if run["exit_code"] == 0 and run["result"]:
                break
            feedback = (run["stderr"] or run["stdout"] or "no result")[-1200:]
        res = (run or {}).get("result") or {}
        with tracing.span("verifier", as_type="guardrail", input={"draw": res.get("draw")}) as sp:
            draw, dropped = [], []
            for d in res.get("draw") or []:
                if not isinstance(d, dict):
                    continue
                refs = [r for r in d.get("refs", []) if r in ids]
                if not refs or d.get("type") not in verifier.DRAW_TYPES:
                    dropped.append(d)
                    continue
                d = {k: v for k, v in d.items() if k in ("type", "refs", "label", "color", "points")} | {"refs": refs}
                draw.append(d)
            answer = verifier.rewrite_wording(res.get("answer") or (err or "The analysis did not return an answer."))
            sp.update(output={"kept": len(draw), "dropped": dropped})
        script = verifier.log_draws({"beats": [{"beat": 1, "say": answer, "draw": draw}]}, f"m_ask_{int(t * 10)}",
                                    llm.model_name(), tr.trace_id, tr.url, score=False)
        out = dict(answer=answer, code=code, plan=plan,
                   sandbox=dict(ms=(run or {}).get("ms", 0), exit_code=(run or {}).get("exit_code", -1),
                                id=(run or {}).get("sandbox_id"), app=APP_NAME),
                   rows=res.get("rows") or [], draw=script["beats"][0]["draw"], queries=res.get("queries") or [],
                   trace_url=tr.url)
        if run and run["exit_code"] != 0:
            out["error"] = run["stderr"][-400:]
        tracing.score("sandbox_ok", 1 if run and run["exit_code"] == 0 else 0, trace_id=tr.trace_id)
        tr.update(output={"answer": answer, "exit_code": out["sandbox"]["exit_code"]})
    tracing.flush()
    if ch.enabled():
        ch.insert_df("ask_log", pd.DataFrame([dict(question=question, code=code, answer=answer,
                                                   ms=int(out["sandbox"]["ms"] or 0),
                                                   exit_code=int(out["sandbox"]["exit_code"]), rows=len(out["rows"]),
                                                   trace_id=tr.trace_id or "")]))
    return out
