-- Moment Machine: metrics computed in ClickHouse SQL. Run after ddl.sql and the loaders. Safe to re-run.
-- Pitch metres: x 0..105 (home attacks right / defends x = 0), y 0..68. Frames are 10 Hz, so one row = 0.1 s.

-- 1) Per player per minute: distance, high-speed running (> 5.5 m/s), speed, with window functions:
--    5-minute rolling averages, % change vs the player's own first 15 minutes, and rank within the minute.
--    Needs measured speed, so it covers tracking sources (Metrica, video), not StatsBomb pseudo-tracking.
CREATE OR REPLACE VIEW v_player_minute AS
SELECT
    *,
    round((distance_m / minutes_on) / nullIf(base_dist_per_min, 0) * 100 - 100, 1) AS pct_vs_first15,
    round((hsr_m / minutes_on) / nullIf(base_hsr_per_min, 0) * 100 - 100, 1)       AS hsr_pct_vs_first15
FROM
(
    SELECT
        *,
        round(avg(distance_m) OVER w5, 1) AS distance_m_roll5,
        round(avg(hsr_m) OVER w5, 1)      AS hsr_m_roll5,
        sumIf(distance_m, minute < 15) OVER p / nullIf(sumIf(minutes_on, minute < 15) OVER p, 0) AS base_dist_per_min,
        sumIf(hsr_m, minute < 15) OVER p / nullIf(sumIf(minutes_on, minute < 15) OVER p, 0)      AS base_hsr_per_min,
        rank() OVER (PARTITION BY match_id, minute ORDER BY hsr_m DESC) AS hsr_rank_in_minute
    FROM
    (
        SELECT
            match_id, id, name, team,
            toUInt16(intDiv(toUInt32(t), 60)) AS minute,
            count() / 600                      AS minutes_on,
            round(sum(speed * 0.1), 1)         AS distance_m,
            round(sumIf(speed * 0.1, speed > 5.5), 1) AS hsr_m,
            round(avg(speed), 2)               AS avg_speed,
            round(max(speed), 2)               AS max_speed
        FROM frames
        WHERE team IN ('home', 'away') AND speed IS NOT NULL
        GROUP BY match_id, id, name, team, minute
    )
    WINDOW
        p  AS (PARTITION BY match_id, id),
        w5 AS (PARTITION BY match_id, id ORDER BY minute ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)
);

-- 2) Back line per frame and team. The deepest player is taken as the goalkeeper, the next four deepest are the
--    back line. line_height_m = mean distance of the back four from their own goal line. Gaps are the distances
--    between neighbouring defenders ordered across the pitch (top to bottom), max_gap_m is the largest, between
--    gap_a_id and gap_b_id. back4_visible = how many of the four were seen (not estimated).
CREATE OR REPLACE VIEW v_backline AS
SELECT
    match_id, t, team,
    arraySort(p -> tupleElement(p, 1),
              groupArray((if(team = 'home', x, 105 - x), y, x, id, visible))) AS by_depth,
    tupleElement(by_depth[1], 4)                                  AS gk_id,
    arraySort(p -> tupleElement(p, 2), arraySlice(by_depth, 2, 4)) AS b,
    arrayMap(p -> tupleElement(p, 4), b)                          AS back4_ids,
    round(arrayAvg(arrayMap(p -> tupleElement(p, 1), b)), 2)      AS line_height_m,
    round(arrayAvg(arrayMap(p -> tupleElement(p, 3), b)), 2)      AS line_x,
    arrayMap(i -> hypot(tupleElement(b[i + 1], 3) - tupleElement(b[i], 3),
                        tupleElement(b[i + 1], 2) - tupleElement(b[i], 2)), range(1, length(b))) AS gaps,
    round(arrayMax(gaps), 2)                                      AS max_gap_m,
    indexOf(gaps, arrayMax(gaps))                                 AS gap_i,
    tupleElement(b[gap_i], 4)                                     AS gap_a_id,
    tupleElement(b[gap_i + 1], 4)                                 AS gap_b_id,
    arrayCount(p -> tupleElement(p, 5), b)                        AS back4_visible
FROM frames
WHERE team IN ('home', 'away')
GROUP BY match_id, t, team
HAVING count() >= 5;

-- Fast path for the api / verifier: both teams' back lines at one tick.
-- SELECT * FROM team_shape_at(mid = 'metrica_game1', t = 630.0)
CREATE OR REPLACE VIEW team_shape_at AS
SELECT match_id, t, team, gk_id, back4_ids, line_height_m, line_x, gaps, max_gap_m, gap_a_id, gap_b_id, back4_visible
FROM v_backline
WHERE match_id = {mid:String} AND t = {t:Float64};

-- 3) Possession losses. StatsBomb: possession_side changes between consecutive located events (the new
--    possession's first event gives the ball position). Metrica: 'BALL LOST' events.
CREATE OR REPLACE VIEW v_possession_loss AS
SELECT match_id, t, idx, prev_side AS losing_side, possession_side AS winning_side, type, id AS event_id_player,
       x AS ball_x, y AS ball_y
FROM
(
    SELECT match_id, t, idx, type, id, x, y, possession_side,
           lagInFrame(possession_side, 1, '') OVER (PARTITION BY match_id ORDER BY t, idx
                                                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS prev_side
    FROM events
    WHERE possession_side != '' AND x IS NOT NULL
)
WHERE prev_side != '' AND possession_side != prev_side
UNION ALL
SELECT match_id, t, idx, team_side, if(team_side = 'home', 'away', 'home'), type, id, x, y
FROM events
WHERE type = 'BALL LOST' AND x IS NOT NULL;

-- Rest defence at the moment possession is lost. Zone = between the ball and the losing team's goal, capped at
-- the halfway line (so a loss deep in the opponent's half still counts only the losing team's own half).
-- rest_defenders = losing team's outfield players in the zone (goalkeeper = their deepest player, excluded),
-- attackers_goal_side = winning team's players in the zone. Label like "3 v 2".
CREATE OR REPLACE VIEW v_rest_defence AS
SELECT
    l.match_id AS match_id, l.t AS t, l.idx AS idx, l.losing_side AS losing_side, l.ball_x AS ball_x,
    l.ball_y AS ball_y,
    argMinIf(f.id, if(l.losing_side = 'home', f.x, 105 - f.x), f.team = l.losing_side) AS gk_id,
    greatest(toInt64(countIf(f.team = l.losing_side
                             AND if(l.losing_side = 'home', f.x, 105 - f.x) < l.zone_depth)) - 1, 0) AS rest_defenders,
    countIf(f.team = l.winning_side AND if(l.losing_side = 'home', f.x, 105 - f.x) < l.zone_depth)  AS attackers_goal_side,
    arrayFilter(i -> i != gk_id, groupArrayIf(f.id, f.team = l.losing_side
                AND if(l.losing_side = 'home', f.x, 105 - f.x) < l.zone_depth))                    AS rest_ids,
    groupArrayIf(f.id, f.team = l.winning_side AND if(l.losing_side = 'home', f.x, 105 - f.x) < l.zone_depth) AS attacker_ids,
    countIf(f.team = l.losing_side AND NOT f.visible)                                             AS losing_estimated,
    concat(toString(rest_defenders), ' v ', toString(attackers_goal_side))                        AS label
FROM frames AS f
INNER JOIN
(
    SELECT *, round(t * 10) / 10 AS tick, if(losing_side = 'home', ball_x, 105 - ball_x) AS ball_depth,
           least(ball_depth, 52.5) AS zone_depth
    FROM v_possession_loss
) AS l ON f.match_id = l.match_id AND f.t = l.tick
WHERE f.team IN ('home', 'away')
GROUP BY l.match_id, l.t, l.idx, l.losing_side, l.winning_side, l.ball_x, l.ball_y, l.ball_depth, l.zone_depth;
