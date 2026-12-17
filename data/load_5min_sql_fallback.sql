-- FALLBACK ONLY. 10 Hz approximation: undercounts sprints by about 20% vs the 25 fps build, prefer the parquet
-- (out/ch/load_5min__metrica.parquet via load_clickhouse.py or api init).
-- Fills load_5min for metrica_game1 from the 10 Hz frames table, and only if load_5min has no rows for it yet.
-- Run after load_from_url.sql (or any load of metrica_game1 frames).

-- load_5min for Metrica, computed in SQL from the 10 Hz frames:
-- distance = sum(speed * 0.1 s), HSR = distance at speed > 5.5 m/s, sprint = run of > 7 m/s lasting >= 1 s
-- (counted in the window where it starts), pct_vs_first15 = distance per minute vs the player's first 15 min.
INSERT INTO load_5min (match_id, t, id, name, num, team, period, minute_start, minutes_on, distance_m, hsr_m,
                       sprints, pct_vs_first15, hsr_pct_vs_first15)
WITH
    ps AS (SELECT period, min(t) AS p0 FROM frames WHERE match_id = 'metrica_game1' GROUP BY period),
    f AS (
        SELECT fr.id AS id, fr.name AS name, fr.num AS num, fr.team AS team,
               fr.period AS period, fr.t AS t, coalesce(fr.speed, 0) AS s,
               intDiv(toUInt32(round((fr.t - ps.p0) * 10)), 3000) AS w,
               s > 7 AND (lagInFrame(coalesce(fr.speed, 0), 1, 0) OVER o) <= 7 AS run_start
        FROM frames AS fr
        INNER JOIN ps ON fr.period = ps.period
        WHERE fr.match_id = 'metrica_game1' AND fr.team IN ('home', 'away')
        WINDOW o AS (PARTITION BY fr.id, fr.period ORDER BY fr.t ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
    ),
    runs AS (  -- label each > 7 m/s run, then keep runs lasting >= 1 s (10 ticks)
        SELECT id, period, t, w, s,
               sum(toUInt32(run_start)) OVER (PARTITION BY id, period ORDER BY t ROWS UNBOUNDED PRECEDING) AS run_no
        FROM f
    ),
    sprint_runs AS (
        SELECT id, period, argMin(w, t) AS start_w, count() AS ticks
        FROM runs WHERE s > 7
        GROUP BY id, period, run_no
        HAVING ticks >= 10
    ),
    win AS (
        SELECT id, name, num, team, period, w,
               count() / 600 AS minutes_on,
               sum(s * 0.1) AS distance_m,
               sumIf(s * 0.1, s > 5.5) AS hsr_m
        FROM f
        GROUP BY id, name, num, team, period, w
        HAVING minutes_on >= 0.5
    ),
    sp AS (SELECT id, period, start_w AS w, count() AS n FROM sprint_runs GROUP BY id, period, start_w),
    j AS (
        SELECT win.*, coalesce(sp.n, 0) AS n_sprints, ps.p0 AS p0,
               sumIf(win.distance_m, win.period = 1 AND win.w < 3) OVER (PARTITION BY win.id)
                 / sumIf(win.minutes_on, win.period = 1 AND win.w < 3) OVER (PARTITION BY win.id) AS base_d,
               sumIf(win.hsr_m, win.period = 1 AND win.w < 3) OVER (PARTITION BY win.id)
                 / sumIf(win.minutes_on, win.period = 1 AND win.w < 3) OVER (PARTITION BY win.id) AS base_h
        FROM win
        LEFT JOIN sp ON win.id = sp.id AND win.period = sp.period AND win.w = sp.w
        INNER JOIN ps ON win.period = ps.period
    )
SELECT 'metrica_game1', round(p0 + w * 300, 1), id, name, num, team, period, toUInt16((period - 1) * 45 + w * 5),
       minutes_on, round(distance_m, 1), round(hsr_m, 1), n_sprints,
       round((distance_m / minutes_on / base_d - 1) * 100, 1),
       if(base_h > 0, round((hsr_m / minutes_on / base_h - 1) * 100, 1), NULL)
FROM j
WHERE (SELECT count() FROM load_5min WHERE match_id = 'metrica_game1') = 0;
