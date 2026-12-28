"""Client for the `moment-models` Modal app (pitch control, what-if, live pundit). Mock fallback until it exists."""
import json
import logging
import os
import re
import time

import httpx

import config
import data
from agent import tracing

log = logging.getLogger("models")
_url = {"v": None, "checked": 0.0}


DEFAULT_URL = "https://ibad-10--moment-models-api.us-east.modal.run"


def base_url():
    """MODELS_URL env wins; else the newest moment-models web URL in ../models/PROGRESS.md."""
    if os.getenv("MODELS_URL"):
        return os.getenv("MODELS_URL").rstrip("/")
    if time.time() - _url["checked"] < 30:
        return _url["v"]
    _url["checked"] = time.time()
    f = config.ROOT / "models" / "PROGRESS.md"
    if f.exists():
        hosts = re.findall(r"https://[\w-]*moment-models[\w-]*\.[\w.-]*modal\.run", f.read_text(encoding="utf-8"))
        if hosts:
            _url["v"] = hosts[-1]
    _url["v"] = _url["v"] or DEFAULT_URL
    return _url["v"]


def _auth():
    """Modal proxy token headers. Without a token the deployed app answers 401 and callers use their fallbacks."""
    key, secret = config.env("MODAL_PROXY_TOKEN_ID"), config.env("MODAL_PROXY_TOKEN_SECRET")
    return {"Modal-Key": key, "Modal-Secret": secret} if key and secret else {}


def _post(path, payload, timeout=30.0):
    u = base_url()
    if not u:
        return None
    r = httpx.post(f"{u}{path}", json=payload, headers=_auth(), timeout=timeout)
    r.raise_for_status()
    return r.json()


def _moment_frame(moment_id):
    import moments

    st = data.store()
    m = moments.get(moment_id) if moment_id else None
    t = m["t"] if m else st.t0
    return st.frame(t), m


def attacking_side(m):
    if not m:
        return None
    f = m.get("facts", {})
    defending = f.get("defending") or f.get("losing") or f.get("pressing")
    return None if not defending else ("away" if defending == "home" else "home")


def warm(containers: int = 8):
    """Spin up the GPU containers in the background so the first what-if is warm."""
    import threading

    def run():
        with tracing.trace("models.warm", tags=["warm"]) as tr:
            with tracing.span("model.warm", as_type="tool", input={"containers": containers}) as sp:
                try:
                    out = _post("/warm", {"containers": containers, "pundit": False, "hold_s": 5}, timeout=150)
                except Exception as e:  # noqa: BLE001
                    out = {"error": str(e)[:200]}
                sp.update(output=out, metadata={"containers": (out or {}).get("gpu_containers"), "ms": (out or {}).get("ms")})
        log.info("models warm: %s", out)
        tracing.flush()

    threading.Thread(target=run, daemon=True, name="models-warm").start()


def whatif(body: dict) -> dict:
    frame, m = _moment_frame(body.get("moment_id"))
    if body.get("frame"):
        frame = body["frame"]
    moves = body.get("moves", [])
    st = data.store()
    payload = dict(frame=frame, moves=moves, n=int(body.get("n", 10000)), prev_frame=st.frame(frame["t"] - 0.5))
    if attacking_side(m):
        payload["attacking"] = attacking_side(m)
    with tracing.trace("whatif", tags=[data.store().match_id, "whatif"], input={"moment_id": body.get("moment_id"),
                                                                                  "moves": moves}) as tr:
        with tracing.span("model.whatif", as_type="tool", input={"moves": moves, "n": payload["n"], "url": base_url()}) as sp:
            out = None
            try:
                out = _post("/whatif", payload, timeout=40)
            except Exception as e:  # noqa: BLE001
                log.warning("whatif call failed: %s", e)
            if out is None:
                out = json.loads((config.MOCK / "whatif.json").read_text())
                out["_synthetic"] = True
            meta = {k: out.get(k) for k in ("n_rollouts", "containers", "gpu", "ms")}
            sp.update(output=meta | {"before": out.get("before", {}).get("p_concede"),
                                     "after": out.get("after", {}).get("p_concede"),
                                     "synthetic": bool(out.get("_synthetic"))}, metadata=meta)
        if "say" not in out and not out.get("_synthetic"):
            b, a = out.get("before", {}).get("p_concede"), out.get("after", {}).get("p_concede")
            if b is not None and a is not None:
                out["say"] = (f"Chance of conceding in the next 10 seconds goes from {b * 100:.0f}% to {a * 100:.0f}% "
                              f"across {out.get('n_rollouts', 0):,} simulated futures.")
        out["trace_url"] = tr.url
    tracing.flush()
    return out


def pitch_control(frame: dict):
    with tracing.span("model.pitch_control", as_type="tool", input={"t": frame.get("t")}) as sp:
        try:
            st = data.store()
            out = _post("/pitch_control", dict(frame=frame, prev_frame=st.frame(frame["t"] - 0.5)), timeout=20)
        except Exception as e:  # noqa: BLE001
            log.debug("pitch control failed: %s", e)
            out = None
        sp.update(output=None if out is None else {k: v for k, v in out.items() if k != "cells"})
        return out


_last_pundit = {"t": -1e9}


def pundit_insight(t: float):
    """Live line from the vLLM pundit on Modal, if deployed. Returns None otherwise."""
    if not base_url():
        return None
    from agent.analyst import scene_lite

    st = data.store()
    fr = st.frame(t)
    sc, ids = scene_lite(fr, st)
    try:
        out = _post("/pundit", dict(scene=sc, wait_s=4), timeout=6)
    except Exception as e:  # noqa: BLE001
        log.debug("pundit failed: %s", e)
        return None
    if not out or not out.get("text"):
        return None
    refs = [r for r in out.get("refs", []) if r in ids]
    return dict(t=fr["t"], text=out["text"], refs=refs, source="vllm")
