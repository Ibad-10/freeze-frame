"""Check the Player Monitor's own SQL (api/player.py SERIES_CTE, read as text) against the independent
reference in phys_check.json. Read-only: runs the SELECT on ClickHouse.

python api_series_check.py -> writes api_series_check.json
"""
import json
import os

from ch_ro import client
from pc_ref import HERE, ROOT


# Proposed replacement for api/player.py: a sprint is a run above 7 m/s lasting >= 1 s (10 ticks at 10 Hz),
# counted in the 5-minute window where it starts (the contract's and load_5min's definition).
NEW_SERIES_CTE = """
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

NEW_SQL_LIVE = """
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


def series_cte():
    src = open(os.path.join(ROOT, "api", "player.py"), encoding="utf-8").read()
    return src.split('SERIES_CTE = """')[1].split('"""')[0]


def run(t_end=6000.0):
    ref = json.load(open(os.path.join(HERE, "phys_check.json")))["per_player_ref"]
    c, cte = client(), series_cte()
    out = {"reference": "phys_check.json per_player_ref (kloppy + Shaw SG speed, 25 fps)", "rows": []}
    fatigue = 'WITH s AS ({cte}) SELECT count(), argMax(sprints, minute_start), round(avg(hsr_m), 1) FROM s'
    for mid in ("metrica_game1", "metrica_g1"):
        for pid, r in ref.items():
            p = dict(m=mid, pid=pid, t=t_end)
            row = {"match_id": mid, "id": pid, "sprints_ref": r["sprints"], "distance_ref": r["distance_m"], "hsr_ref": r["hsr_m"]}
            for k, q in (("current", cte), ("patched", NEW_SERIES_CTE)):
                d, h, s, n = c.query(f"SELECT sum(distance_m), sum(hsr_m), sum(sprints), count() FROM ({q})", parameters=p).result_rows[0]
                row[k] = {"windows": int(n), "distance_m": float(d or 0), "hsr_m": round(float(h or 0), 1), "sprints": int(s or 0)}
            row["patched_fatigue_cte_ok"] = c.query(fatigue.format(cte=NEW_SERIES_CTE), parameters=p).result_rows[0][0] == row["patched"]["windows"]
            row["patched_live_sprints"] = int(c.query(NEW_SQL_LIVE, parameters=p).result_rows[0][4])
            out["rows"].append(row)
    with open(os.path.join(HERE, "api_series_check.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    return out


if __name__ == "__main__":
    for r in run()["rows"]:
        print(r)
