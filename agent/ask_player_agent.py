"""Ask about this player: a Mistral tool-calling agent that answers a fan's question about one player at match time t.

Tools: query_clickhouse (read-only user, tables auto-scoped to this match and t <= now), player_monitor (the
/api/player/{id} payload), run_python (maths in a Modal Sandbox with no network), final_answer.
Verifier: every number in the answer, the spoken line and the mark labels must match a value returned by a tool.
If it cannot be backed after one retry, the fan gets no answer instead of an invented one.

Langfuse: `ask.player` agent root, a `generation` per Mistral call, a `retriever` per query, a `tool` for the
sandbox and the monitor, a `guardrail` for the verifier. Session = match id, tags ["ask", "player"].
"""
import json
import logging
import math
import numbers
import os
import re
import threading
import time

import config
import data
from agent import tracing, verifier

log = logging.getLogger("ask_player")

MODEL = os.getenv("ASK_MODEL", "mistral-medium-latest")
TABLES = ("frames", "events", "load_5min", "moments", "freeze")
MARK_KINDS = ["ring", "arrow", "line", "gap", "zone", "spotlight", "badge", "check", "cross"]
TONES = ["neutral", "good", "bad", "key"]
TONE_COLOR = {"bad": "danger", "good": "safe", "neutral": "neutral", "key": "neutral"}
MAX_ROUNDS = 7
BUDGET_S = float(os.getenv("ASK_BUDGET_S", "40"))
ROW_CAP = 40
NO_ANSWER = "I can't back that up with the tracking numbers yet, so I won't guess."
SANDBOX_APP = "moment-sandbox"

SQL_SCOPE_NOTE = ("Each table name is replaced by a subquery already filtered to this match and to t <= now "
                  "(load_5min: windows that finished by now). Do not filter match_id yourself. "
                  "Combine tables with JOIN ... ON or CROSS JOIN: comma joins, quoted identifiers and table functions "
                  "are rejected.")

SYSTEM = f"""You are a sharp, friendly TV football pundit answering a fan's question about ONE player on a live
second-screen. The match clock is frozen at `now` (seconds from kick-off). You only know what happened up to now.

Work with tools, then call final_answer exactly once:
- player_monitor(id): the player's live load card (distance, high-speed running, sprints, fatigue vs his own first
  15 minutes, load risk level, 15-minute Monte Carlo forecast). Start here for tiredness / substitution questions.
- query_clickhouse(sql): ClickHouse SQL over these tables. {SQL_SCOPE_NOTE}
  frames(t Float64 s at 10 Hz, period, id '#P<n>' or '#B' for the ball, name, num, team 'home'|'away'|'ball',
         x Float32 metres 0-105 (home attacks right), y Float32 metres 0-68, speed Nullable(Float32) m/s, visible Bool)
  events(t, id '#P<n>' actor, idx, period, minute, second, type ('Pass','Carry','Pressure','Duel','Dispossessed',
         'Miscontrol','Ball Recovery','Interception','Shot','Clearance','Dribble',...), subtype, team, team_side
         'home'|'away', to_id (pass target id), player_name, x, y, end_x, end_y, outcome (NULL = success for passes),
         under_pressure Bool, possession_team, xg)
  load_5min(t window start s, id, name, team, minute_start, minutes_on, distance_m, hsr_m, sprints, pressures, duels,
            passes, load_index)
  freeze(t, id, event_idx, team, teammate, actor, keeper, x, y)  -- StatsBomb 360 snapshot positions at events
  moments(t, id, kind, title, payload)
  Tips: speed > 5.5 m/s is high-speed running, > 7 m/s a sprint. The latest frame is
  `t = (SELECT max(t) FROM frames)`. Distance between players: sqrt(pow(a.x-b.x,2)+pow(a.y-b.y,2)).
  Use ClickHouse functions (argMax, countIf, avgIf, round). Keep results small (aggregate, LIMIT 20).
- run_python(code, inputs): Python with numpy as np, pandas as pd, math. `results` is a dict of earlier tool results
  by ref (only the refs listed in inputs); assign the output to `result`. Use it for ANY arithmetic: conversions
  (m/s to km/h), differences, percentages, averages that are not already in a tool result.

Reading the load card: fatigue.pct_vs_first15 is his high-speed running in the last completed 5 minutes vs his own
first 15 minutes (below -20 = a clear drop, a tiredness sign; it can also reflect his role in that spell).
load_risk.level (low/elevated/high) is about a recent load spike (acute_chronic = last 5 min / match average).
forecast gives p10/p50/p90 HSR per 5 min for the next 15 minutes; suggestion is a sub window when the forecast drops.
Be balanced and honest: say what the numbers show, and what they can't tell.

Rules for final_answer:
- answer: 1-2 short sentences for the screen. say: the same idea as one spoken line, max 28 words.
- Back the answer with 1-3 concrete numbers from tool results (in answer and say, with units: metres, km/h, %,
  sprints), unless the data genuinely cannot answer. List each in numbers with its ref.
- Always draw at least one mark: a ring (tone key) on the player, at_word = the index of his name in say.
- Every number you write (answer, say, labels) must be copied from a tool result (same value, rounded at most to
  the shown decimals). Never estimate, never do mental maths. Do not state clock times. If the data can't answer,
  say so plainly without numbers.
- Refer to players by name in answer/say, never '#P4'. Ids (#P<n>, #B) go only in draw refs.
- Never use the word injury or give medical advice; talk about load ("red-zone load"). No betting talk.
- draw: 1-3 telestrator marks. kind in {MARK_KINDS}; tone in {TONES} (bad = threat/problem, good = right
  decision, key = the main focus). refs = ids of players on the pitch now. gap needs two refs and a metres label from
  a tool result. arrow/zone/line may use points [[x,y],...] in metres. at_word = 0-based index of the word in `say`
  that names the thing (the player's name, 'gap', 'here'), so the mark lands as it is spoken.
- numbers: each number you used, with a short label and the tool ref it came from.
- follow_ups: 2-3 smart next questions about this player or this moment (e.g. "Who should cover that gap?",
  "Has he done this before in the match?"). If the question is vague, answer what you can and make the first
  follow-up a clarifying question.
- Ground tactical answers (gaps, lines, pressure, marking) in where the ball is: the ball is #B in r0."""

TOOLS = [
    {"type": "function", "function": {
        "name": "player_monitor", "description": "The player's live load card at now (from /api/player/{id}).",
        "parameters": {"type": "object", "properties": {"id": {"type": "string", "description": "#P<n>"}},
                       "required": ["id"]}}},
    {"type": "function", "function": {
        "name": "query_clickhouse", "description": "Run one read-only ClickHouse SELECT. " + SQL_SCOPE_NOTE,
        "parameters": {"type": "object", "properties": {
            "sql": {"type": "string"}, "purpose": {"type": "string", "description": "What this query checks"}},
            "required": ["sql"]}}},
    {"type": "function", "function": {
        "name": "run_python", "description": "Run Python in a Modal Sandbox over earlier results. Set `result`.",
        "parameters": {"type": "object", "properties": {
            "code": {"type": "string"},
            "inputs": {"type": "array", "items": {"type": "string"}, "description": "refs like r1, r2"}},
            "required": ["code"]}}},
    {"type": "function", "function": {
        "name": "final_answer", "description": "Return the verified answer with telestrator marks.",
        "parameters": {"type": "object", "properties": {
            "answer": {"type": "string"}, "say": {"type": "string"},
            "draw": {"type": "array", "items": {"type": "object", "properties": {
                "kind": {"type": "string", "enum": MARK_KINDS}, "refs": {"type": "array", "items": {"type": "string"}},
                "tone": {"type": "string", "enum": TONES}, "label": {"type": "string"},
                "at_word": {"type": "integer"},
                "points": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}},
                "required": ["kind", "refs", "tone", "at_word"]}},
            "numbers": {"type": "array", "items": {"type": "object", "properties": {
                "label": {"type": "string"}, "value": {"type": "number"}, "ref": {"type": "string"}},
                "required": ["label", "value", "ref"]}},
            "follow_ups": {"type": "array", "items": {"type": "string"},
                           "description": "2-3 short follow-up questions the fan could tap next, no numbers"}},
            "required": ["answer", "say", "draw", "numbers", "follow_ups"]}}},
]


# ---- ClickHouse (read-only user) ---------------------------------------------------------------
_ro = {"client": None}
_ro_lock = threading.Lock()


def _ro_client():
    with _ro_lock:
        if _ro["client"] is None:
            import clickhouse_connect

            _ro["client"] = clickhouse_connect.get_client(
                host=config.env("CLICKHOUSE_HOST"), port=int(config.env("CLICKHOUSE_PORT") or 8443),
                username=config.env("CLICKHOUSE_READONLY_USER"), password=config.env("CLICKHOUSE_READONLY_PASSWORD"),
                database=config.env("CLICKHOUSE_DATABASE") or "default", secure=True, connect_timeout=8,
                send_receive_timeout=15, autogenerate_session_id=False)
        return _ro["client"]


_KW = ("WHERE|PREWHERE|GROUP|ORDER|LIMIT|JOIN|LEFT|RIGHT|INNER|FULL|CROSS|ANY|ALL|ASOF|ARRAY|ON|USING|FINAL|"
       "SETTINGS|UNION|HAVING|WINDOW|SAMPLE|FORMAT|QUALIFY|GLOBAL|SEMI|ANTI|OUTER|PASTE|INTERSECT|EXCEPT")
_TABLE_RE = re.compile(rf"\b(FROM|JOIN)\s+(?:default\.)?({'|'.join(TABLES)})\b(?!\s*\()"
                       rf"(?:\s+AS\s+([A-Za-z_]\w*)|\s+(?!(?:{_KW})\b)([A-Za-z_]\w*))?", re.I)
_LITERAL_RE = re.compile(r"('(?:[^'\\]|\\.|'')*')|--[^\n]*|/\*.*?\*/", re.S)
_TOKEN_RE = re.compile(r"'@\d+'|\w+|\S")
_CLAUSE = set("WHERE PREWHERE GROUP HAVING WINDOW QUALIFY ORDER LIMIT OFFSET UNION INTERSECT EXCEPT".split())
_OPERATOR = set("ON USING AND OR NOT XOR LIKE ILIKE REGEXP BETWEEN IN IS DIV MOD AS CASE WHEN THEN ELSE FROM JOIN "
                "DISTINCT INTERVAL".split())
_IN_FUNC = re.compile(r"(global)?(not)?(null)?in(ignoreset)?", re.I)
_BANNED = re.compile(r"\b(INSERT|ALTER|DROP|CREATE|TRUNCATE|RENAME|GRANT|REVOKE|KILL|SYSTEM|OPTIMIZE|ATTACH|DETACH|"
                     r"OUTFILE|SETTINGS)\b|\bsystem\.|\b(url|file|remote|remoteSecure|s3|mysql|postgresql|hdfs|"
                     r"input|cluster|executable)\s*\(", re.I)


def _check_sources(s: str):
    """Raise unless everything the query reads is a subquery, a CTE in scope or a table that _TABLE_RE rewrites."""
    toks = [(m.group(), m.start()) for m in _TOKEN_RE.finditer(s)]

    def at(i):
        return toks[i][0] if 0 <= i < len(toks) else ""

    def up(i):
        return at(i).upper()

    def level(i):  # one per open bracket; `sources` is true between FROM and the next clause
        return dict(sources=False, defines=up(i) == "WITH", ctes=set(), cte=None)

    def is_cte(name):
        return any(name in lv["ctes"] for lv in stack)

    stack = [level(0)]
    for i, (tok, pos) in enumerate(toks):
        w, prev, nxt, top = tok.upper(), up(i - 1), at(i + 1), stack[-1]
        if tok in ("(", "[", "{"):
            stack.append(level(i + 1))
        elif tok in (")", "]", "}"):
            stack.pop()
            if not stack:
                raise ValueError("unbalanced brackets")
            if stack[-1]["cte"]:  # usable only once its own definition has closed
                stack[-1]["ctes"].add(stack[-1]["cte"])
                stack[-1]["cte"] = None
        elif tok == ",":
            if top["sources"]:
                raise ValueError("comma joins are not allowed; use JOIN ... ON or CROSS JOIN, and USING (a, b)")
        elif w == "AS":
            if up(i + 1) in _CLAUSE | _OPERATOR | {"ARRAY"}:
                raise ValueError(f"{nxt} is a reserved word; pick another alias")
        elif w in ("FROM", "JOIN"):
            top["sources"] = True
            if not (nxt == "(" and up(i + 2) in ("SELECT", "WITH") or _TABLE_RE.match(s, pos)
                    or is_cte(nxt) and at(i + 2) not in (".", "(")):
                raise ValueError(f"{nxt or 'that'} is not allowed after {w}; use {', '.join(TABLES)}")
        elif w == "IN":
            if nxt == "(" and up(i + 2) not in ("SELECT", "WITH"):
                depth, j = 1, i + 2
                while depth and j < len(toks):
                    if re.match(r"[A-Za-z_]", at(j)) and not is_cte(at(j)) \
                            and up(j) not in ("NULL", "TRUE", "FALSE"):
                        raise ValueError(f"{at(j)} is not allowed inside IN (...); list values or use a subquery")
                    depth += {"(": 1, ")": -1}.get(at(j), 0)
                    j += 1
            elif re.match(r"[A-Za-z_]", nxt) and not is_cte(nxt):
                raise ValueError(f"{nxt} is not allowed after IN; list values or use a subquery")
        elif nxt == "(" and _IN_FUNC.fullmatch(tok):
            raise ValueError(f"{tok}() is not allowed; use IN")
        elif w in _CLAUSE:
            # after an operator ClickHouse reads the word as a column name, so the FROM list would still be open
            if top["sources"] and (prev in _OPERATOR or not re.fullmatch(r"\w+|'@\d+'|[)\]]", prev)):
                raise ValueError(f"{tok} is a reserved word; it cannot be a column name here")
            top["sources"] = False
        elif w == "SELECT":
            top["defines"] = False
        elif top["defines"] and prev in ("WITH", ",") and nxt.upper() == "AS" and at(i + 2) == "(" \
                and up(i + 3) in ("SELECT", "WITH"):
            top["cte"] = tok
    if len(stack) != 1:
        raise ValueError("unbalanced brackets")


def scope_sql(sql: str, match_id: str, now: float) -> str:
    """Rewrite every allowed table into a subquery filtered to this match and t <= now. Rejects anything else."""
    literals = []

    def mask(m):  # strings become '@n' so their text can't be read as SQL; comments are dropped
        if not m.group(1):
            return " "
        literals.append(m.group(1))
        return f"'@{len(literals) - 1}'"

    s = _LITERAL_RE.sub(mask, sql).strip().rstrip(";").strip()
    if ";" in s:
        raise ValueError("one statement only")
    if not re.match(r"^\s*(SELECT|WITH)\b", s, re.I):
        raise ValueError("only SELECT / WITH queries are allowed")
    if _BANNED.search(s):
        raise ValueError("that statement or table function is not allowed")
    if re.search(r"[^\t\n\r -~]|[\"`#$\\]", s) or "'" in re.sub(r"'@\d+'", "", s):
        raise ValueError("quoted identifiers and special characters are not allowed; use plain names and '...' strings")
    _check_sources(s)
    mid = match_id.replace("'", "")

    def rep(m):
        kw, tbl = m.group(1), m.group(2).lower()
        alias = m.group(3) or m.group(4) or tbl
        cond = f"t + 300 <= {now:.2f}" if tbl == "load_5min" else f"t <= {now:.2f}"
        return f"{kw} (SELECT * FROM default.{tbl} WHERE match_id = '{mid}' AND {cond}) AS {alias}"

    return re.sub(r"'@(\d+)'", lambda m: literals[int(m.group(1))], _TABLE_RE.sub(rep, s))


def _clean(v):
    if hasattr(v, "item"):
        try:
            v = v.item()
        except Exception:  # noqa: BLE001
            pass
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else round(v, 3)
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v if isinstance(v, (str, int, bool, type(None))) else str(v)


def run_query(sql: str, match_id: str, now: float) -> dict:
    import ch

    scoped = scope_sql(sql, match_id, now)
    t0 = time.perf_counter()
    err = None
    with tracing.span("query_clickhouse", as_type="retriever", input={"sql": scoped, "fan_sql": sql},
                      metadata={"user": "read-only", "now": now}) as sp:
        try:
            df = _ro_client().query_df(scoped)
            rows = [{k: _clean(v) for k, v in r.items()} for r in df.head(ROW_CAP).to_dict(orient="records")]
            n = len(df)
        except Exception as e:  # noqa: BLE001
            err, rows, n = str(e).split("\n")[0][:400], [], 0
        ms = round((time.perf_counter() - t0) * 1000, 1)
        sp.update(output={"rows": n, "ms": ms, "error": err, "preview": rows[:5]})
    ch.QUERY_LOG.append({"qid": f"ask{int(time.time() * 1000) % 10**8}", "sql": scoped, "rows": n, "ms": ms,
                         "engine": "clickhouse", "tag": "ask.player", "error": err, "ts": time.time()})
    out = dict(sql=scoped, rows=rows, n_rows=n, ms=ms)
    if err:
        out["error"] = err
    return out


# ---- Modal Sandbox (no network) ------------------------------------------------------------------
_sb = {"sb": None, "born": 0.0}
_sb_lock = threading.Lock()
PY_PRELUDE = "import json, math, statistics\nimport numpy as np\nimport pandas as pd\nresult = None\n"
PY_EPILOGUE = r'''
def _c(v):
    if hasattr(v, "tolist"): v = v.tolist()
    if isinstance(v, pd.DataFrame): v = v.head(40).to_dict(orient="records")
    if isinstance(v, pd.Series): v = v.head(40).to_dict()
    if isinstance(v, dict): return {str(k): _c(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [_c(x) for x in v][:60]
    if isinstance(v, float): return None if v != v else round(v, 3)
    if hasattr(v, "item"): return _c(v.item())
    return v if isinstance(v, (str, int, bool, type(None))) else str(v)
print("__RESULT__" + json.dumps(_c(result)))
'''


def _sandbox():
    import modal

    if _sb["sb"] is not None and time.time() - _sb["born"] < 500:
        return _sb["sb"]
    if _sb["sb"] is not None:
        try:
            _sb["sb"].terminate()
        except Exception:  # noqa: BLE001
            pass
    app = modal.App.lookup(SANDBOX_APP, create_if_missing=True)
    img = modal.Image.debian_slim(python_version="3.12").pip_install("numpy", "pandas")
    _sb["sb"] = modal.Sandbox.create(app=app, image=img, timeout=600, block_network=True, cpu=1.0, memory=1024)
    _sb["born"] = time.time()
    return _sb["sb"]


def run_python(code: str, inputs: dict) -> dict:
    script = PY_PRELUDE + f"results = json.loads({json.dumps(json.dumps(inputs))})\n" + code + "\n" + PY_EPILOGUE
    t0 = time.perf_counter()
    with tracing.span("run_python", as_type="tool", input={"code": code, "inputs": list(inputs)},
                      metadata={"runtime": "Modal Sandbox", "app": SANDBOX_APP, "network": "blocked"}) as sp:
        out = dict(result=None, stdout="", stderr="", exit_code=-1)
        sid = None
        with _sb_lock:
            for attempt in (1, 2):
                try:
                    sb = _sandbox()
                    sid = sb.object_id
                    p = sb.exec("python", "-c", script, timeout=25)
                    so, se = p.stdout.read(), p.stderr.read()
                    p.wait()
                    out.update(stdout=so[-1500:], stderr=se[-1500:], exit_code=p.returncode)
                    for line in so.splitlines():
                        if line.startswith("__RESULT__"):
                            out["result"] = json.loads(line[len("__RESULT__"):])
                    break
                except Exception as e:  # noqa: BLE001
                    out["stderr"] = str(e)[:400]
                    _sb["sb"] = None
        ms = round((time.perf_counter() - t0) * 1000)
        out["ms"] = ms
        sp.update(output={"result": out["result"], "exit_code": out["exit_code"], "stderr": out["stderr"][-300:]},
                  metadata={"ms": ms, "sandbox_id": sid, "exit_code": out["exit_code"], "containers": 1})
    out["sandbox_id"] = sid
    out["stdout"] = "\n".join(l for l in out["stdout"].splitlines() if not l.startswith("__RESULT__"))[-800:]
    return out


def warm_sandbox():
    try:
        with _sb_lock:
            _sandbox()
    except Exception as e:  # noqa: BLE001
        log.warning("sandbox warm failed: %s", str(e)[:200])


# ---- player monitor -------------------------------------------------------------------------------
_shared_ch = threading.Lock()  # the API's ClickHouse client is one session: one ask worker at a time uses it


def monitor(pid: str, t: float) -> dict:
    import player

    with tracing.span("player_monitor", as_type="tool", input={"id": pid, "t": t}) as sp:
        with _shared_ch:
            out = player.monitor(pid, t) or {"error": f"unknown player {pid}"}
        slim = {k: v for k, v in out.items() if k not in ("trace_url", "why_id", "data_note")}
        sp.update(output={"fatigue": out.get("fatigue"), "load_risk": out.get("load_risk")})
    return slim


def _monitor_sql(path: str, pid: str, t: float) -> str:
    import ch
    import player

    st = data.store()
    p = dict(m=st.match_id, pid=pid, t=float(t))
    head = path.split(".")[0].split("[")[0]
    if head == "live" and any(k in path for k in ("pressures", "duels", "passes")):
        return ch._render(player.SQL_EVENTS.strip(), p)
    sql = {"live": player.SQL_LIVE, "minutes_on": player.SQL_LIVE, "series": player.SQL_SERIES,
           "fatigue": player.SQL_FATIGUE, "load_risk": player.SQL_FATIGUE}.get(head)
    if sql:
        return ch._render(sql.strip(), p)
    if head == "forecast":
        return f"-- Monte Carlo forecast over the 5-minute series (/api/player/{pid}?t={t:.1f})\n" + \
               ch._render(player.SQL_SERIES.strip(), p)
    return f"-- GET /api/player/{pid}?t={t:.1f}"


# ---- verifier -------------------------------------------------------------------------------------
_NUM = re.compile(r"(?<![#\w.])(-?\d[\d,]*(?:\.\d+)?)")


def numbers_in(text: str):
    text = re.sub(r"#[PB]\d*", " ", text or "")
    out = []
    for m in _NUM.finditer(text):
        raw = m.group(1).replace(",", "")
        try:
            out.append((raw, float(raw), text[m.end():m.end() + 12]))
        except ValueError:
            pass
    return out


def _flatten(obj, path=""):
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, numbers.Real):
        if not (math.isnan(float(obj)) or math.isinf(float(obj))):
            yield path, float(obj)
    elif isinstance(obj, str):
        if len(obj) < 300:
            for raw, v, _ in numbers_in(obj):
                yield path, v
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _flatten(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj[:200]):
            yield from _flatten(v, f"{path}[{i}]")


def matches(raw: str, n: float, v: float) -> bool:
    a, b = abs(n), abs(v)
    if abs(a - b) <= max(1e-6, 0.002 * b):
        return True
    dec = len(raw.split(".")[1]) if "." in raw else 0
    return round(b, dec) == round(a, dec) or (dec == 0 and abs(a - b) < 0.5 and b >= 10)


UNIT_FIELDS = {"%": re.compile(r"pct|percent|ratio|share|rate|change|index|vs_", re.I),
               "km/h": re.compile(r"kmh|km_h|kph", re.I)}


def unit_of(after: str) -> str:
    s = (after or "").lstrip().lower()
    if s.startswith("%") or s.startswith("percent") or s.startswith("per cent"):
        return "%"
    if s.startswith("km/h") or s.startswith("kmh") or s.startswith("kph"):
        return "km/h"
    return ""


def unit_ok(unit: str, ref: str, path: str, evidence: list) -> bool:
    """A % or km/h figure must come from a field named for it, or from Python the model ran."""
    if not unit:
        return True
    tool = next((e["tool"] for e in evidence if e["ref"] == ref), "")
    return tool == "run_python" or bool(UNIT_FIELDS[unit].search(path))


def verify(final: dict, evidence: list, valid_ids: set, question: str) -> dict:
    """Check numbers against tool results and marks against real ids. Returns {ok, errors, numbers, draw}."""
    errors, numbers, seen = [], [], set()
    pool = [(e["ref"], path, v) for e in evidence for path, v in _flatten(e["result"])]
    q_nums = {v for _, v, _ in numbers_in(question)}
    model_nums = final.get("numbers") or []
    say = verifier.rewrite_wording(str(final.get("say") or "").strip())
    answer = verifier.rewrite_wording(str(final.get("answer") or "").strip())
    marks = []
    words = say.split()
    for d in final.get("draw") or []:
        if not isinstance(d, dict):
            continue
        kind = d.get("kind") or d.get("type")
        refs = [r for r in (d.get("refs") or []) if isinstance(r, str)]
        bad = [r for r in refs if r not in valid_ids]
        if kind not in MARK_KINDS:
            errors.append(f"mark kind {kind!r} is not one of {MARK_KINDS}")
            continue
        if bad:
            errors.append(f"mark {kind} uses id(s) {bad} that are not on the pitch now")
            continue
        if kind == "gap" and len(refs) != 2:
            errors.append("a gap mark needs exactly two refs")
            continue
        try:
            at = int(d.get("at_word") or 0)
        except (TypeError, ValueError):
            at = 0
        m = dict(type=kind, kind=kind, refs=refs, tone=d.get("tone") if d.get("tone") in TONES else "neutral",
                 at_word=max(0, min(at, max(0, len(words) - 1))))
        m["color"] = TONE_COLOR[m["tone"]]
        if d.get("label"):
            m["label"] = verifier.rewrite_wording(str(d["label"]))[:40]
        pts = d.get("points")
        if isinstance(pts, list):
            ok_pts = [[round(min(105, max(0, float(p[0]))), 2), round(min(68, max(0, float(p[1]))), 2)]
                      for p in pts if isinstance(p, (list, tuple)) and len(p) >= 2
                      and all(isinstance(c, (int, float)) for c in p[:2])]
            if ok_pts:
                m["points"] = ok_pts
        marks.append(m)
    texts = [("answer", answer), ("say", say)] + [(f"label of {m['kind']}", m.get("label", "")) for m in marks]
    loose = [(ref, path, v) for ref, path, v in pool
             if not (ref == "r0" and re.search(r"\.(x|y|num)$", path))]
    for where, text in texts:
        for raw, n, after in numbers_in(text):
            if n in q_nums:
                continue
            if n in (5.0, 15.0) and re.match(r"\s*(-\s*)?min", after, re.I):
                continue
            if n == 15.0 and re.search(r"first[\s-]*15", text, re.I):
                continue
            refs = {x.get("ref") for x in model_nums if isinstance(x, dict)
                    and isinstance(x.get("value"), (int, float)) and matches(raw, n, x["value"])}
            unit = unit_of(after)
            ok_unit = (lambda ref, path: unit_ok(unit, ref, path, evidence))
            hit = next(((ref, path, v) for ref, path, v in pool
                        if ref in refs and matches(raw, n, v) and ok_unit(ref, path)), None) or \
                next(((ref, path, v) for ref, path, v in loose if matches(raw, n, v) and ok_unit(ref, path)), None)
            if hit is None:
                errors.append(f"{where}: the number {raw}{' ' + unit if unit else ''} is not in any tool result"
                              f"{' as a ' + unit + ' field' if unit else ''}. Use run_python to compute it or drop it.")
                continue
            ref, path, v = hit
            if (ref, path) in seen:
                continue
            seen.add((ref, path))
            label = next((x.get("label") for x in model_nums if isinstance(x, dict)
                          and isinstance(x.get("value"), (int, float)) and matches(raw, n, x["value"])), None)
            numbers.append(dict(label=label or path.replace("_", " "), value=round(v, 3), shown=raw, ref=ref, path=path))
    if not answer:
        errors.append("answer is empty")
    if re.search(r"#P\d+", answer + " " + say):
        errors.append("use player names, not #P ids, in answer and say")
    follow = [verifier.rewrite_wording(str(f).strip())[:90] for f in (final.get("follow_ups") or [])
              if isinstance(f, str) and f.strip() and not re.search(r"\d|#P", f)][:3]
    return dict(ok=not errors, errors=errors, numbers=numbers, draw=marks, answer=answer, say=say, follow_ups=follow)


# ---- agent loop -----------------------------------------------------------------------------------
def _mistral():
    from agent import llm

    return llm._mistral()


def _call_llm(messages: list, round_no: int):
    with tracing.span(f"mistral.round{round_no}", as_type="generation", input=messages, model=MODEL,
                      metadata={"provider": "mistral", "tools": [t["function"]["name"] for t in TOOLS]}) as sp:
        t0 = time.perf_counter()
        r = _mistral().chat.complete(model=MODEL, messages=messages, tools=TOOLS, tool_choice="any",
                                     temperature=0.2, max_tokens=1200, parallel_tool_calls=False)
        msg = r.choices[0].message
        usage = {"input": r.usage.prompt_tokens, "output": r.usage.completion_tokens} if r.usage else None
        calls = [dict(id=c.id, name=c.function.name, arguments=c.function.arguments) for c in (msg.tool_calls or [])]
        sp.update(output={"content": msg.content, "tool_calls": calls}, usage_details=usage,
                  metadata={"ms": round((time.perf_counter() - t0) * 1000), "finish": str(r.choices[0].finish_reason)})
    return msg, calls, usage


def _args(raw):
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}


def _scene(pid: str, now: float, match_id: str) -> dict:
    sql = ("SELECT id, name, num, team, round(x, 1) AS x, round(y, 1) AS y, round(ifNull(speed, 0), 1) AS speed_ms "
           "FROM frames WHERE t = (SELECT max(t) FROM frames) ORDER BY team, id")
    return run_query(sql, match_id, now)


def ask(pid: str, question: str, t: float, on_step=None, history=None) -> dict:
    """Answer `question` about player `pid` at match time `t`. Contract: {answer, say, draw, numbers, trace_url}."""
    st = data.store()
    t = float(min(max(t if t is not None else st.t1, st.t0), st.t1))
    question = (question or "").strip()[:300]
    started = time.perf_counter()
    step = on_step or (lambda *_: None)
    inf = st.pinfo.get(pid)
    if inf is None:
        raise KeyError(pid)
    from agent import analyst

    name = analyst.spoken(st, pid)
    steps, evidence = [], []
    result = None
    attempts = 0
    with tracing.trace("ask.player", tags=["ask", "player"], session_id=st.match_id, as_type="agent",
                       metadata={"player": pid, "t": round(t, 1), "source": st.source, "match_id": st.match_id},
                       input={"id": pid, "question": question, "t": round(t, 1)}) as tr:
        step("scene", "Reading the pitch at this moment from ClickHouse")
        scene = _scene(pid, t, st.match_id)
        on_pitch = {r["id"] for r in scene.get("rows", []) if r.get("id")}
        valid = (on_pitch or set(st.pinfo)) | {"#B"}
        evidence.append(dict(ref="r0", tool="query_clickhouse", result=scene, sql=scene["sql"]))
        steps.append(dict(tool="query_clickhouse", ref="r0", purpose="pitch at now", ms=scene["ms"],
                          rows=scene["n_rows"]))
        step("monitor", "Reading his load card")
        t1 = time.perf_counter()
        card = monitor(pid, t)
        evidence.append(dict(ref="r1", tool="player_monitor", result=card, pid=pid, t=t))
        steps.append(dict(tool="player_monitor", ref="r1", id=pid, ms=round((time.perf_counter() - t1) * 1000)))
        intro = (f"Player: {pid} \"{name}\" ({inf.get('team')}, shirt {inf.get('num')}, full name {inf.get('name')}).\n"
                 f"now = {t:.1f} s (minute {int(t // 60)}).\nFan's question: {question}\n\n"
                 f"r0 = everyone on the pitch at now (query_clickhouse):\n"
                 f"{json.dumps(scene.get('rows', []), separators=(',', ':'))}\n\n"
                 f"r1 = player_monitor({pid}) at now:\n{json.dumps(card, default=str, separators=(',', ':'))[:5000]}")
        turns = [h for h in (history or []) if isinstance(h, dict) and h.get("q")][-4:]
        if turns:
            intro += "\n\nEarlier in this chat (context only; numbers must still come from tool results now):\n" + \
                     "\n".join(f"Fan: {str(h['q'])[:200]}\nYou: {str(h.get('a') or '')[:300]}" for h in turns)
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": intro}]
        n_ref = 1
        for round_no in range(1, MAX_ROUNDS + 1):
            if time.perf_counter() - started > BUDGET_S:
                break
            step("think", "Mistral is choosing the next check" if round_no > 1 else "Mistral is planning")
            try:
                msg, calls, _ = _call_llm(messages, round_no)
            except Exception as e:  # noqa: BLE001
                log.warning("mistral failed: %s", str(e)[:300])
                steps.append(dict(tool="mistral", error=str(e)[:200]))
                break
            if not calls:
                messages.append({"role": "assistant", "content": msg.content or ""})
                messages.append({"role": "user", "content": "Use a tool, or call final_answer."})
                continue
            messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments":
                    c["arguments"] if isinstance(c["arguments"], str) else json.dumps(c["arguments"])}} for c in calls]})
            done = False
            for c in calls:
                a = _args(c["arguments"])
                if c["name"] == "final_answer":
                    attempts += 1
                    step("verify", "Checking every number against the tool results")
                    with tracing.span("verifier", as_type="guardrail", input={"final": a, "attempt": attempts}) as sp:
                        result = verify(a, evidence, valid, question)
                        sp.update(output={"ok": result["ok"], "errors": result["errors"],
                                          "numbers": len(result["numbers"])})
                    if result["ok"]:
                        content, done = "verified", True
                    else:
                        content = "Verifier rejected the answer:\n- " + "\n- ".join(result["errors"]) + \
                                  "\nFix it (copy numbers exactly from tool results, or use run_python), then call " \
                                  "final_answer again."
                        if attempts >= 2:
                            done = True
                    messages.append({"role": "tool", "name": c["name"], "content": content, "tool_call_id": c["id"]})
                    continue
                n_ref += 1
                ref = f"r{n_ref}"
                if c["name"] == "query_clickhouse":
                    step("query", a.get("purpose") or "Querying ClickHouse")
                    try:
                        res = run_query(str(a.get("sql") or ""), st.match_id, t)
                    except ValueError as e:
                        res = dict(error=str(e), rows=[], n_rows=0, ms=0, sql=str(a.get("sql") or ""))
                    evidence.append(dict(ref=ref, tool="query_clickhouse", result=res.get("rows"), sql=res["sql"]))
                    steps.append(dict(tool="query_clickhouse", ref=ref, purpose=a.get("purpose"), ms=res["ms"],
                                      rows=res.get("n_rows"), error=res.get("error")))
                    payload = {k: v for k, v in res.items() if k != "sql"}
                elif c["name"] == "player_monitor":
                    step("monitor", "Reading the load card")
                    want = str(a.get("id") or pid)
                    want = want if want.startswith("#") else f"#{want}"
                    t0 = time.perf_counter()
                    res = monitor(want if want in st.pinfo else pid, t)
                    evidence.append(dict(ref=ref, tool="player_monitor", result=res, pid=want, t=t))
                    steps.append(dict(tool="player_monitor", ref=ref, id=want,
                                      ms=round((time.perf_counter() - t0) * 1000)))
                    payload = res
                elif c["name"] == "run_python":
                    step("python", "Running the maths in a Modal Sandbox")
                    ins = {r: e["result"] for e in evidence for r in [e["ref"]]
                           if r in (a.get("inputs") or [e2["ref"] for e2 in evidence])}
                    res = run_python(str(a.get("code") or ""), ins)
                    evidence.append(dict(ref=ref, tool="run_python", result=res.get("result"), code=a.get("code"),
                                         inputs=list(ins)))
                    steps.append(dict(tool="run_python", ref=ref, ms=res["ms"], exit_code=res["exit_code"],
                                      sandbox_id=res.get("sandbox_id")))
                    payload = {k: res[k] for k in ("result", "stdout", "stderr", "exit_code")}
                else:
                    payload = {"error": f"unknown tool {c['name']}"}
                text = json.dumps({"ref": ref, **(payload if isinstance(payload, dict) else {"result": payload})},
                                  default=str, separators=(",", ":"))
                messages.append({"role": "tool", "name": c["name"], "content": text[:7000], "tool_call_id": c["id"]})
            if done:
                break
        ok = bool(result and result["ok"])
        if ok:
            answer, say, draw = result["answer"], result["say"], result["draw"]
            ev = {e["ref"]: e for e in evidence}
            numbers = []
            for n in result["numbers"]:
                e = ev[n["ref"]]
                if e["tool"] == "query_clickhouse":
                    sql = e["sql"]
                elif e["tool"] == "player_monitor":
                    sql = _monitor_sql(n["path"], e["pid"], e["t"])
                else:
                    srcs = [ev[r]["sql"] for r in e.get("inputs", []) if ev.get(r, {}).get("sql")]
                    sql = "-- Python in a Modal Sandbox over " + ", ".join(e.get("inputs", [])) + "\n" + \
                          (e.get("code") or "") + ("\n-- inputs from:\n" + "\n".join(srcs) if srcs else "")
                numbers.append(dict(label=n["label"], value=n["value"], shown=n["shown"], sql=sql, source=e["tool"]))
        else:
            answer, say, draw, numbers = NO_ANSWER, NO_ANSWER, [], []
        with _shared_ch:
            script = verifier.log_draws({"t": t, "beats": [{"beat": 1, "say": say, "draw": [
                dict(d, _check=dict(claim=f"{d['kind']} on {', '.join(d['refs'])}: {say}", verified=True,
                                    sql=numbers[0]["sql"] if numbers else "", engine="clickhouse")) for d in draw]}]},
                f"m_ask_{pid.strip('#')}_{int(t * 10)}", MODEL, tr.trace_id, tr.url, score=False)
        draw = script["beats"][0]["draw"]
        tracing.score("verified", 1 if ok else 0, trace_id=tr.trace_id, comment=f"ask {pid}: {question[:80]}")
        out = dict(id=pid, name=name, question=question, t=round(t, 1), answer=answer, say=say, draw=draw,
                   numbers=numbers, follow_ups=(result or {}).get("follow_ups", []) if ok else [],
                   verified=ok, model=MODEL, steps=steps, attempts=attempts,
                   verifier_errors=(result or {}).get("errors", [])[:5] if not ok else [],
                   ms=round((time.perf_counter() - started) * 1000), trace_url=tr.url)
        tr.update(output={"answer": answer, "verified": ok, "numbers": len(numbers), "marks": len(draw),
                          "tools": [s["tool"] for s in steps]})
    tracing.flush()
    return out
