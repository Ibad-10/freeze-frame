-- Load Metrica Sample Game 1 straight from GitHub into ClickHouse with url(). Run ddl.sql first.
-- Safe to re-run. The staging table metrica_raw is always re-filled from the web. frames and events for
-- 'metrica_game1' are filled from it ONLY when ClickHouse has no rows for that match yet, so this never
-- duplicates or overwrites a load from data/out (api init or load_clickhouse.py). Canonical Metrica id: metrica_game1.
-- load_5min for Metrica comes from out/ch/load_5min__metrica.parquet (25 fps build), not from this file.
--
-- The raw tracking CSVs have THREE header rows (team, jersey, names) and blank names for the y columns, so
-- they are read as 'CSV' with input_format_csv_skip_first_lines = 3 and an explicit structure. The events CSV
-- has one normal header row and is read as 'CSVWithNames'.
-- Raw coordinates are 0..1 (x left->right, y top->bottom), converted here to metres (x*105, y*68).
-- Teams swap ends at half time, so each period is flipped when needed so the home team attacks right.
-- Missing positions are "NaN" in the source and are filtered with isFinite().

CREATE TABLE IF NOT EXISTS metrica_raw
(
    side   LowCardinality(String),
    period UInt8,
    frame  UInt32,
    t      Float64,
    id     LowCardinality(String),
    x01    Float64,
    y01    Float64
)
ENGINE = MergeTree
ORDER BY (side, id, frame);

TRUNCATE TABLE IF EXISTS metrica_raw;

-- Remove the obsolete Metrica id 'metrica_g1' (an earlier version of this file used it, canonical is metrica_game1)
ALTER TABLE frames DROP PARTITION 'metrica_g1';
ALTER TABLE events DROP PARTITION 'metrica_g1';
ALTER TABLE load_5min DROP PARTITION 'metrica_g1';

-- Home team (players 1-14) + ball, 25 fps, wide -> long with ARRAY JOIN
INSERT INTO metrica_raw
SELECT 'home', period, frame, t, p.1, p.2, p.3
FROM url(
    'https://raw.githubusercontent.com/metrica-sports/sample-data/master/data/Sample_Game_1/Sample_Game_1_RawTrackingData_Home_Team.csv',
    'CSV',
    'period UInt8, frame UInt32, t Float64,
     x11 Float64, y11 Float64, x1 Float64, y1 Float64, x2 Float64, y2 Float64, x3 Float64, y3 Float64,
     x4 Float64, y4 Float64, x5 Float64, y5 Float64, x6 Float64, y6 Float64, x7 Float64, y7 Float64,
     x8 Float64, y8 Float64, x9 Float64, y9 Float64, x10 Float64, y10 Float64, x12 Float64, y12 Float64,
     x13 Float64, y13 Float64, x14 Float64, y14 Float64, xb Float64, yb Float64'
)
ARRAY JOIN [('#P11', x11, y11), ('#P1', x1, y1), ('#P2', x2, y2), ('#P3', x3, y3), ('#P4', x4, y4),
            ('#P5', x5, y5), ('#P6', x6, y6), ('#P7', x7, y7), ('#P8', x8, y8), ('#P9', x9, y9),
            ('#P10', x10, y10), ('#P12', x12, y12), ('#P13', x13, y13), ('#P14', x14, y14),
            ('#B', xb, yb)] AS p
WHERE isFinite(p.2) AND isFinite(p.3)
SETTINGS input_format_csv_skip_first_lines = 3;

-- Away team (players 15-28), the ball is taken from the home file only
INSERT INTO metrica_raw
SELECT 'away', period, frame, t, p.1, p.2, p.3
FROM url(
    'https://raw.githubusercontent.com/metrica-sports/sample-data/master/data/Sample_Game_1/Sample_Game_1_RawTrackingData_Away_Team.csv',
    'CSV',
    'period UInt8, frame UInt32, t Float64,
     x25 Float64, y25 Float64, x15 Float64, y15 Float64, x16 Float64, y16 Float64, x17 Float64, y17 Float64,
     x18 Float64, y18 Float64, x19 Float64, y19 Float64, x20 Float64, y20 Float64, x21 Float64, y21 Float64,
     x22 Float64, y22 Float64, x23 Float64, y23 Float64, x24 Float64, y24 Float64, x26 Float64, y26 Float64,
     x27 Float64, y27 Float64, x28 Float64, y28 Float64, xb Float64, yb Float64'
)
ARRAY JOIN [('#P25', x25, y25), ('#P15', x15, y15), ('#P16', x16, y16), ('#P17', x17, y17), ('#P18', x18, y18),
            ('#P19', x19, y19), ('#P20', x20, y20), ('#P21', x21, y21), ('#P22', x22, y22), ('#P23', x23, y23),
            ('#P24', x24, y24), ('#P26', x26, y26), ('#P27', x27, y27), ('#P28', x28, y28)] AS p
WHERE isFinite(p.2) AND isFinite(p.3)
SETTINGS input_format_csv_skip_first_lines = 3;

-- frames (only if empty for metrica_game1): metres, home attacks right, 10 Hz, speed in SQL.
-- Speed = 6-frame central difference (positions 3 frames before and after, i.e. over 0.24 s), which smooths
-- the 25 fps jitter, values over 12 m/s are treated as tracking glitches (NULL).
-- 10 Hz: 25 fps frame f is at f*0.04 s, frames with f % 5 IN (0, 2) are the nearest ones to each 0.1 s tick.
INSERT INTO frames (match_id, t, period, id, name, num, team, x, y, speed, visible, source)
WITH
    dir AS (
        SELECT period,
               avgIf(x01, side = 'home' AND id != '#B') > avgIf(x01, side = 'away' AND id != '#B') AS flip
        FROM metrica_raw
        GROUP BY period
    ),
    pos AS (
        SELECT r.side AS side, r.period AS period, r.frame AS frame, r.t AS t, r.id AS id,
               if(d.flip, 1 - r.x01, r.x01) * 105 AS x,
               if(d.flip, 1 - r.y01, r.y01) * 68 AS y
        FROM metrica_raw AS r
        INNER JOIN dir AS d ON r.period = d.period
    ),
    vel AS (
        SELECT side, period, frame, t, id, x, y,
               lagInFrame(x, 3) OVER w AS x0, lagInFrame(y, 3) OVER w AS y0, lagInFrame(frame, 3) OVER w AS f0,
               leadInFrame(x, 3) OVER w AS x1, leadInFrame(y, 3) OVER w AS y1, leadInFrame(frame, 3) OVER w AS f1
        FROM pos
        WINDOW w AS (PARTITION BY side, id, period ORDER BY frame
                     ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
    )
SELECT  -- positional insert, aliases are distinct from source column names on purpose
    'metrica_game1'                                             AS c_match_id,
    round(t * 10) / 10                                       AS c_t,
    period,
    id,
    if(id = '#B', 'Ball', concat('Player ', substring(id, 3))) AS c_name,
    if(id = '#B', NULL, toUInt16OrNull(substring(id, 3)))     AS c_num,
    if(id = '#B', 'ball', side)                              AS c_team,
    greatest(0, least(105, x))                               AS c_x,
    greatest(0, least(68, y))                                AS c_y,
    if(f1 - f0 = 6 AND hypot(x1 - x0, y1 - y0) / 0.24 <= 12, hypot(x1 - x0, y1 - y0) / 0.24, NULL) AS c_speed,
    true                                                     AS c_visible,
    'metrica'                                                AS c_source
FROM vel
WHERE frame % 5 IN (0, 2)
  AND (SELECT count() FROM frames WHERE match_id = 'metrica_game1') = 0;

-- events from the events CSV (CSVWithNames), same flip as the tracking (only if empty for metrica_game1)
INSERT INTO events (match_id, t, id, idx, period, minute, second, type, subtype, team, team_side, to_id,
                    player_name, x, y, end_x, end_y, end_t, duration)
WITH dir AS (
    SELECT period,
           avgIf(x01, side = 'home' AND id != '#B') > avgIf(x01, side = 'away' AND id != '#B') AS flip
    FROM metrica_raw
    GROUP BY period
)
SELECT
    'metrica_game1',
    e.`Start Time [s]`,
    if(e.`From` = '', '', concat('#P', replaceOne(e.`From`, 'Player', ''))),
    toUInt32(rowNumberInAllBlocks() + 1),
    e.`Period`,
    toUInt16(floor(e.`Start Time [s]` / 60)),
    toUInt8(toUInt32(e.`Start Time [s]`) % 60),
    e.`Type`,
    nullIf(e.`Subtype`, ''),
    lower(e.`Team`),
    lower(e.`Team`),
    if(e.`To` = '', '', concat('#P', replaceOne(e.`To`, 'Player', ''))),
    nullIf(e.`From`, ''),
    if(isFinite(e.`Start X`), greatest(0, least(105, if(d.flip, 1 - e.`Start X`, e.`Start X`) * 105)), NULL),
    if(isFinite(e.`Start Y`), greatest(0, least(68, if(d.flip, 1 - e.`Start Y`, e.`Start Y`) * 68)), NULL),
    if(isFinite(e.`End X`), greatest(0, least(105, if(d.flip, 1 - e.`End X`, e.`End X`) * 105)), NULL),
    if(isFinite(e.`End Y`), greatest(0, least(68, if(d.flip, 1 - e.`End Y`, e.`End Y`) * 68)), NULL),
    e.`End Time [s]`,
    e.`End Time [s]` - e.`Start Time [s]`
FROM url(
    'https://raw.githubusercontent.com/metrica-sports/sample-data/master/data/Sample_Game_1/Sample_Game_1_RawEventsData.csv',
    'CSVWithNames',
    '`Team` String, `Type` String, `Subtype` String, `Period` UInt8, `Start Frame` UInt32, `Start Time [s]` Float64,
     `End Frame` UInt32, `End Time [s]` Float64, `From` String, `To` String,
     `Start X` Float64, `Start Y` Float64, `End X` Float64, `End Y` Float64'
) AS e
INNER JOIN dir AS d ON e.`Period` = d.period
WHERE (SELECT count() FROM events WHERE match_id = 'metrica_game1') = 0;

-- Sanity checks (expect: ~5800 s span, 0 out-of-bounds rows, <= 11 players per team per tick)
-- SELECT min(t), max(t), count() FROM frames WHERE match_id = 'metrica_game1'
-- SELECT countIf(x < 0 OR x > 105 OR y < 0 OR y > 68) FROM frames WHERE match_id = 'metrica_game1'
-- SELECT max(c) FROM (SELECT t, team, count() c FROM frames WHERE match_id = 'metrica_game1' AND team != 'ball' GROUP BY t, team)
