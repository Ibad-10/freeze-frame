"""Glue between endpoints and the agent: moment cache + prewarm, load card, what-if proxy."""
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import ch
import config
import data
import moments

log = logging.getLogger("service")

_moments: dict = {}
_inflight: dict = {}
_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="analyst")


def _cache_file(mid):
    st = data.store()
    return config.CACHE / f"moment_{st.source}_{st.match_id}_{mid}.json"


def _final(out) -> bool:
    from agent import llm

    return out.get("model") != "template" or not llm.available()


def _analyze(mid, use_claude=True):
    from agent import analyst

    m = moments.get(mid)
    if m is None:
        return None
    try:
        out = analyst.analyze(m, use_claude=use_claude)
    except Exception as e:  # noqa: BLE001
        log.exception("analyze failed for %s: %s", mid, e)
        out = analyst.analyze(m, use_claude=False)
    out["_ts"] = time.time()
    with _lock:
        _moments[mid] = out
        _inflight.pop(mid, None)
    if not _final(out):
        return out
    try:
        import tts

        if not data.store().synthetic:
            tts.attach(out)
    except Exception as e:  # noqa: BLE001
        log.warning("tts attach failed: %s", e)
    with _lock:
        _moments[mid] = out
    _cache_file(mid).write_text(json.dumps(out, default=str))
    return out


def _submit(mid):
    with _lock:
        fut = _inflight.get(mid)
        if fut is None:
            fut = _inflight[mid] = _pool.submit(_analyze, mid, True)
    return fut


def _load_disk(mid):
    f = _cache_file(mid)
    if f.exists():
        out = json.loads(f.read_text())
        with _lock:
            _moments.setdefault(mid, out)
        return out
    return None


def _instant(mid):
    """Template script built from computed numbers (no LLM, no GPU); kept until the full build lands."""
    from agent import analyst

    out = analyst.analyze(moments.get(mid), use_claude=False)
    out["_ts"] = time.time()
    out["pending"] = True
    with _lock:
        _moments.setdefault(mid, out)
    return out


def moment_json(mid: str, wait: bool = False, timeout: float = 60.0):
    """Never builds on the request path unless wait=True: cached -> disk -> instant template + background build."""
    with _lock:
        cached = _moments.get(mid)
    if cached is not None:
        if not _final(cached) and time.time() - cached.get("_ts", 0) > 90:
            _submit(mid)
        return cached
    out = _load_disk(mid)
    if out is not None:
        return out
    if moments.get(mid) is None:
        return None
    fut = _submit(mid)
    if wait:
        try:
            return fut.result(timeout=timeout)
        except Exception:  # noqa: BLE001
            pass
    return _instant(mid)


moment_fast = moment_json


def _fill_audio(mid):
    with _lock:
        out = _moments.get(mid)
    if not out or not _final(out) or data.store().synthetic:
        return
    if all(b.get("audio_url") for b in out.get("beats", [])):
        return
    import tts

    tts.attach(out)
    _cache_file(mid).write_text(json.dumps(out, default=str))


def prewarm():
    def run():
        try:
            ms = moments.compute()
            for m in ms:
                _load_disk(m["moment_id"])
            todo = [m["moment_id"] for m in sorted(ms, key=lambda m: -m["score"])
                    if not _cache_file(m["moment_id"]).exists()]
            for mid in todo:
                _instant(mid)
            for f in [_submit(mid) for mid in todo]:
                try:
                    f.result(timeout=180)
                except Exception as e:  # noqa: BLE001
                    log.warning("prewarm build failed: %s", e)
            for m in ms:
                _fill_audio(m["moment_id"])
            log.info("prewarm done: %d moments, %d built now", len(ms), len(todo))
        except Exception as e:  # noqa: BLE001
            log.warning("prewarm failed: %s", e)

    threading.Thread(target=run, daemon=True, name="prewarm").start()


def invalidate():
    with _lock:
        _moments.clear()


def live_insight(t: float):
    try:
        import models_client

        return models_client.pundit_insight(t)
    except Exception:  # noqa: BLE001
        return None


# ---- load card --------------------------------------------------------------------------------
def load_card() -> dict:
    """Load per 5 minutes against each player's own first 15 minutes. Metrica full-match data preferred."""
    f = config.DATA_OUT / "metrica_load.parquet"
    sb = config.DATA_OUT / "sb_load.parquet"
    if data.store().source != "metrica":
        return _card_from_store()
    if f.exists():
        df = pd.read_parquet(f)
        metric = "hsr_m" if "hsr_m" in df.columns else next((c for c in df.columns if "hsr" in c.lower()), None)
        return _card(df, metric or "distance", "high-speed running (m, >5.5 m/s) per 5 min", "metrica")
    if sb.exists():
        df = pd.read_parquet(sb)
        return _card(df, "load_index" if "load_index" in df.columns else df.columns[-1], "load index per 5 min (events)", "statsbomb")
    return _card_from_store()


def _card(df, metric, label, source):
    win = "window" if "window" in df.columns else next((c for c in df.columns if c.startswith("win") or c in ("bin", "min5", "minute_bin", "t5")), None)
    if win is None:
        win = df.columns[1]
    players = []
    for pid, g in df.groupby("id" if "id" in df.columns else "player_id"):
        g = g.sort_values(win)
        series = [round(float(v), 1) for v in g[metric].fillna(0)]
        if not series:
            continue
        base = float(np.mean(series[:3])) if len(series) >= 3 else float(series[0])
        now = series[-1]
        pct = round((now - base) / base * 100, 1) if base else 0.0
        name = str(g["name"].iloc[0]) if "name" in g.columns else (str(g["player_name"].iloc[0]) if "player_name" in g.columns else str(pid))
        team = str(g["team"].iloc[0]) if "team" in g.columns else ""
        if len(series) < 4:
            continue
        players.append(dict(id=str(pid) if str(pid).startswith("#") else f"#P{pid}", name=name, team=team, series=series,
                            baseline=round(base, 1), now=now, pct_change=pct, red_zone=bool(pct <= -25),
                            note=f"{abs(pct):.0f}% {'below' if pct < 0 else 'above'} own first 15 min" if base else ""))
    return dict(window_min=5, metric=label, source=source, players=players)


def _card_from_store():
    st = data.store()
    df = st.df[["tick", "id", "team", "speed"]].copy()
    df["win"] = (df["tick"] // 3000).astype(int)
    df["hsr"] = np.where(df["speed"] > 5.5, df["speed"] * 0.1, 0.0)
    agg = df.groupby(["id", "team", "win"], as_index=False).agg(hsr=("hsr", "sum"), n=("hsr", "size"))
    agg = agg[agg["n"] >= 2500]  # only windows the player was on for at least ~4 of the 5 minutes
    agg["name"] = agg["id"].map(lambda i: st.pinfo.get(i, {}).get("name", i))
    out = _card(agg.rename(columns={"win": "window"}), "hsr", "high-speed running (m, >5.5 m/s) per 5 min", st.source)
    if st.synthetic:
        out["_synthetic"] = True
    return out
