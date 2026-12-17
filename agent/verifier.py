"""Verifier: every ref must exist in the scene, every claim is recomputed from ClickHouse (pandas when degraded),
numbers in the spoken line must be backed by a checked claim, and "injury" wording becomes "load".
Each drawing is written to draw_log so GET /api/why/{id} can serve it without Langfuse lag.
"""
import hashlib
import json
import logging
import re
import threading
import time

import numpy as np
import pandas as pd

import ch
import config
import data
import moments
from agent import tracing

log = logging.getLogger("verifier")

TOL = {"distance": 0.3, "speed": 0.3, "time": 0.2, "count": 0.0, "x": 0.3, "y": 0.3}
UNIT = {"distance": "m", "speed": "m/s", "time": "s", "count": "", "x": "m", "y": "m"}
DRAW_TYPES = ["ring", "spotlight", "link", "run_arrow", "pass_arrow", "ghost_run", "zone", "line", "countdown",
              "badge", "what_if"]

_WHY: dict = {}
_lock = threading.Lock()
_WHY_FILE = config.CACHE / "draw_log.jsonl"


# ---- wording -------------------------------------------------------------------------------
def rewrite_wording(text: str) -> str:
    if not text:
        return text
    rules = [(r"\binjury risk\b", "load"), (r"\binjuries\b", "load spikes"), (r"\binjury\b", "load"),
             (r"\binjured\b", "under heavy load"), (r"\binjure\b", "overload")]
    for pat, rep in rules:
        text = re.sub(pat, lambda m, r=rep: r[0].upper() + r[1:] if m.group(0)[0].isupper() else r, text,
                      flags=re.IGNORECASE)
    return text


# ---- recompute -----------------------------------------------------------------------------
def _frame_rows(st, t):
    r = st.rows_at(t)
    b = st.ball_at(t)
    if b:
        r = pd.concat([r, pd.DataFrame([dict(id="#B", team="ball", x=b["x"], y=b["y"], speed=0.0, visible=True,
                                             t=r["t"].iloc[0] if len(r) else t)])], ignore_index=True)
    return r


def recompute(kind: str, refs: list, t: float, st=None, extra: dict = None):
    """Return (value, sql, engine). Value is None if it cannot be computed."""
    st = st or data.store()
    tt = round(st.ticks[st.tick_index(t)] / 10, 1)
    p = dict(m=st.match_id, t=tt)
    extra = extra or {}
    if kind in ("distance",) and len(refs) >= 2:
        p.update(a=refs[0], b=refs[1])
        sql = ("SELECT round(sqrt(pow(anyIf(x, id = {a:String}) - anyIf(x, id = {b:String}), 2) +\n"
               "                  pow(anyIf(y, id = {a:String}) - anyIf(y, id = {b:String}), 2)), 2) AS value,\n"
               "       countIf(id IN ({a:String}, {b:String})) AS found\n"
               "FROM frames WHERE match_id = {m:String} AND t = {t:Float64}")

        def fb():
            r = _frame_rows(st, tt).set_index("id")
            if refs[0] not in r.index or refs[1] not in r.index:
                return pd.DataFrame(dict(value=[None], found=[0]))
            a, b = r.loc[refs[0]], r.loc[refs[1]]
            return pd.DataFrame(dict(value=[round(float(np.hypot(a.x - b.x, a.y - b.y)), 2)], found=[2]))
    elif kind in ("speed", "x", "y") and refs:
        p.update(a=refs[0])
        col = {"speed": "speed", "x": "x", "y": "y"}[kind]
        sql = f"SELECT round(any({col}), 2) AS value, count() AS found FROM frames\nWHERE match_id = {{m:String}} AND t = {{t:Float64}} AND id = {{a:String}}"

        def fb():
            r = _frame_rows(st, tt)
            r = r[r["id"] == refs[0]]
            return pd.DataFrame(dict(value=[round(float(r[col].iloc[0]), 2) if len(r) else None], found=[len(r)]))
    elif kind == "count":
        what = extra.get("what", "behind_ball")
        team = extra.get("team", "home")
        gk = moments.goalkeepers(st)
        p.update(team=team, gk=gk.get(team, ""), ids=list(refs))
        cmp = "<" if team == "home" else ">"
        if what == "attackers_ahead":
            p["opp"] = moments.other(team)
            p["ogk"] = gk.get(p["opp"], "")
            sql = ("WITH (SELECT any(x) FROM frames WHERE match_id = {m:String} AND t = {t:Float64} AND id = '#B') AS bx\n"
                   f"SELECT countIf(team = {{opp:String}} AND id != {{ogk:String}} AND x {cmp} bx AND x {cmp} 52.5) AS value, count() AS found\n"
                   "FROM frames WHERE match_id = {m:String} AND t = {t:Float64}")
        elif what == "pressers":
            p.update(carrier=extra.get("carrier", ""), t1=round(tt + extra.get("window_s", 5.0), 1))
            sql = ("SELECT max(n) AS value, count() AS found FROM (\n"
                   "  SELECT p.t, countIf(sqrt(pow(p.x - c.x, 2) + pow(p.y - c.y, 2)) <= 5) AS n\n"
                   "  FROM frames AS p INNER JOIN frames AS c ON p.match_id = c.match_id AND p.t = c.t\n"
                   "  WHERE p.match_id = {m:String} AND c.id = {carrier:String} AND p.team = {team:String}\n"
                   "    AND p.t BETWEEN {t:Float64} AND {t1:Float64} GROUP BY p.t)")
        else:
            sql = ("WITH (SELECT any(x) FROM frames WHERE match_id = {m:String} AND t = {t:Float64} AND id = '#B') AS bx\n"
                   f"SELECT countIf(team = {{team:String}} AND id != {{gk:String}} AND x {cmp} bx) AS value, count() AS found\n"
                   "FROM frames WHERE match_id = {m:String} AND t = {t:Float64}")

        def fb():
            r = _frame_rows(st, tt)
            ball = st.ball_at(tt)
            if what == "pressers":
                best = 0
                i0 = st.tick_index(tt)
                for k in range(i0, min(i0 + int(extra.get("window_s", 5.0) * 10) + 1, len(st.ticks))):
                    best = max(best, len(moments.pressers(st.rows_at(st.ticks[k] / 10), extra.get("carrier", ""), team)))
                return pd.DataFrame(dict(value=[best], found=[1]))
            rd = moments.rest_defence(r[r["id"] != "#B"], ball, team, gk)
            return pd.DataFrame(dict(value=[rd["attackers"] if what == "attackers_ahead" else rd["behind"]], found=[1]))
    elif kind == "time":
        p.update(carrier=extra.get("carrier", ""), team=extra.get("team", "home"),
                 t1=round(tt + extra.get("window_s", 5.0), 1))
        sql = ("SELECT round(min(p.t) - {t:Float64}, 1) AS value, count() AS found\n"
               "FROM frames AS p INNER JOIN frames AS c ON p.match_id = c.match_id AND p.t = c.t\n"
               "WHERE p.match_id = {m:String} AND c.id = {carrier:String} AND p.team = {team:String}\n"
               "  AND p.t BETWEEN {t:Float64} AND {t1:Float64}\n"
               "  AND sqrt(pow(p.x - c.x, 2) + pow(p.y - c.y, 2)) <= 5")

        def fb():
            i0 = st.tick_index(tt)
            for k in range(i0, min(i0 + int(extra.get("window_s", 5.0) * 10) + 1, len(st.ticks))):
                if moments.pressers(st.rows_at(st.ticks[k] / 10), extra.get("carrier", ""), p["team"]):
                    return pd.DataFrame(dict(value=[round((st.ticks[k] - st.ticks[i0]) / 10, 1)], found=[1]))
            return pd.DataFrame(dict(value=[None], found=[0]))
    else:
        return None, "", "none"
    df = ch.q(sql, p, fallback=fb, tag=f"verify.{kind}")
    engine = ch.QUERY_LOG[-1]["engine"] if ch.QUERY_LOG else "pandas"
    v = df["value"].iloc[0] if len(df) else None
    v = None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)
    return v, ch._render(sql, p), engine


# ---- checks --------------------------------------------------------------------------------
_NUM = re.compile(r"(?<![#\w])(\d+(?:\.\d+)?)")


def _numbers(text: str):
    text = re.sub(r"\bnumber \d+\b", "", text or "", flags=re.IGNORECASE)
    return [float(n) for n in _NUM.findall(text)]


def _name(st, pid):
    if pid == "#B":
        return "ball"
    try:
        from agent.analyst import spoken

        return spoken(st, pid)
    except Exception:  # noqa: BLE001
        return pid


def fmt(kind, v):
    if v is None:
        return "n/a"
    if kind == "count":
        return str(int(round(v)))
    return f"{v:.1f} {UNIT.get(kind, '')}".strip()


def verify(script: dict, scene_ids: set, t: float, st=None, correct: bool = True) -> dict:
    """Check a draw-script. Returns {ok, errors, script (corrected), checks:[...]}."""
    st = st or data.store()
    errors, checks = [], []
    out = json.loads(json.dumps(script))
    for b in out.get("beats", []):
        b["say"] = rewrite_wording(b.get("say", ""))
        backed = set()
        for d in b.get("draw", []):
            d["label"] = rewrite_wording(d.get("label") or "") or None
            bad = [r for r in d.get("refs", []) if r not in scene_ids]
            if bad:
                errors.append(f"beat {b.get('beat')}: unknown id(s) {bad} in {d.get('type')}")
            if d.get("type") not in DRAW_TYPES:
                errors.append(f"beat {b.get('beat')}: unknown draw type {d.get('type')}")
            c = d.get("claim")
            chk = dict(claim=None, computed=None, claimed=None, tolerance=None, verified=not bad, corrected=False,
                       sql="", engine="none")
            if c and c.get("kind") in TOL:
                crefs = c.get("refs") or d.get("refs", [])
                badc = [r for r in crefs if r not in scene_ids and r != "#B"]
                if c["kind"] == "distance" and len(crefs) != 2:
                    errors.append(f"beat {b.get('beat')}: a distance claim needs exactly 2 refs, got {crefs}")
                    chk["verified"] = False
                elif badc:
                    errors.append(f"beat {b.get('beat')}: claim refers to unknown id(s) {badc}")
                    chk["verified"] = False
                else:
                    val, sql, engine = recompute(c["kind"], crefs, t, st, extra=c.get("extra"))
                    claimed = c.get("value")
                    tol = TOL[c["kind"]]
                    ok = val is not None and claimed is not None and abs(float(claimed) - val) <= tol + 1e-9
                    chk.update(claim=f"{c['kind'].replace('_', ' ')} {' - '.join(_name(st, r) for r in crefs)} = {fmt(c['kind'], claimed)}", computed=val,
                               claimed=claimed, tolerance=tol, verified=ok and not bad, sql=sql, engine=engine)
                    if val is not None:
                        backed.add(round(val, 1))
                        backed.add(float(round(val)))
                    if not ok:
                        errors.append(f"beat {b.get('beat')}: claim {c['kind']} {crefs} = {claimed} but computed {val}")
                        if correct and val is not None:
                            if claimed is not None:
                                b["say"] = _swap_number(b["say"], claimed, val, c["kind"])
                                if d.get("label"):
                                    d["label"] = _swap_number(d["label"], claimed, val, c["kind"])
                            else:
                                d["label"] = fmt(c["kind"], val)
                            c["value"] = val
                            chk["corrected"] = True
            d["_check"] = chk
            checks.append(chk)
        for n in _numbers(b["say"]):
            if n in (1.0, 2.0) or any(abs(n - v) <= 0.31 for v in backed):
                continue
            errors.append(f"beat {b.get('beat')}: number {n:g} in the spoken line is not backed by a checked claim")
    return dict(ok=not errors, errors=errors, script=out, checks=checks)


def _swap_number(text: str, old, new, kind) -> str:
    if text is None:
        return text
    new_s = str(int(round(new))) if kind == "count" else f"{new:.1f}"
    for cand in {f"{float(old):.1f}", f"{float(old):g}", str(old)}:
        if re.search(rf"(?<![#\w.]){re.escape(cand)}(?![\d])", text):
            return re.sub(rf"(?<![#\w.]){re.escape(cand)}(?![\d])", new_s, text, count=1)
    return text


# ---- draw_log -------------------------------------------------------------------------------
def _why_id(moment_id, beat, k, salt):
    h = hashlib.sha1(f"{moment_id}|{beat}|{k}|{salt}".encode()).hexdigest()[:6]
    return f"w_{moment_id.replace('m_', '')}_{beat}{chr(97 + k)}_{h}"


def log_draws(script: dict, moment_id: str, model: str, trace_id: str = None, trace_url: str = None,
              score: bool = True) -> dict:
    """Assign why_ids, write each drawing to draw_log (ClickHouse + local copy), strip internals."""
    st = data.store()
    salt = str(time.time())
    rows = []
    for b in script.get("beats", []):
        beat_ok = True
        for k, d in enumerate(b.get("draw", [])):
            chk = d.pop("_check", None) or {}
            claim = d.pop("claim", None)
            wid = _why_id(moment_id, b.get("beat", 0), k, salt)
            d["why_id"] = wid
            for key in [k2 for k2, v in list(d.items()) if v is None]:
                d.pop(key)
            verified = bool(chk.get("verified", True))
            beat_ok &= verified
            rec = dict(why_id=wid, id=wid, t=float(script.get("t") or 0.0), moment_id=moment_id, match_id=st.match_id, beat=int(b.get("beat", 0)),
                       draw_type=d.get("type", ""),
                       claim=chk.get("claim") or (claim or {}).get("text") or f"{d.get('type')} on {', '.join(d.get('refs', []))}: {b.get('say', '')}",
                       refs=list(d.get("refs", [])), sql=chk.get("sql") or "", computed=chk.get("computed"),
                       claimed=chk.get("claimed"), tolerance=chk.get("tolerance"), verified=int(verified),
                       corrected=int(bool(chk.get("corrected"))), model=model, trace_id=trace_id or "",
                       langfuse_url=trace_url or "", engine=chk.get("engine") or "none")
            rows.append(rec)
        b["verified"] = beat_ok
        if score:
            tracing.score("verified", 1 if beat_ok else 0, trace_id=trace_id, comment=f"{moment_id} beat {b.get('beat')}")
    with _lock:
        for r in rows:
            _WHY[r["why_id"]] = r
        with _WHY_FILE.open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, default=str) + "\n")
    if ch.enabled() and rows:
        ch.insert_df("draw_log", pd.DataFrame(rows))
    return script


def _load_file():
    if _WHY or not _WHY_FILE.exists():
        return
    with _lock:
        for line in _WHY_FILE.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                _WHY[r["why_id"]] = r
            except Exception:  # noqa: BLE001
                pass


def why(why_id: str):
    rec = None
    if ch.enabled():
        try:
            df = ch.q("SELECT * FROM draw_log WHERE why_id = {w:String} ORDER BY ts DESC LIMIT 1", {"w": why_id}, tag="why")
            if len(df):
                rec = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in df.iloc[0].to_dict().items()}
                rec["refs"] = list(rec.get("refs") or [])
        except Exception as e:  # noqa: BLE001
            log.warning("draw_log read failed: %s", e)
    if rec is None:
        _load_file()
        rec = _WHY.get(why_id)
    if rec is None:
        return None
    return dict(why_id=why_id, claim=rec["claim"], refs=rec["refs"], sql=rec["sql"], computed=rec["computed"],
                claimed=rec["claimed"], tolerance=rec["tolerance"], verified=bool(rec["verified"]), model=rec["model"],
                langfuse_url=rec.get("langfuse_url") or None, corrected=bool(rec.get("corrected")),
                engine=rec.get("engine"), trace_id=rec.get("trace_id") or None)
