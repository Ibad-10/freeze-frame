# data/: match data for Moment Machine

Two open sources, normalised to one pitch frame and written to `out/` as Parquet and CSV, plus ClickHouse SQL.

- StatsBomb open data, Euro 2024 final, Spain 2-1 England (14 Jul 2024, match id 3943043, competition 55, season 282). Events, 360 freeze frames and lineups. This is the backup feed if video fails.
- Metrica Sports Sample Game 1. Full-match 25 fps tracking of two anonymised teams. This is the source for fatigue and load.

## Pitch frame (every file)

- Metres. x runs 0 to 105, left to right. y runs 0 to 68, top to bottom.
- The home team attacks to the right in both halves. Spain is home in the StatsBomb match.
- `t` is seconds from kick-off and keeps counting through the second half. The second half starts at t = 2822.7 s for StatsBomb and 2850.8 s for Metrica.
- Player ids are `#P<n>`, stable for the whole match. The ball is `#B`.

### Conversions

- **StatsBomb** uses a 120 × 80 pitch with each event stored from the acting team's view (that team attacks to the right). Home events are kept as they are. Away events and their freeze frames are rotated (x → 120 − x, y → 80 − y). Then x × 105/120 and y × 68/80. Because StatsBomb stores every event from the acting team's own view, this also covers the second half.
- **Metrica** coordinates run 0 to 1, with the origin top left. They are scaled by 105 and 68. Teams change ends at half time, so for each period the code compares the mean x of the two teams. If home is on the right, that period is rotated (x → 105 − x, y → 68 − y). Period 1 needs no rotation and period 2 does.

## Files in `out/`

| File | Rows | Columns / notes |
|---|---|---|
| `sb_events` | 3,304 | match_id, idx, event_id, period, t, minute, second, type, team, team_side, player_id, player_name, jersey, pid (`#P<n>`), x, y, end_x, end_y, outcome, under_pressure, possession, possession_team, possession_side, duration, xg. A pass with no outcome is labelled `Complete`. |
| `sb_360` | 47,480 | match_id, event_idx, t, team (home/away), teammate, actor, keeper, x, y, id. `id` is the pseudo id from the matching below. `''` means unmatched. Actor and keeper ids are reliable; the others are estimates. |
| `sb_lineups` | 50 | team, team_side, player_id, id, player_name, jersey, position (first position played). Includes unused substitutes, whose id is empty. |
| `sb_frames` | 1,268,168 | Pseudo-tracking at 10 Hz: match_id, t, period, id, name, num, team (home/away), x, y, visible. Up to 11 rows per team per tick. |
| `sb_ball` | 57,644 | Ball at 10 Hz from on-ball event locations: match_id, t, id (`#B`), x, y, visible. |
| `sb_load` | 447 | Per player per 5 min: match_id, id, name, t_start, num, team, minutes_on, pressures, duels, carries, carry_m, passes, load_index. |
| `sb_match.json` | | Title, score, period offsets, player list with on/off times. |
| `metrica_frames` | 1,276,044 | 10 Hz: match_id (`metrica_game1`), t, period, id, name, num, team, x, y, speed (m/s, smoothed). |
| `metrica_ball` | 35,303 | 10 Hz ball, only when it is tracked: match_id, t, period, id, x, y, speed. |
| `metrica_load` | 446 | Per player per 5 min: match_id, id, name, num, team, period, t_start, minute_start, minutes_on, distance_m, hsr_m, sprints, pct_vs_first15, hsr_pct_vs_first15. |
| `metrica_events` | 1,745 | Metrica events in the same frame, with `id` / `to_id` as `#P<n>`. |
| `metrica_match.json` | | Duration, which periods were rotated, player list. |
| `fpl_fulham.json` | 30 | FPL bootstrap-static, fetched once: Fulham players (team id 10) with minutes, status, news, chance_of_playing_next_round, form, starts. Context only. |
| `skillcorner_physical.csv` | 406 | SkillCorner open physical aggregates (A-League 2024/25, the only physical file in the repo). Reference norms only, for example metres per minute and HSR by position group. |
| `moment_candidates.json` | | Built by `moment_candidates.py`, as input for a curated moment list. It holds every shot (with xG), the biggest back-line gap in each 5-minute window (sampled at 1 Hz, only while the ball is in the defending team's half) and possession losses where the losing team is level or outnumbered in its own half. It uses the same definitions as `v_backline` / `v_rest_defence`. The "back four" is simply the four deepest outfielders, so a wide full-back can create a large gap. |
| `reference_checks.json` | | Expected values from pandas for checking the SQL views (see ClickHouse below). |
| `ch/<table>__<source>.parquet` | | The same data with exactly the columns of `ddl.sql`, ready to insert into ClickHouse. |

Raw downloads are cached in `raw/`.

## Methods and formulas

### StatsBomb pseudo-tracking (`sb_frames`)

StatsBomb has no tracking, so `sb_frames` is an estimate built from snapshots. It works like this:

1. **Snapshots.** Every event with a player and a location gives that player's position at the event time. Every 360 freeze frame gives the positions of the players inside the camera's view at that event.
2. **Identity.** Freeze frames name only the actor; the keeper is flagged. The keeper point goes to that team's goalkeeper, but only if it lies within 40 m of his own goal line. Every other point is matched to an on-pitch player of the same team by **Hungarian assignment** (`scipy.optimize.linear_sum_assignment`). Each team is matched separately. The cost is the distance from the point to the player's last known position. Matching runs twice: the second pass first shifts every prediction by the median displacement of the first pass, which handles the whole block moving up or down. A match is rejected if it would mean running faster than 9 m/s since the player was last placed (allowing 5 m of slack).
3. **Interpolation.** For each player, positions on the 10 Hz grid are linearly interpolated between his snapshots. They are held flat before his first and after his last snapshot. A tick within 0.05 s of a snapshot takes the snapshot position and gets `visible = true`. All other ticks have `visible = false`. Only about 2.5% of rows are `visible = true`, so draw the rest faded.
4. **Who is on the pitch** comes from the Starting XI and Substitution events. That is why a tick never has more than 11 players per team.
5. Before a player's first snapshot, he is seeded at a rough spot for his StatsBomb position in his own half. That seed is an estimate, and those rows are `visible = false`.

`sb_frames` has no speed column on purpose, since speeds computed from interpolated positions would be made up. Use Metrica for anything about speed.

### `sb_load`: event load index

For each player and each 5-minute window of `t` (0–300 s, 300–600 s, ...) the file counts:
`pressures` (Pressure events), `duels` (Duel + 50/50), `carries`, `carry_m` (summed straight-line carry length in metres) and `passes`.

```
z_c        = (c − mean(c)) / sd(c)       for c in {pressures, duels, carries, carry_m, passes}
                                        mean and population sd over all player × window rows of the match
load_index = z_pressures + z_duels + z_carries + z_carry_m + z_passes
```

Rows exist only for windows in which the player was on the pitch, and `minutes_on` gives how much of the window that was. The figures are raw counts, so a part window scores lower. This is an on-ball workload proxy and **not** a physical or injury measure.

### Metrica speed and load (`metrica_frames`, `metrica_load`)

- **Speed.** Speed is computed at the full 25 fps: finite-difference velocity (`numpy.gradient`). Any sample above 12 m/s is dropped as a tracking glitch. Then a centred 7-frame moving average (0.28 s) on vx and vy, separately for each period. speed = √(vx² + vy²).
- **10 Hz.** For each 0.1 s tick, the nearest 25 fps frame is kept.
- **Distance** = Σ speed × 0.04 s over the 25 fps samples.
- **HSR** (high-speed running) = distance covered while speed > 5.5 m/s.
- **Sprint** = an unbroken run of frames above 7 m/s lasting at least 1 s. It is counted in the window where it starts.
- **Windows** are 5 minutes counted from the start of each period. `minute_start` = (period − 1) × 45 + 5 × w. Windows with less than 0.5 min of tracking are dropped.
- **pct_vs_first15** = (distance per minute in this window ÷ distance per minute over the player's first 15 minutes − 1) × 100. `hsr_pct_vs_first15` is the same calculation for HSR. Per-minute rates are used so that part windows are not penalised. Players who come on as substitutes have no first-15 baseline, so their value is empty.
- One tick where the source shows both the outgoing and incoming substitute is cleaned by dropping the outgoing player.

Sanity check: full-match outfield players cover 9.6–11.3 km and goalkeepers 3.7–4.9 km.

## ClickHouse

| File | What it does |
|---|---|
| `ddl.sql` | Tables `frames`, `events`, `freeze`, `load_5min`, `moments`, `draw_log`. All MergeTree, `PARTITION BY match_id`, `ORDER BY (match_id, t, id)`, `CREATE TABLE IF NOT EXISTS`. |
| `load_from_url.sql` | Loads Metrica **straight from GitHub** with `url()` into the staging table `metrica_raw`, which is re-filled on every run. The tracking CSVs have three header rows, so they are read as `CSV` with `input_format_csv_skip_first_lines = 3` and a typed structure. The events CSV is read as `CSVWithNames`. Wide rows become long rows with `ARRAY JOIN`, the half-time rotation is worked out in SQL from mean team x, and speed comes from `lagInFrame`/`leadInFrame` (a 6-frame central difference). `frames` and `events` for `metrica_game1` are filled from staging **only if ClickHouse has no rows for that match yet**, so the file never duplicates or overwrites a Parquet load. It also drops the obsolete id `metrica_g1`. |
| `load_5min_sql_fallback.sql` | Fallback only: Metrica `load_5min` computed in SQL from the 10 Hz frames. An independent check found it undercounts sprints by about 20% against the 25 fps build (37 vs 46), so the canonical Metrica `load_5min` is `out/ch/load_5min__metrica.parquet`. Inserts only when no rows exist. |
| `metrics.sql` | Views: `v_player_minute` (distance, HSR, speed per player per minute, 5-min rolling averages, % vs own first 15 min, rank in the minute); `v_backline` (per frame and team: GK = deepest player, back four = next four, line height, gaps between neighbouring defenders, `max_gap_m` with the two player ids); `team_shape_at(mid, t)` (parameterised fast path); `v_possession_loss`; `v_rest_defence` (when the ball is lost, the zone is the area between the ball and the losing team's goal, capped at the halfway line. It counts the losing team's outfield players in that zone against the opponents in it, e.g. "3 v 2", with ids). |
| `load_clickhouse.py` | Creates the tables, inserts `out/ch/*.parquet` (StatsBomb and the Python-built Metrica), then creates the views. Connection comes from environment variables `CLICKHOUSE_HOST`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_PORT`. Flags: `--url` takes Metrica frames/events from GitHub instead (load_5min still comes from the Parquet), `--only <stems>` inserts only those files, `--metrics-only` only creates the views, and `--dry-run` connects to nothing. |

The SQL was syntax-checked with sqlglot's ClickHouse dialect but has not yet been run against a server, because no ClickHouse login was available to this lane. `reference_checks.py` computes the back-line and rest-defence definitions in pandas for sample ticks and writes `out/reference_checks.json`. Once the SQL runs, compare its output with those values, e.g. `SELECT * FROM team_shape_at(mid = 'metrica_game1', t = 630.0)` should give a home `max_gap_m` of 11.23 between #P6 and #P2. The SQL and Python versions of Metrica speed differ slightly: SQL uses a 6-frame difference, Python a 7-frame moving average.

## How to rebuild

```
python fetch.py                 # StatsBomb + Metrica raw files into raw/
python fetch.py context         # FPL (once) + SkillCorner
python build.py statsbomb metrica ch context
python test_data.py             # bounds, Metrica >= 5400 s, <= 11 per team per tick, Spain 2 England 1, orientation
```

## Credits and licences

- **StatsBomb open data** (github.com/statsbomb/open-data). Used under the StatsBomb Public Data User Agreement for research and non-commercial use. Credit StatsBomb as the data source wherever the data is shown.
- **Metrica Sports sample data** (github.com/metrica-sports/sample-data). Anonymised sample tracking and event data published by Metrica Sports. Credit Metrica Sports.
- **SkillCorner open data** (github.com/SkillCorner/opendata). MIT licence.
- **Fantasy Premier League** public API (bootstrap-static). Fetched once, used for context only.

No club or league logos are included. The pseudo-tracking and all load numbers are computed from the data above. Nothing in this folder predicts injuries; the load figures describe workload only.
