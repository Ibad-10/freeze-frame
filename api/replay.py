"""Live feed: a match clock stepping through the store at 1x/4x/16x, emitted as SSE at 10 Hz.

Events: `frame` (every tick), `moment` (when the clock crosses a detected moment), `insight` (short live line).
"""
import asyncio
import json
import logging
import time

import numpy as np

import data
import moments
import service

log = logging.getLogger("replay")

INSIGHT_EVERY_S = 20.0


def insight(st, t: float):
    """A short live line built only from the current frame's computed numbers."""
    r = st.rows_at(t)
    if r.empty:
        return None
    j = int(np.argmax(r["speed"].to_numpy()))
    p = r.iloc[j]
    if p["speed"] < 4.0:
        return None
    from agent.analyst import cap, spoken

    return dict(t=round(float(p["t"]), 1), text=f"{cap(spoken(st, p['id']))} is the quickest on the pitch right now, "
                                                 f"{p['speed']:.1f} m/s.", refs=[p["id"]], source="computed")


def _line(st, t: float):
    return service.live_insight(t) or insight(st, t)


async def stream(t_from: float = None, speed: float = 1.0, moments_on: bool = True):
    st = data.store()
    speed = speed if speed in (1, 4, 16) else max(0.25, min(float(speed), 32.0))
    t = st.t0 if t_from is None else max(st.t0, min(float(t_from), st.t1))
    ms = moments.compute(st) if moments_on else []
    fired = {m["moment_id"] for m in ms if m["t"] < t}
    last_insight, line = t, None
    t_wall = time.perf_counter()
    tick = 0
    yield {"event": "hello", "data": json.dumps(dict(source=st.source, match_id=st.match_id, t=t, speed=speed,
                                                     t0=st.t0, t1=st.t1))}
    t_start = t
    while t <= st.t1:
        fr = st.frame(t)
        yield {"event": "frame", "data": json.dumps(fr)}
        for m in ms:
            if m["moment_id"] not in fired and m["t"] <= t:
                fired.add(m["moment_id"])
                full = await asyncio.get_running_loop().run_in_executor(None, service.moment_fast, m["moment_id"])
                if full:
                    yield {"event": "moment", "data": json.dumps(full, default=str)}
        # the pundit call can take seconds: it runs in a thread and its line goes out when ready, so frames never wait
        if line is None and t - last_insight >= INSIGHT_EVERY_S:
            last_insight = t
            line = asyncio.get_running_loop().run_in_executor(None, _line, st, t)
        if line is not None and line.done():
            ins, line = line.result(), None
            if ins:
                yield {"event": "insight", "data": json.dumps(ins)}
        tick += 1
        delay = t_wall + tick * 0.1 - time.perf_counter()
        await asyncio.sleep(max(0.0, delay))
        # the match clock follows the wall clock, so 16x really plays at 16x even if a tick was slow
        t = round(t_start + (time.perf_counter() - t_wall) * speed, 2)
    yield {"event": "end", "data": json.dumps({"t": st.t1})}
