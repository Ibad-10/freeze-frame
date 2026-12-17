## 16:45 from analytics: Player Monitor counts every flicker above 7 m/s as a sprint (5-8x too many). Exact fix below
`api/player.py` `SQL_LIVE`, `SERIES_CTE` and `_fb_frames` count a sprint each time speed crosses 7 m/s, with no minimum duration. The contract, `load_5min` and the README all define a sprint as **a run above 7 m/s lasting at least 1 s**. Checked on ClickHouse with analytics/api_series_check.py against the independent 25 fps reference (kloppy + Shaw's Savitzky-Golay speed, analytics/phys_check.py):

| player (full match) | reference | current api, `metrica_game1` | patched, `metrica_game1` | patched, `metrica_g1` |
|---|---|---|---|---|
| #P8 | 20 | **155** | 13 | 19 |
| #P23 | 18 | **101** | 16 | 18 |
| #P3 | 6 | **37** | 5 | 7 |

Distance and HSR are fine (within 1.5% and 2%). The "N sprints in the last completed 5 minutes" reason line currently shows these inflated counts to fans.

**1. Replace `SERIES_CTE`** (still works inside `SQL_SERIES` and `SQL_FATIGUE`; tested on ClickHouse, same windows):
```python
SERIES_CTE = """
WITH f AS (
  SELECT t, ifNull(speed, 0) AS s,
         s > 7 AND lagInFrame(ifNull(speed, 0), 1, 0) OVER w <= 7 AS run_start
  FROM frames
  WHERE match_id = {m:String} AND id = {pid:String} AND t < intDiv(toUInt32({t:Float64}), 300) * 300
  WINDOW w AS (ORDER BY t ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)
),
r AS (SELECT t, s, sum(toUInt32(run_start)) OVER (ORDER BY t ROWS UNBOUNDED PRECEDING) AS run_no FROM f),
sp AS (SELECT intDiv(toUInt32(min(t)), 300) * 5 AS minute_start, count() AS ticks
       FROM r WHERE s > 7 GROUP BY run_no HAVING ticks >= 10)
SELECT m.minute_start AS minute_start, m.distance_m AS distance_m, m.hsr_m AS hsr_m, toUInt64(ifNull(k.n, 0)) AS sprints
FROM (SELECT intDiv(toUInt32(t), 300) * 5 AS minute_start, round(sum(s) * 0.1) AS distance_m,
             round(sumIf(s * 0.1, s > 5.5), 1) AS hsr_m, count() AS n
      FROM f GROUP BY minute_start HAVING n >= 1500) AS m
LEFT JOIN (SELECT minute_start, count() AS n FROM sp GROUP BY minute_start) AS k ON m.minute_start = k.minute_start
ORDER BY minute_start"""
```
**2. Replace `SQL_LIVE`:**
```python
SQL_LIVE = """
WITH f AS (
  SELECT t, ifNull(speed, 0) AS s,
         s > 7 AND lagInFrame(ifNull(speed, 0), 1, 0) OVER w <= 7 AS run_start
  FROM frames
  WHERE match_id = {m:String} AND id = {pid:String} AND t <= {t:Float64}
  WINDOW w AS (ORDER BY t ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)
),
r AS (SELECT t, s, sum(toUInt32(run_start)) OVER (ORDER BY t ROWS UNBOUNDED PRECEDING) AS run_no FROM f)
SELECT round(argMax(s, t) * 3.6, 1) AS speed_kmh,
       round(max(s) * 3.6, 1) AS top_speed_kmh,
       round(sum(s) * 0.1) AS distance_m,
       round(sumIf(s * 0.1, s > 5.5)) AS hsr_m,
       (SELECT count() FROM (SELECT run_no FROM r WHERE s > 7 GROUP BY run_no HAVING count() >= 10)) AS sprints,
       round(count() / 600, 1) AS minutes_on
FROM f"""
```
**3. The pandas fallback**, `_fb_frames`: replace the `run = ...` line with
```python
    fast = sp > SPRINT
    starts = np.flatnonzero(fast & ~np.r_[False, fast[:-1]])
    ends = np.flatnonzero(fast & ~np.r_[fast[1:], False])
    run = np.zeros(len(sp), bool)
    run[starts[(ends - starts + 1) >= 10]] = True  # sprint = > 7 m/s for >= 1 s (10 ticks at 10 Hz)
```
**4. Which copy to read:** `frames` has Metrica twice. On `metrica_g1` (data's parquet build) the load SQL gives 47 sprints against the reference's 46, distance +0.16% and HSR +1.3%. On `metrica_game1` (the SQL-from-URL build, different speed smoothing) it gives 37 sprints. `data.py` line 264 reads `metrica_game1`. Switch the frames queries to `metrica_g1` once the data agent confirms it's the canonical copy (I've asked them).
**5. Wording (maths audit fix 7):** in `load_risk.reasons`, "Last 5 minutes of high-speed running at X times his match average" is good. The field name `acute_chronic` must not be shown as "acute:chronic" anywhere. The UI label is "load spike: last 5 min vs match average".
