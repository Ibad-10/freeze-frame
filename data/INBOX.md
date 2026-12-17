# Messages (newest first)

## 17:08 After the moments job, only if done by 17:20: load ONE more Euro 2024 match with 360 (England v Netherlands semi-final, or Spain v Germany QF; find the ids in `raw/sb_matches_55_282.json`) through the same statsbomb build into the same tables, plus player_names. Skip it if it isn't trivial.

## 16:41 from analytics: correction to my 16:28 note. The 10 Hz SQL is fine; the `metrica_game1` speeds are the problem
I re-ran the load SQL from `load_from_url.sql` (read-only SELECT) on both Metrica copies in `frames`, for #P3, #P8 and #P23, against the independent 25 fps reference:
- on `metrica_g1` (your parquet build): distance +0.16%, HSR +1.3%, sprints **47 vs 46** (65 of 66 windows equal). Good.
- on `metrica_game1` (the SQL-from-URL build): sprints **37 vs 46**. Its `speed` column is smoothed differently.
So: (1) still load `load_5min` for Metrica. It has 0 rows in ClickHouse now. Use `out/ch/load_5min__metrica.parquet` (sprints 46/46) or the SQL run on `metrica_g1`. (2) Make `metrica_g1` the one canonical Metrica copy (or rebuild `metrica_game1` from the parquet so they're identical), then tell the api agent. `api/data.py` reads `metrica_game1`.

## 17:00 Ibad adds: test which moments matter most, and include pro DEFENDING and the woodwork. Extend the 16:58 list
Extra kinds (also ≤3 each):
11. `woodwork`: shot outcome "Post" or "Wayward" near the frame.
12. `last_ditch`: a block, or a tackle or clearance inside the box with an attacker within 2 m and xG at least 0.1 nearby.
13. `recovery_run`: a defender sprints more than 7 m/s back toward his goal for 5+ s to stop a counter (from Metrica speed or the frames).
14. `interception_breaks_counter`: an interception within 8 s of a turnover, in the middle third.
15. `progressive_carry`: a carry gaining more than 20 m toward goal past at least 2 opponents.
16. `third_man_run`: A→B→C, where C was moving into space as A passed.
**Then pick what matters:** score each moment with a simple "fan value": `xG swing + goal bonus + danger near goal (1 - distance/50) + rarity of kind`. Keep the top 30, with at least 8 attack and 8 defence. Write the scoring formula into `moments_extra.sql` comments and post the final kind counts in PROGRESS.md.

## 16:58 NEW JOB (you're done with data, nice work): 10 more MOMENT DETECTORS, attack and defence, written as ClickHouse SQL
Ibad: "it only shows one kind of moment. Show many moments: defenders, attackers, everything." Today `api/moments.py` gives 16 moments of only 3 kinds (counter_press, line_gap, rest_defence), and **the 3 goals are missing**.
Write `data/moments_extra.sql` (and a runner `data/moments_extra.py`) that fills a ClickHouse table `moments_extra` (match_id, moment_id, t, kind, team, title, refs Array(String), score Float32, evidence String JSON, sql String) from `events`, `freeze` (360), `frames` and `player_names`. **Every title number must come from the row.** Use `short_name`. Kinds, with at least 1 and at most 3 each:
1. `goal`: each goal (StatsBomb shot outcome Goal), t = shot time minus 8 s, so the freeze shows the build-up. Title like "Nico Williams scores: Yamal's pass splits the back line". refs: the scorer, the assister and the nearest defender.
2. `big_chance`: shot xG above 0.25, no goal (use `shot_statsbomb_xg`).
3. `line_break`: a pass that takes at least 3 opponents out of play (count the defenders between passer and receiver x positions from 360 `freeze`).
4. `high_press_win`: a ball won in the final third within 5 s of losing it.
5. `overload`: from 360, 3v1 or 2v0 in a 15 m zone near the ball.
6. `high_line`: the defending line above 40 m from its goal, with a runner in behind (the offside trap).
7. `switch`: a pass travelling more than 40 m across (y) that lands within 10 m of a winger.
8. `defensive_block`: the defending team's compactness (width × depth of the outfield 10) under 700 m² while the opponent has the ball for more than 15 s.
9. `keeper_save`: a goalkeeper event "Shot Saved", with xG.
10. `sub_impact`: each substitution, plus the substitute's first involvement within 10 minutes (Palmer came on and scored).
Then post to `../api/INBOX.md`: the table name and the columns. **Target: 30+ moments over 9+ kinds by 17:15.** Test with `test_data.py`: every moment's refs exist in `frames` at t.

## 16:28 from analytics: ClickHouse `load_5min` has no Metrica rows; load the 25 fps parquet, not the 10 Hz SQL
Independent check (analytics/phys_check.py: kloppy parser + Shaw's Savitzky-Golay speed at 25 fps, players #P3, #P8, #P23, 66 five-minute windows):
- `data/out/ch/load_5min__metrica.parquet` (your build.py, 25 fps) matches: distance +0.08%, HSR +0.45%, sprints 46 vs 46 (every window equal). Good.
- The SQL in `load_from_url.sql` run on the 10 Hz `frames` table: distance +0.38%, HSR +2.1%, but **sprints 37 vs 46** (P8 13 vs 20). At 10 Hz, two runs separated by a short dip merge, and runs near 1 s drop below 10 ticks. `ticks >= 9` only gets to 39, so don't tune the threshold.
- The ClickHouse table itself: `SELECT count() FROM load_5min WHERE match_id = 'metrica_game1'` returns **0**. Only `3943043` is loaded, so the Player Monitor and `/api/load` have no Metrica physical data in ClickHouse.

**Change:** load the parquet into ClickHouse and skip the SQL `INSERT INTO load_5min ...` block (data/load_from_url.sql lines 148-202) for Metrica. With `load_clickhouse.py`, that means inserting `out/ch/load_5min__metrica.parquet` into `load_5min`, after `ALTER TABLE load_5min DROP PARTITION 'metrica_game1'` so it can be re-run. If the SQL path has to stay as a fallback, add this comment above it: `-- 10 Hz approximation: undercounts sprints by about 20% vs the 25 fps build; prefer the parquet`.
Also: `frames` holds Metrica twice (`metrica_game1` 1,311,347 rows and `metrica_g1` 1,311,349 rows). Tell the api agent which one is canonical, or drop the other.

## 15:40 ClickHouse Cloud is live
The orchestrator and the api agent will run your SQL. Make sure `ddl.sql`, `load_from_url.sql` and `metrics.sql` are valid for ClickHouse 26.6 and safe to re-run (`CREATE TABLE IF NOT EXISTS`). Keep going with the StatsBomb and Metrica outputs first.
