"""ClickHouse layer. Every query is logged (SQL, rows, ms) so the Why? drawer and Langfuse can show it.

Degraded mode: when the CLICKHOUSE_* values are blank or the server is unreachable, `q()` runs the
pandas fallback the caller passes in and logs the same SQL text with engine="pandas".
"""
import collections
import itertools
import logging
import re
import threading
import time
from typing import Callable, Optional

import numpy as np
import pandas as pd

import config

log = logging.getLogger("ch")

QUERY_LOG: collections.deque = collections.deque(maxlen=500)
_ids = itertools.count(1)
_client = None
_ro_client = None
_lock = threading.Lock()
_state = {"mode": None, "error": None}


def _connect(user_var="CLICKHOUSE_USER", pw_var="CLICKHOUSE_PASSWORD"):
    import clickhouse_connect

    return clickhouse_connect.get_client(
        host=config.env("CLICKHOUSE_HOST"),
        port=int(config.env("CLICKHOUSE_PORT") or 8443),
        username=config.env(user_var) or "default",
        password=config.env(pw_var),
        database=config.env("CLICKHOUSE_DATABASE") or "default",
        secure=True,
        connect_timeout=10,
        send_receive_timeout=60,
        autogenerate_session_id=False,  # one client serves every request thread; a shared session allows one query at a time
    )


def client():
    global _client
    if _client is not None:
        return _client
    with _lock:
        if _client is None and config.ch_configured() and _state["mode"] != "degraded-error":
            try:
                _client = _connect()
                _client.command("SELECT 1")
                _state["mode"] = "clickhouse"
            except Exception as e:  # noqa: BLE001
                _state.update(mode="degraded-error", error=str(e)[:200])
                log.warning("ClickHouse unreachable, degraded mode: %s", str(e)[:200])
                _client = None
    return _client


def mode() -> str:
    if _state["mode"] is None:
        client()
    if _state["mode"] is None:
        _state["mode"] = "degraded"
    return "clickhouse" if _state["mode"] == "clickhouse" else "degraded"


def enabled() -> bool:
    return mode() == "clickhouse"


def _render(sql: str, params: Optional[dict]) -> str:
    """Readable SQL for logs/drawer: substitute {name:Type} placeholders with literal values."""
    if not params:
        return sql

    def sub(m):
        v = params.get(m.group(1))
        if isinstance(v, str):
            return "'" + v.replace("'", "\\'") + "'"
        if isinstance(v, (list, tuple)):
            return "[" + ", ".join(repr(x) for x in v) + "]"
        return str(v)

    return re.sub(r"\{(\w+):[^}]+\}", sub, sql)


def q(sql: str, params: Optional[dict] = None, fallback: Optional[Callable[[], pd.DataFrame]] = None,
      tag: str = "") -> pd.DataFrame:
    """Run SQL on ClickHouse (or the pandas fallback) and log it. Returns a DataFrame."""
    from agent import tracing

    shown = _render(sql, params)
    t0 = time.perf_counter()
    engine = "clickhouse"
    err = None
    df = None
    c = client()
    with tracing.span("ch.query", as_type="retriever", input={"sql": shown, "tag": tag}) as sp:
        if c is not None:
            try:
                df = c.query_df(sql, parameters=params or {})
            except Exception as e:  # noqa: BLE001
                err = str(e)[:300]
                log.warning("query failed (%s): %s", tag, err)
        if df is None:
            if fallback is None:
                if err:
                    raise RuntimeError(err)
                raise RuntimeError("ClickHouse not configured and no pandas fallback for this query")
            engine = "pandas"
            df = fallback()
        ms = round((time.perf_counter() - t0) * 1000, 1)
        entry = {"qid": f"q{next(_ids)}", "sql": shown, "rows": int(len(df)), "ms": ms, "engine": engine,
                 "tag": tag, "error": err, "ts": time.time()}
        QUERY_LOG.append(entry)
        sp.update(output={"rows": entry["rows"], "ms": ms, "engine": engine,
                          "preview": df.head(5).to_dict(orient="records")})
    log.info("[%s] %s rows=%d %.1fms %s", engine, tag or "q", entry["rows"], ms, shown.replace("\n", " ")[:160])
    return df


def command(sql: str, tag: str = ""):
    c = client()
    if c is None:
        return None
    t0 = time.perf_counter()
    r = c.command(sql)
    QUERY_LOG.append({"qid": f"q{next(_ids)}", "sql": sql, "rows": 0, "ms": round((time.perf_counter() - t0) * 1000, 1),
                      "engine": "clickhouse", "tag": tag, "error": None, "ts": time.time()})
    return r


def insert_df(table: str, df: pd.DataFrame) -> bool:
    c = client()
    if c is None or df is None or df.empty:
        return False
    try:
        cols = c.query_df(f"SELECT name, type FROM system.columns WHERE database = currentDatabase() AND table = '{table}'")
        if cols.empty:
            return False
        keep = [n for n in cols["name"] if n in df.columns]
        sub = df[keep].copy()
        for n, t in zip(cols["name"], cols["type"]):
            if n in sub.columns and "String" in t and "Array" not in t:
                s = sub[n].astype(object)
                sub[n] = s.where(s.isna(), s.astype(str)) if "Nullable" in t else s.fillna("").astype(str)
            elif n in sub.columns and t == "Bool":
                sub[n] = sub[n].fillna(False).astype(bool)
            elif n in sub.columns and ("Int" in t or "Float" in t) and "Nullable" in t:
                sub[n] = sub[n].astype(object).where(sub[n].notna(), None)
        t0 = time.perf_counter()
        c.insert_df(table, sub)
        QUERY_LOG.append({"qid": f"q{next(_ids)}", "sql": f"INSERT INTO {table} ({', '.join(keep)}) -- {len(sub)} rows",
                          "rows": len(sub), "ms": round((time.perf_counter() - t0) * 1000, 1), "engine": "clickhouse",
                          "tag": "insert", "error": None, "ts": time.time()})
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("insert into %s failed: %s", table, str(e)[:300])
        return False


def ro_credentials() -> dict:
    return {"CLICKHOUSE_HOST": config.env("CLICKHOUSE_HOST"), "CLICKHOUSE_PORT": config.env("CLICKHOUSE_PORT") or "8443",
            "CLICKHOUSE_USER": config.env("CLICKHOUSE_READONLY_USER"),
            "CLICKHOUSE_PASSWORD": config.env("CLICKHOUSE_READONLY_PASSWORD"),
            "CLICKHOUSE_DATABASE": config.env("CLICKHOUSE_DATABASE") or "default"}


def _split_sql(text: str):
    text = re.sub(r"--[^\n]*", "", text)
    return [s.strip() for s in text.split(";") if s.strip()]


def frames_df(st) -> pd.DataFrame:
    """The store's normalised rows (same ids the API serves) plus ball rows as id '#B'."""
    p = st.df[["tick", "id", "name", "num", "team", "x", "y", "speed", "visible"]].copy()
    b = st.ball.assign(id="#B", name="ball", num=0, team="ball", speed=0.0, visible=True)[list(p.columns)]
    df = pd.concat([p, b], ignore_index=True)
    df["t"] = df["tick"] / 10.0
    df["match_id"], df["source"] = st.match_id, st.source
    df["num"] = pd.to_numeric(df["num"], errors="coerce").fillna(0).astype(int)
    df["name"] = df["name"].fillna("").astype(str)
    df["visible"] = df["visible"].astype(bool)
    df["period"] = np.where(df["t"] < st.meta.get("half2_t", 1e9), 1, 2).astype("uint8")
    return df.drop(columns=["tick"])


def load_store_frames(st):
    df = frames_df(st)
    try:
        n = int(client().command(f"SELECT count() FROM frames WHERE match_id = '{st.match_id}'") or 0)
    except Exception:  # noqa: BLE001
        n = 0
    if n == len(df):
        return f"present ({n})"
    if n:
        command(f"ALTER TABLE frames DELETE WHERE match_id = '{st.match_id}' SETTINGS mutations_sync = 1", tag="reload")
    return len(df) if insert_df("frames", df) else "failed"


TABLE_FOR = {"sb_frames": "frames", "metrica_frames": "frames", "sb_events": "events", "sb_360": "freeze",
             "metrica_load": "load_5min", "sb_load": "load_5min"}


def init(load: bool = True) -> dict:
    """Run ../data/ddl.sql, load ../data/out/*.parquet (+ video rows), then the url() web load."""
    out = {"mode": mode(), "ddl": 0, "loaded": {}, "url_load": None}
    if not enabled():
        return out
    ddl = config.ROOT / "data" / "ddl.sql"
    if ddl.exists():
        for stmt in _split_sql(ddl.read_text(encoding="utf-8")):
            try:
                command(stmt, tag="ddl")
                out["ddl"] += 1
            except Exception as e:  # noqa: BLE001
                log.warning("ddl stmt failed: %s", str(e)[:200])
    import ddl_extra

    for stmt in ddl_extra.STATEMENTS:
        try:
            command(stmt, tag="ddl")
        except Exception as e:  # noqa: BLE001
            log.warning("extra ddl failed: %s", str(e)[:200])
    if not load:
        return out
    import data

    for src, loader in data.LOADERS.items():
        try:
            st = loader()
        except Exception as e:  # noqa: BLE001
            log.warning("source %s not loadable: %s", src, e)
            st = None
        if st is not None:
            out["loaded"][f"frames:{src}"] = load_store_frames(st)
    for f in config.DATA_OUT.glob("*.parquet"):
        table = TABLE_FOR.get(f.stem)
        if not table or table == "frames":
            continue
        df = pd.read_parquet(f)
        if "pid" in df.columns and "id" not in df.columns:
            df["id"] = df["pid"].fillna("")
        if "t_start" in df.columns and "t" not in df.columns:
            df["t"] = df["t_start"].astype(float)
        if "side" in df.columns and "team_side" not in df.columns:
            df["team_side"] = df["side"]
        if "match_id" not in df.columns:
            df["match_id"] = f.stem.replace("_frames", "").replace("_rows", "").replace("_events", "")
        if "source" not in df.columns:
            df["source"] = f.stem
        try:
            n = int(client().command(f"SELECT count() FROM {table} WHERE match_id = '{df['match_id'].iloc[0]}'") or 0)
        except Exception:  # noqa: BLE001
            n = 0
        if n >= len(df):
            out["loaded"][f.stem] = f"present ({n})"
            continue
        if n:
            command(f"DELETE FROM {table} WHERE match_id = '{df['match_id'].iloc[0]}'", tag="reload")
        out["loaded"][f.stem] = len(df) if insert_df(table, df) else "failed"
    url_sql = config.ROOT / "data" / "load_from_url.sql"
    if url_sql.exists():
        try:
            for stmt in _split_sql(url_sql.read_text(encoding="utf-8")):
                command(stmt, tag="url_load")
            out["url_load"] = "ok"
        except Exception as e:  # noqa: BLE001
            out["url_load"] = str(e)[:200]
    return out
