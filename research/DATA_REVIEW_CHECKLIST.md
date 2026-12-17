# Checklist for reviewing the organisers' ClickHouse data (about 10 minutes, read-only)

Run these as soon as we have credentials. Every query only reads.

## 1. What is there
```sql
SHOW DATABASES;
SELECT database, name, engine, total_rows, formatReadableSize(total_bytes) AS size
FROM system.tables WHERE database NOT IN ('system','INFORMATION_SCHEMA','information_schema')
ORDER BY total_rows DESC;
SELECT table, name, type FROM system.columns WHERE database = '<db>' ORDER BY table, position;
```

## 2. Classify each table
- **Tracking:** has x and y, a frame or timestamp, and a player or track ID, with a very large row count. That puts us on branch B (2D board), or branch A if video also exists.
- **Events:** has type, team, player, minute or timestamp (shots, passes, subs). That puts us on branch C.
- **Physical / fitness:** distance, high-speed running, sprints per player per match. This feeds the fatigue card directly.
- **Live-ish:** check whether a table keeps growing: `SELECT max(<ts>) FROM t` twice, 30 s apart. If it does, it's a real live feed.

## 3. Sanity checks for tracking tables
```sql
SELECT min(x), max(x), min(y), max(y) FROM <t>;               -- metres (0-105) or normalised (0-1)? Is the origin at the centre?
SELECT count(DISTINCT <match_id>), count(DISTINCT <player_id>) FROM <t>;
SELECT <match_id>, (max(<ts>) - min(<ts>)) AS duration FROM <t> GROUP BY 1;  -- full match?
SELECT count() / (max(<ts>) - min(<ts>)) FROM <t> WHERE <player_id> = <one>; -- frames per second
```
- Note the frame rate, the units, the direction of play, and whether the ball is included.
- Note whether there are real player names (Fulham?). Real names make it feel much more like matchday, and change how we word anything about fatigue.

## 4. Decisions it unlocks
| Finding | Decision |
|---|---|
| x/y at 10 Hz or more, full match | Branch B. Metrica becomes backup only |
| Real Fulham or PL players and matches | Use real names in the pundit lines; the fatigue wording stays "load" |
| Video files or URLs | Add N1 (video analysis on Modal GPU) to Must have; see `VIDEO_PIPELINE.md` |
| Events only | Branch C: zone board plus Monte Carlo. Never invent coordinates |
| A table that keeps growing | Truly live. Build around it |

## 5. Write access?
- `SELECT * FROM system.grants WHERE user_name = currentUser()`
- If we're read-only: keep our own tables (`moments`, `draw_log`, metrics) in our own ClickHouse Cloud trial, and join with theirs in the app.
