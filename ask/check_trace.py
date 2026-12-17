"""Fetch an ask.player trace back from Langfuse and print its observation tree (names, types, models, usage).
Usage: python check_trace.py <trace_id>. Prints no keys."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
import config  # noqa: E402,F401
from agent import tracing  # noqa: E402

lf = tracing._client()
tid = sys.argv[1]
obs = []
for _ in range(6):
    try:
        r = lf.api.observations.get_many(trace_id=tid, limit=100)
        obs = list(getattr(r, "data", r))
        if obs:
            break
    except Exception as e:  # noqa: BLE001
        print("waiting:", str(e)[:200])
    time.sleep(5)


def g(o, k):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


obs = sorted(obs, key=lambda o: str(g(o, "start_time") or g(o, "startTime")))
by_id = {g(o, "id"): o for o in obs}


def parent(o):
    return g(o, "parent_observation_id") or g(o, "parentObservationId")


def depth(o):
    d = 0
    while parent(o) and parent(o) in by_id and d < 10:
        o, d = by_id[parent(o)], d + 1
    return d


print("observations:", len(obs))
for o in obs:
    extra = []
    if g(o, "model"):
        extra.append(f"model={g(o, 'model')}")
    u = g(o, "usage_details") or g(o, "usageDetails")
    if u:
        extra.append(f"usage={dict(u)}")
    md = g(o, "metadata") or {}
    for k in ("ms", "sandbox_id", "user"):
        if isinstance(md, dict) and k in md:
            extra.append(f"{k}={md[k]}")
    print("  " * depth(o) + f"- {g(o, 'type'):<10} {g(o, 'name')}  {' '.join(extra)}")
