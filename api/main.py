"""Moment Machine API (FastAPI). Serves contracts/CONTRACT.md on port 8000.

Run: ../.venv/Scripts/python -m uvicorn main:app --port 8000   (from api/)
"""
import json
import logging
import math
import os

import config  # noqa: F401  (loads .env, sets sys.path)

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sse_starlette.sse import EventSourceResponse

import ch
import data
import moments
import replay
import service
from agent import tracing

log = logging.getLogger("api")


def _finite(o):
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):
        try:
            return _finite(o.item())
        except Exception:  # noqa: BLE001
            return str(o)
    return o


class SafeJSONResponse(JSONResponse):
    """NaN/inf become null, numpy scalars become Python numbers."""

    def render(self, content) -> bytes:
        return json.dumps(_finite(content), ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")


app = FastAPI(title="Moment Machine API", version="1", default_response_class=SafeJSONResponse)
import ask_player  # noqa: E402

app.include_router(ask_player.router)
import commentary  # noqa: E402

app.include_router(commentary.router)
commentary.prewarm("3943043", (0.0, 834.0, 1014.0, 1350.0, 1458.0, 1710.0))
commentary.prewarm("2e57b9_0", (0.0,))
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def startup():
    st = data.store()
    moments.compute(st)
    log.info("MODE: data=%s, feed=%s (%s), tracing=%s, claude=%s", ch.mode(), st.source, st.match_id,
             "langfuse" if tracing.enabled() else "no-op", "on" if config.anthropic_configured() else "template-only")
    if os.getenv("PREWARM", "1") != "0":
        service.prewarm()
        import report as rep

        rep.start_sync_loop(60)
    if os.getenv("WARM_MODELS", "1") != "0":
        import models_client

        models_client.warm()
        from agent import sandbox

        sandbox.warm()


@app.get("/api/health")
def health():
    st = data.store()
    return dict(ok=True, data_mode=ch.mode(), source=st.source, match_id=st.match_id, synthetic=st.synthetic,
                tracing=tracing.enabled(), claude=config.anthropic_configured(), t0=st.t0, t1=st.t1)


@app.get("/api/match")
def match():
    st = data.store()
    out = dict(match_id=st.match_id, title=st.meta["title"], home=st.meta["home"], away=st.meta["away"],
               source=st.source if st.source != "mock" else "statsbomb", is_replay=True,
               duration_s=round(st.t1, 1), t0=round(st.t0, 1), moments_index=moments.index(),
               roster=[dict(id=pid, name=st.names.get(pid, {}).get("short_name") or inf.get("name"),
                            full_name=st.names.get(pid, {}).get("full_name") or inf.get("name"), num=inf.get("num"),
                            team=inf.get("team"), position=st.positions.get(pid, ""),
                            country=st.names.get(pid, {}).get("country"))
                       for pid, inf in sorted(st.pinfo.items(), key=lambda kv: (kv[1]["team"], kv[1].get("num") or 0))])
    if st.synthetic:
        out["_synthetic"] = True
    return out


@app.get("/api/frame")
def frame(t: float = Query(...)):
    return data.store().frame(t)


@app.get("/api/stream")
async def stream(from_: float = Query(None, alias="from"), speed: float = 1.0, moments_on: bool = True):
    return EventSourceResponse(replay.stream(from_, speed, moments_on), ping=15)


@app.get("/api/moment/{moment_id}")
def moment(moment_id: str):
    out = service.moment_json(moment_id)
    if out is None:
        raise HTTPException(404, f"unknown moment {moment_id}")
    return out


@app.get("/api/why/{why_id}")
def why(why_id: str):
    from agent import verifier

    out = verifier.why(why_id)
    if out is None:
        raise HTTPException(404, f"unknown why_id {why_id}")
    return out


@app.get("/api/player/{pid}")
def player_monitor(pid: str, t: float = None):
    import player

    pid = pid if pid.startswith("#") else f"#{pid}"
    out = player.monitor(pid, t)
    if out is None:
        raise HTTPException(404, f"unknown player {pid}")
    return out


@app.get("/api/load")
def load():
    return service.load_card()


@app.post("/api/whatif")
def whatif(body: dict = Body(...)):
    import models_client

    return models_client.whatif(body)


@app.post("/api/ask")
def ask(body: dict = Body(...)):
    from agent import sandbox

    return sandbox.ask(body.get("question", ""), body.get("t"))


@app.get("/api/video")
def video():
    f = config.VIDEO_OUT / "video.json"
    if f.exists():
        out = json.loads(f.read_text())
        for clip in config.VIDEO_OUT.glob("*_overlay.mp4"):
            out.setdefault("overlay_url", f"/api/media/video/{clip.name}")
        return out
    out = json.loads((config.MOCK / "video.json").read_text())
    out["_synthetic"] = True
    return out


@app.get("/api/media/video/{name}")
def video_file(name: str):
    f = (config.VIDEO_OUT / name).resolve()
    if f.parent != config.VIDEO_OUT.resolve() or not f.exists():
        raise HTTPException(404)
    return FileResponse(f)


@app.get("/api/audio/{name}")
def audio(name: str):
    import tts

    f = (tts.DIR / name).resolve()
    if f.parent != tts.DIR.resolve() or not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type="audio/mpeg")


_stats_cache = {"t": 0.0, "v": None}


@app.get("/api/ch_stats")
def ch_stats():
    """Live ClickHouse throughput for the footer: rows read per second over the last minute (system.query_log)."""
    import time as _t

    if _t.time() - _stats_cache["t"] < 3 and _stats_cache["v"]:
        return _stats_cache["v"]
    recent = [q for q in ch.QUERY_LOG if q["ts"] > _t.time() - 60]
    out = dict(engine=ch.mode(), queries_last_min=len(recent), last_ms=recent[-1]["ms"] if recent else None,
               rows_per_s=round(sum(q["rows"] for q in recent) / 60, 1), source="api query log")
    c = ch.client()
    if c is not None:
        try:
            r = c.query("SELECT sum(read_rows) / 60, count(), argMax(query_duration_ms, event_time_microseconds), "
                        "(SELECT sum(rows) FROM system.parts WHERE active AND database = currentDatabase() AND table = 'frames') "
                        "FROM system.query_log WHERE event_time > now() - 60 AND type = 'QueryFinish'").result_rows[0]
            out.update(rows_per_s=round(float(r[0] or 0), 1), queries_last_min=int(r[1]), last_ms=int(r[2] or 0),
                       frames_rows=int(r[3] or 0), source="system.query_log")
        except Exception as e:  # noqa: BLE001
            out["note"] = str(e)[:120]
    _stats_cache.update(t=_t.time(), v=out)
    return out


@app.get("/api/queries")
def queries(limit: int = 50):
    return list(ch.QUERY_LOG)[-limit:][::-1]


@app.get("/api/report")
def report():
    import report as rep

    return rep.report()


@app.post("/api/admin/reload")
def admin_reload(source: str = None):
    st = data.reload(source)
    service.invalidate()
    moments.compute(st)
    return dict(source=st.source, match_id=st.match_id)


@app.exception_handler(Exception)
async def errors(_, exc: Exception):
    log.exception("unhandled: %s", exc)
    # this handler runs outside CORSMiddleware, so add the header here or browsers report a CORS error
    return JSONResponse(status_code=500, content={"error": str(exc)[:300]}, headers={"Access-Control-Allow-Origin": "*"})
