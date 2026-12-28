"""Ask about this player (router). Include with: app.include_router(ask_player.router)

POST /api/player/{id}/ask {question, t}        -> {answer, say, draw:[mark + at_word], numbers:[{label, value, sql}],
                                                    trace_url, audio_url?, words?}
GET  /api/player/{id}/ask/stream?q=&t=          -> SSE: `step` events while the agent works, then `answer`
GET  /api/player/{id}/ask/suggest?t=            -> 3 suggested questions, with `ready` when a precomputed answer exists
POST /api/ask/speak {text}                      -> {audio_url, words:[{w, start}]} (cached ElevenLabs, or 204-like null)

Precompute: the 3 suggested questions for the players around each curated moment (closest to the ball first), cached on
disk in ../ask/cache, so the demo answers instantly. Asking a suggestion at (or up to 2 minutes after) a precomputed time
reuses it; the answer never uses data after the requested t.
"""
import asyncio
import json
import logging
import os
import queue
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sse_starlette.sse import EventSourceResponse

import config
import data
import ratelimit

log = logging.getLogger("ask_player")
router = APIRouter()

SUGGESTIONS = ["Is he tired?", "Should he come off?", "Who's he marking?"]
CACHE_DIR = config.ROOT / "ask" / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_FILE = CACHE_DIR / "answers.jsonl"
REUSE_S = 120.0
_cache: dict = {}
_lock = threading.Lock()
_inflight: dict = {}
_pool = ThreadPoolExecutor(max_workers=int(os.getenv("ASK_WORKERS", "3")), thread_name_prefix="ask")


def _qkey(q: str) -> str:
    return re.sub(r"[^a-z ]", "", (q or "").lower().replace("’", "'").replace("'", "")).strip()


SUGGEST_KEYS = {_qkey(s) for s in SUGGESTIONS}


def _norm_pid(pid: str) -> str:
    return pid if pid.startswith("#") else f"#{pid}"


def _load():
    if _cache or not CACHE_FILE.exists():
        return
    for line in CACHE_FILE.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            _cache.setdefault((r["match_id"], r["id"], _qkey(r["question"])), []).append(r)
        except Exception:  # noqa: BLE001
            pass


def _store(match_id: str, out: dict):
    if not out.get("verified"):
        return
    rec = dict(out, match_id=match_id)
    with _lock:
        _cache.setdefault((match_id, out["id"], _qkey(out["question"])), []).append(rec)
        with CACHE_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")


def cached(pid: str, question: str, t: float):
    """A verified answer computed at t' with t - REUSE_S <= t' <= t (+0.5 s for clock rounding)."""
    st = data.store()
    with _lock:
        _load()
        hits = [r for r in _cache.get((st.match_id, pid, _qkey(question)), [])
                if r["t"] <= t + 0.5 and t - r["t"] <= REUSE_S]
    return max(hits, key=lambda r: r["t"]) if hits else None


def _with_voice(out: dict) -> dict:
    if out.get("audio_url") or not out.get("say"):
        return out
    try:
        import tts

        v = tts.speak(out["say"])
        if v:
            out["audio_url"] = v["audio_url"]
            out["words"] = [dict(w=w["word"], start=w["start_s"]) for w in v.get("word_times") or []]
    except Exception as e:  # noqa: BLE001
        log.debug("tts unavailable: %s", e)
    return out


def _run(pid: str, question: str, t: float, on_step=None, voice: bool = False, history=None) -> dict:
    from agent import ask_player_agent

    st = data.store()
    out = ask_player_agent.ask(pid, question, t, on_step=on_step, **({"history": history} if history else {}))
    if voice:
        _with_voice(out)
    if not history:
        _store(st.match_id, out)
    return out


def _history(raw) -> list:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    return [dict(q=str(h.get("q") or "")[:200], a=str(h.get("a") or "")[:300])
            for h in (raw or []) if isinstance(h, dict) and h.get("q")][-4:]


def answer(pid: str, question: str, t: float, on_step=None, history=None) -> dict:
    if history:
        out = _run(pid, question, t, on_step=on_step, history=history)
        if on_step:
            on_step("voice", "Recording the answer")
        return _with_voice(out)
    hit = cached(pid, question, t) if _qkey(question) in SUGGEST_KEYS else None
    if hit:
        return dict(hit, cached=True, t=round(t, 1), computed_at=hit["t"])
    key = (pid, _qkey(question), round(t, 1))
    fut = _inflight.get(key)
    if fut is not None:
        if on_step:
            on_step("think", "Already working on this one")
        return fut.result(timeout=90)
    out = _run(pid, question, t, on_step=on_step)
    if on_step:
        on_step("voice", "Recording the answer")
    return _with_voice(out)


@router.post("/api/player/{pid}/ask")
def ask(pid: str, body: dict = Body(...)):
    st = data.store()
    pid = _norm_pid(pid)
    if pid not in st.pinfo:
        raise HTTPException(404, f"unknown player {pid}")
    q = str(body.get("question") or "").strip()
    if not q:
        raise HTTPException(400, "question is required")
    t = float(body["t"]) if body.get("t") is not None else st.t1
    return answer(pid, q, t, history=_history(body.get("history")))


@router.get("/api/player/{pid}/ask/stream")
async def ask_stream(pid: str, q: str = Query(...), t: float = None, h: str = None):
    st = data.store()
    pid = _norm_pid(pid)
    if pid not in st.pinfo:
        raise HTTPException(404, f"unknown player {pid}")
    t = float(t) if t is not None else st.t1
    events: queue.Queue = queue.Queue()

    def work():
        try:
            out = answer(pid, q, t, on_step=lambda kind, text: events.put(("step", {"kind": kind, "text": text})),
                         history=_history(h))
            events.put(("answer", out))
        except Exception as e:  # noqa: BLE001
            log.exception("ask stream failed")
            events.put(("error", {"error": str(e)[:200]}))

    threading.Thread(target=work, daemon=True).start()

    async def gen():
        while True:
            try:
                kind, payload = events.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.1)
                continue
            yield {"event": kind, "data": json.dumps(payload, default=str)}
            if kind in ("answer", "error"):
                return

    return EventSourceResponse(gen(), ping=10)


@router.get("/api/player/{pid}/ask/suggest")
def suggest(pid: str, t: float = None):
    st = data.store()
    pid = _norm_pid(pid)
    if pid not in st.pinfo:
        raise HTTPException(404, f"unknown player {pid}")
    t = float(t) if t is not None else st.t1
    out = []
    for q in SUGGESTIONS:
        hit = cached(pid, q, t)
        out.append(dict(question=q, ready=bool(hit)))
        if not hit:
            _submit(pid, q, t)
    return dict(id=pid, t=round(t, 1), suggestions=out)


@router.post("/api/ask/speak", dependencies=[Depends(ratelimit.per_client(30, 3600))])
def speak(body: dict = Body(...)):
    out = _with_voice({"say": str(body.get("text") or "")[:400]})
    return dict(audio_url=out.get("audio_url"), words=out.get("words") or [])


@router.get("/api/ask/precompute")
def precompute_status():
    with _lock:
        _load()
        n = sum(len(v) for v in _cache.values())
    return dict(cached_answers=n, inflight=sum(1 for f in _inflight.values() if not f.done()),
                state=_state)


# ---- precompute ----------------------------------------------------------------------------------
_state = {"started": False, "planned": 0, "done": 0, "failed": 0}


def _submit(pid: str, q: str, t: float, cap: bool = True):
    """Queue a precompute. With cap (the suggest path): skip if this player/question is already queued, or the
    queue holds 12+ jobs, so a monitor left open during play doesn't stack Mistral calls."""
    key = (pid, _qkey(q), round(t, 1))
    with _lock:
        if key in _inflight:
            return _inflight[key]
        if cap:
            same = next((f for k, f in _inflight.items() if k[:2] == key[:2]), None)
            if same is not None or len(_inflight) >= 12:
                return same

        def job():
            try:
                return _run(pid, q, t, voice=True)
            finally:
                _inflight.pop(key, None)

        _inflight[key] = _pool.submit(job)
        return _inflight[key]


def _players_near_ball(st, t: float, n: int) -> list:
    f = st.frame(t)
    b = f["ball"]
    ps = sorted(f["players"], key=lambda p: (p["x"] - b["x"]) ** 2 + (p["y"] - b["y"]) ** 2)
    return [p["id"] for p in ps[:n]]


def precompute(max_moments: int = None, players_per_moment: int = None):
    import moments

    from agent import ask_player_agent

    st = data.store()
    max_moments = max_moments or int(os.getenv("ASK_PRECOMPUTE_MOMENTS", "4"))
    players_per_moment = players_per_moment or int(os.getenv("ASK_PRECOMPUTE_PLAYERS", "4"))
    _state["started"] = True
    threading.Thread(target=ask_player_agent.warm_sandbox, daemon=True).start()
    futs = []
    for m in moments.index()[:max_moments]:
        for pid in _players_near_ball(st, m["t"], players_per_moment):
            for q in SUGGESTIONS:
                if cached(pid, q, m["t"]):
                    continue
                _state["planned"] += 1
                futs.append(_submit(pid, q, m["t"], cap=False))
    for f in futs:
        try:
            out = f.result(timeout=300)
            _state["done" if out.get("verified") else "failed"] += 1
        except Exception as e:  # noqa: BLE001
            _state["failed"] += 1
            log.warning("precompute failed: %s", str(e)[:200])


def _start_precompute():
    if os.getenv("ASK_PRECOMPUTE", "1") == "0" or os.getenv("PREWARM", "1") == "0":
        return
    threading.Timer(float(os.getenv("ASK_PRECOMPUTE_DELAY_S", "15")), precompute).start()


router.on_startup.append(_start_precompute)
