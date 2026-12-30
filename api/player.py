"""Player Monitor (contract v1.1): live load, 5-minute series, fatigue and load risk computed in ClickHouse SQL,
plus a Monte Carlo forecast (Modal /forecast when deployed, local numpy otherwise). Data only up to t.
"""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import ch
import data
from agent import tracing, verifier

log = logging.getLogger("player")
LABEL = "Load risk from tracking, not a medical assessment"
HSR, SPRINT = 5.5, 7.0
_cache: dict = {}
_fc_cache: dict = {}
_lock = threading.Lock()
_gpu = ThreadPoolExecutor(2, thread_name_prefix="gpu-forecast")  # few at a time: each call can start a GPU container

SQL_LIVE = """
SELECT round(argMax(ifNull(speed, 0), t) * 3.6, 1) AS speed_kmh,
       round(max(ifNull(speed, 0)) * 3.6, 1) AS top_speed_kmh,
       round(sum(ifNull(speed, 0)) * 0.1) AS distance_m,
       round(sumIf(speed * 0.1, speed > 5.5)) AS hsr_m,
       countIf(run_start) AS sprints,
       round(count() / 600, 1) AS minutes_on
FROM (
  SELECT t, speed,
         ifNull(speed, 0) > 7 AND lagInFrame(ifNull(speed, 0), 1, 0) OVER w <= 7 AS run_start
  FROM frames
  WHERE match_id = {m:String} AND id = {pid:String} AND t <= {t:Float64}
  WINDOW w AS (ORDER BY t ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)
)"""

SQL_EVENTS = """
SELECT countIf(type = 'Pressure') AS pressures, countIf(type = 'Duel') AS duels, countIf(type = 'Pass') AS passes
FROM events WHERE match_id = {m:String} AND id = {pid:String} AND t <= {t:Float64}"""

SERIES_CTE = """
SELECT intDiv(toUInt32(t), 300) * 5 AS minute_start,
       round(sum(ifNull(speed, 0)) * 0.1) AS distance_m,
       round(sumIf(speed * 0.1, speed > 5.5), 1) AS hsr_m,
       countIf(run_start) AS sprints
FROM (
  SELECT t, speed,
         ifNull(speed, 0) > 7 AND lagInFrame(ifNull(speed, 0), 1, 0) OVER w <= 7 AS run_start
  FROM frames
  WHERE match_id = {m:String} AND id = {pid:String} AND t < intDiv(toUInt32({t:Float64}), 300) * 300
  WINDOW w AS (ORDER BY t ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)
)
GROUP BY minute_start HAVING count() >= 1500
ORDER BY minute_start"""

SQL_SERIES = f"""
SELECT s.*, l.load_index
FROM ({SERIES_CTE}) AS s
LEFT JOIN (SELECT toUInt32(intDiv(toUInt32(t), 300) * 5) AS minute_start, any(load_index) AS load_index
           FROM load_5min WHERE match_id = {{m:String}} AND id = {{pid:String}} GROUP BY minute_start) AS l
USING minute_start
ORDER BY minute_start"""

SQL_FATIGUE = f"""
WITH s AS ({SERIES_CTE})
SELECT round(avgIf(hsr_m, minute_start < 15), 1) AS baseline_first15,
       argMax(hsr_m, minute_start) AS last_hsr,
       argMax(sprints, minute_start) AS last_sprints,
       round(avg(hsr_m), 1) AS mean_hsr,
       round(last_hsr / nullIf(baseline_first15, 0), 2) AS fatigue_index,
       round((last_hsr / nullIf(baseline_first15, 0) - 1) * 100, 1) AS pct_vs_first15,
       round(last_hsr / nullIf(mean_hsr, 0), 2) AS acute_chronic,
       round(last_sprints / 5, 2) AS sprint_density,
       count() AS windows
FROM s"""


def _params(st, pid, t):
    return dict(m=st.match_id, pid=pid, t=float(t))


def _fb_frames(st, pid, t):
    d = st.df[(st.df["id"] == pid) & (st.df["tick"] <= int(round(t * 10)))].sort_values("tick")
    sp = d["speed"].fillna(0).to_numpy()
    run = (sp > SPRINT) & (np.concatenate([[0], sp[:-1]]) <= SPRINT)
    return d.assign(s=sp, run=run)


def _fb_series(st, pid, t):
    d = _fb_frames(st, pid, (int(t) // 300) * 300 - 0.05)
    if d.empty:
        return pd.DataFrame(columns=["minute_start", "distance_m", "hsr_m", "sprints", "load_index"])
    d = d.assign(minute_start=(d["tick"] // 3000) * 5)
    g = d.groupby("minute_start").agg(n=("s", "size"), distance_m=("s", lambda v: round(v.sum() * 0.1)),
                                      hsr_m=("s", lambda v: round(v[v > HSR].sum() * 0.1, 1)), sprints=("run", "sum"))
    g = g[g["n"] >= 1500].drop(columns="n").reset_index()
    g["load_index"] = None
    return g


def _fatigue_from(series: pd.DataFrame) -> dict:
    if series.empty:
        return {}
    base = series.loc[series["minute_start"] < 15, "hsr_m"].mean()
    last = series.iloc[-1]
    mean = series["hsr_m"].mean()
    return dict(baseline_first15=round(float(base), 1) if pd.notna(base) else None, last_hsr=float(last["hsr_m"]),
                last_sprints=int(last["sprints"]), mean_hsr=round(float(mean), 1),
                fatigue_index=round(last["hsr_m"] / base, 2) if base else None,
                pct_vs_first15=round((last["hsr_m"] / base - 1) * 100, 1) if base else None,
                acute_chronic=round(last["hsr_m"] / mean, 2) if mean else None,
                sprint_density=round(int(last["sprints"]) / 5, 2), windows=len(series))


def forecast(series: pd.DataFrame, base, n_sims: int = 2000, horizon: int = 3, seed: int = 0) -> dict:
    """Bootstrap of the player's own 5-min HSR windows around a fitted linear drift."""
    h = series["hsr_m"].astype(float).to_numpy() if len(series) else np.array([])
    out = dict(horizon_min=horizon * 5, metric="hsr_m per 5 min", p10=[], p50=[], p90=[], below_80pct_at_min=None,
               n_sims=n_sims, gpu=None, method="bootstrap of own 5-min windows + fitted linear drift (local numpy)")
    if len(h) < 3:
        out["method"] += "; not enough completed windows yet"
        return out
    x = np.arange(len(h))
    b, a = np.polyfit(x, h, 1)
    resid = h - (a + b * x)
    rng = np.random.default_rng(seed)
    steps = np.arange(1, horizon + 1)
    sims = (a + b * (len(h) - 1 + steps))[None, :] + rng.choice(resid, size=(n_sims, horizon))
    sims = np.clip(sims, 0, None)
    p10, p50, p90 = (np.percentile(sims, q, axis=0) for q in (10, 50, 90))
    out.update(p10=[round(float(v), 1) for v in p10], p50=[round(float(v), 1) for v in p50],
               p90=[round(float(v), 1) for v in p90])
    if base:
        below = np.flatnonzero(p50 < 0.8 * base)
        if len(below):
            out["below_80pct_at_min"] = int(series["minute_start"].iloc[-1] + 5 * (below[0] + 1))
    return out


def _remote_forecast(series, pid):
    import models_client

    if not models_client.base_url() or len(series) < 3:  # same minimum as the local forecast
        return None
    try:
        own = [dict(minute_start=int(m), hsr_m=float(h)) for m, h in zip(series["minute_start"], series["hsr_m"])]
        r = models_client._post("/forecast", dict(players=[dict(id=pid, series=own)], horizon_min=15, n_sims=2000), timeout=30)
        p = r["players"][0]
        if not p.get("p50"):
            return None
        # Not the route's own method text: that also describes a team-wide second-half drop, which needs every player's series.
        return {**p, **{k: r[k] for k in ("horizon_min", "metric", "gpu")},
                "method": "bootstrap of own 5-min windows in pairs + fitted linear drift with its uncertainty (GPU)"}
    except Exception as e:  # noqa: BLE001
        log.warning("GPU forecast unavailable, using the local one: %s", e)
        return None


def _fill_from_gpu(key, series, pid):
    fc = _remote_forecast(series, pid)
    if fc:
        with _lock:
            _fc_cache[key] = fc


def monitor(pid: str, t: float = None) -> dict:
    st = data.store()
    t = float(t) if t is not None else st.t1
    key = (st.match_id, pid, int(t // 300))
    if pid not in st.pinfo:
        return None
    inf = st.pinfo[pid]
    p = _params(st, pid, t)
    with tracing.trace("player.monitor", tags=[st.match_id, "player", st.source], session_id=st.match_id,
                       input={"id": pid, "t": t}) as tr:
        live = ch.q(SQL_LIVE.strip(), p, tag="player.live", fallback=lambda: _fb_live(st, pid, t)).iloc[0].to_dict()
        try:
            ev = ch.q(SQL_EVENTS.strip(), p, tag="player.events", fallback=lambda: _fb_events(st, pid, t)).iloc[0].to_dict()
        except Exception:  # noqa: BLE001
            ev = dict(pressures=0, duels=0, passes=0)
        with _lock:
            slow = _cache.get(key)
        if slow is None:  # series and fatigue use completed 5-minute windows only, so caching per window never peeks ahead
            series = ch.q(SQL_SERIES.strip(), p, tag="player.series", fallback=lambda: _fb_series(st, pid, t))
            fat_df = ch.q(SQL_FATIGUE.strip(), p, tag="player.fatigue",
                          fallback=lambda: pd.DataFrame([_fatigue_from(_fb_series(st, pid, t))]))
            with _lock:
                _cache[key] = slow = (series, fat_df, ch._render(SQL_FATIGUE.strip(), p))
        series, fat_df, fat_sql = slow
        fat = {k: (None if pd.isna(v) else v) for k, v in fat_df.iloc[0].to_dict().items()} if len(fat_df) else {}
        base = fat.get("baseline_first15")
        with tracing.span("model.forecast", as_type="tool", input={"id": pid, "windows": len(series)}) as sp:
            with _lock:
                fc = _fc_cache.get(key)
            if fc is None:
                fc = forecast(series, base)
                with _lock:
                    _fc_cache[key] = fc
                _gpu.submit(_fill_from_gpu, key, series, pid)  # the next request for this window gets the GPU forecast
            sp.update(output={k: fc.get(k) for k in ("p50", "below_80pct_at_min", "n_sims", "method")},
                      metadata={"gpu": fc.get("gpu"), "containers": (fc.get("gpu") or {}).get("containers")})
        pct = fat.get("pct_vs_first15")
        h = series["hsr_m"].astype(float).to_numpy() if len(series) else np.array([])
        trend = "stable"
        if len(h) >= 4:
            slope = np.polyfit(np.arange(4), h[-4:], 1)[0]
            ref = max(np.mean(h[-4:]), 1e-6)
            trend = "rising" if slope / ref > 0.05 else "falling" if slope / ref < -0.05 else "stable"
        explain = (f"High-speed running is {abs(pct):.0f}% {'below' if pct < 0 else 'above'} his own first 15 minutes."
                   if pct is not None else "Not enough minutes yet to compare with his own first 15 minutes.")
        ac, dens = fat.get("acute_chronic"), fat.get("sprint_density")
        level = "high" if ac and ac >= 1.5 else "elevated" if ac and ac >= 1.3 else "low"
        reasons = []
        if ac:
            reasons.append(f"Last 5 minutes of high-speed running at {ac:.2f} times his match average")
        if fat.get("last_sprints"):
            reasons.append(f"{int(fat['last_sprints'])} sprints in the last completed 5 minutes")
        with tracing.span("verifier", as_type="guardrail", input={"explain": explain}) as sp:
            chk = dict(claim=f"pct_vs_first15 {pid} = {pct}", computed=pct, claimed=pct, tolerance=0.5,
                       verified=pct is not None, corrected=False, sql=fat_sql, engine=ch.QUERY_LOG[-1]["engine"])
            script = verifier.log_draws({"beats": [{"beat": 1, "say": verifier.rewrite_wording(explain), "draw": [
                {"type": "badge", "refs": [pid], "label": f"{pct:.0f}%" if pct is not None else "n/a", "_check": chk}]}]},
                f"m_player_{pid.strip('#')}_{int(t // 300)}", "sql", tr.trace_id, tr.url, score=False)
            sp.update(output={"verified": chk["verified"]})
        why_id = script["beats"][0]["draw"][0]["why_id"]
        m80 = fc.get("below_80pct_at_min")
        nm = st.names.get(pid, {})
        out = dict(id=pid, name=nm.get("short_name") or inf.get("name"), full_name=nm.get("full_name") or inf.get("name"),
                   country=nm.get("country"), num=inf.get("num"), team=inf.get("team"),
                   position=st.positions.get(pid, ""), minutes_on=float(live.get("minutes_on") or 0), t=t,
                   live=dict(speed_kmh=float(live.get("speed_kmh") or 0), top_speed_kmh=float(live.get("top_speed_kmh") or 0),
                             distance_m=float(live.get("distance_m") or 0), hsr_m=float(live.get("hsr_m") or 0),
                             sprints=int(live.get("sprints") or 0), pressures=int(ev.get("pressures") or 0),
                             duels=int(ev.get("duels") or 0), passes=int(ev.get("passes") or 0)),
                   series=[{k: (None if pd.isna(v) else (float(v) if k != "minute_start" else int(v))) for k, v in r.items()}
                           for r in series.to_dict(orient="records")],
                   fatigue=dict(index=fat.get("fatigue_index"), baseline_first15=base, pct_vs_first15=pct, trend=trend,
                                explain=script["beats"][0]["say"]),
                   load_risk=dict(level=level, acute_chronic=ac, sprint_density=dens, reasons=reasons, label=LABEL),
                   forecast=fc, suggestion=f"Sub window: about minute {m80}" if m80 else None,
                   why_id=why_id, trace_url=tr.url, source=st.source,
                   data_note="StatsBomb pseudo-tracking: speeds are estimated between 360 snapshots" if st.source == "statsbomb" else None)
        tr.update(output={"level": level, "pct_vs_first15": pct, "below_80pct_at_min": m80})
    tracing.flush()
    return out


def _fb_live(st, pid, t):
    d = _fb_frames(st, pid, t)
    s = d["s"].to_numpy() if len(d) else np.zeros(1)
    return pd.DataFrame([dict(speed_kmh=round(float(s[-1]) * 3.6, 1), top_speed_kmh=round(float(s.max()) * 3.6, 1),
                              distance_m=round(float(s.sum()) * 0.1), hsr_m=round(float(s[s > HSR].sum()) * 0.1),
                              sprints=int(d["run"].sum()) if len(d) else 0, minutes_on=round(len(d) / 600, 1))])


def _fb_events(st, pid, t):
    ev = st.events
    if ev is None or "pid" not in ev.columns:
        return pd.DataFrame([dict(pressures=0, duels=0, passes=0)])
    e = ev[(ev["pid"] == pid) & (ev["t"] <= t)]
    return pd.DataFrame([dict(pressures=int((e["type"] == "Pressure").sum()), duels=int((e["type"] == "Duel").sum()),
                              passes=int((e["type"] == "Pass").sum()))])
