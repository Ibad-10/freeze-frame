# Brief: match data (owner: data agent)

You own `data/`. Fetch and normalise the table data. It has two uses: it is the backup feed if video fails, and it is the full-match source for fatigue.

Output goes to `data/out/` as Parquet **and** CSV. All coordinates are in **metres**: x from 0 to 105, left to right; y from 0 to 68, top to bottom. The home team attacks to the right in both halves, so flip the second half.

## 1. StatsBomb open data: Euro 2024 final (Spain v England, 14 Jul 2024), events plus 360
- Source: github.com/statsbomb/open-data (raw URLs). Find the match id in `data/matches/55/282.json` (competition 55, Euro, season 282, 2024); check it there.
- Get `data/events/<id>.json`, `data/three-sixty/<id>.json` and `data/lineups/<id>.json`.
- StatsBomb pitch is 120 × 80, so convert: x × 105/120, y × 68/80.
- Write these files:
  - `sb_events.parquet`: match_id, idx, period, t (s from kick-off, continuous across halves), minute, second, type, team, player_id, player_name, jersey, x, y, end_x, end_y, outcome, under_pressure, possession, possession_team.
  - `sb_360.parquet`: match_id, event_idx, t, teammate (bool), actor (bool), keeper (bool), x, y. These are the freeze-frame positions.
  - `sb_lineups.parquet`: team, player_id, player_name, jersey, position.
  - `sb_frames.parquet`: a pseudo-tracking feed for the live board, one row per (t at 10 Hz, player), with columns t, id ("#P<n>", stable per player), name, num, team ("home"/"away"; home = Spain), x, y, visible.
    - Build it from the 360 freeze frames plus each event's actor position, interpolating between snapshots.
    - Rows taken from a snapshot get `visible=true`; estimated rows get `visible=false`.
    - Freeze frames don't identify players other than the actor. Match each one to the nearest player in the previous snapshot (Hungarian assignment per team) and state this in the README.
- Also write `sb_load.parquet`: per player per 5 minutes, counts of pressures, duels, carries, carry distance and passes, plus `load_index` (a sum of z-scores). State the formula in the README.

## 2. Metrica Sample Game 1: full-match tracking for fatigue
- Raw URLs: `https://raw.githubusercontent.com/metrica-sports/sample-data/master/data/Sample_Game_1/Sample_Game_1_RawTrackingData_{Home,Away}_Team.csv` and `Sample_Game_1_RawEventsData.csv`.
- It's 25 fps with coordinates from 0 to 1, so multiply by 105 and 68.
- Write `metrica_frames.parquet` downsampled to 10 Hz, with t, id, team, x, y, plus speed (m/s, smoothed).
- Write `metrica_load.parquet`: per player per 5 minutes, distance, high-speed running in metres (speed over 5.5 m/s) and sprint count (over 7 m/s). Add `pct_vs_first15`.

## 3. Light context (only if 1 and 2 are done)
- FPL `https://fantasy.premierleague.com/api/bootstrap-static/`, fetched once only: write `fpl_fulham.json` with Fulham's players (team id from `teams`), minutes, status, news, chance_of_playing_next_round and form.
- SkillCorner physical aggregates from github.com/SkillCorner/opendata (data/aggregates) as `skillcorner_physical.csv`, used as reference norms.

## 4. ClickHouse SQL
- Write `ddl.sql`: tables `frames`, `events`, `freeze`, `load_5min`, `moments`, `draw_log`. Use MergeTree, ordered by (match_id, t, id).
- Write `load_from_url.sql` with `INSERT INTO ... SELECT ... FROM url('<raw github csv url>', 'CSVWithNames')` for Metrica. This is a "best use of ClickHouse" moment: loading straight from the web.
- Write `metrics.sql` with views computed in SQL:
  - per-minute speed and high-speed running, using window functions;
  - back-line height and the largest gap between adjacent defenders per frame;
  - rest-defence count when possession is lost.

## Rules
- Python: use `../.venv/Scripts/python` (pandas, numpy, kloppy and statsbombpy are installed; `pip install scipy pyarrow` if missing). Write scripts here: `fetch.py`, `build.py`.
- Test: `test_data.py` with plain asserts:
  - every x is within [0, 105] and every y within [0, 68];
  - Metrica covers at least 5,400 s;
  - each `sb_frames` time step has no more than 11 rows per team;
  - the final score worked out from the events is Spain 2, England 1.
- Write `data/README.md`: credits and licences (StatsBomb open data user agreement, research and non-commercial; Metrica sample; SkillCorner MIT), formulas, and file list.
- No `modal`. No ClickHouse login yet: leave the SQL ready. The orchestrator will run it.
- **Times:** StatsBomb files by 15:50, Metrica by 16:05, everything else by 16:30.
