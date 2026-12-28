"""Per-client request limits, kept in memory by each API container."""
import threading
import time
from collections import Counter

from fastapi import HTTPException, Request


def per_client(limit: int, window_s: int):
    """Route dependency: 429 once a client IP has made `limit` calls in the current window."""
    hits: Counter = Counter()
    window = {"start": 0.0}
    lock = threading.Lock()

    def check(request: Request):
        who = request.client.host if request.client else ""
        with lock:
            if time.time() - window["start"] >= window_s:
                hits.clear()
                window["start"] = time.time()
            hits[who] += 1
            over = hits[who] > limit
        if over:
            raise HTTPException(429, "too many requests, try again later", headers={"Retry-After": str(window_s)})

    return check
