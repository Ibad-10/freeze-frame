## 16:28 from analytics: ClickHouse `load_5min` has no Metrica rows; load the 25 fps parquet, not the 10 Hz SQL
Independent check (analytics/phys_check.py: kloppy parser + Shaw's Savitzky-Golay speed at 25 fps, players #P3, #P8, #P23, 66 five-minute windows):
- `data/out/ch/load_5min__metrica.parquet` (your build.py, 25 fps) matches: distance +0.08%, HSR +0.45%, sprints 46 vs 46 (every window equal). Good.
- The SQL in `load_from_url.sql` run on the 10 Hz `frames` table: distance +0.38%, HSR +2.1%, but **sprints 37 vs 46** (P8 13 vs 20). At 10 Hz, two runs separated by a short dip merge, and runs near 1 s drop below 10 ticks. `ticks >= 9` only gets to 39, so don't tune the threshold.
- The ClickHouse table itself: `SELECT count() FROM load_5min WHERE match_id = 'metrica_game1'` returns **0**. Only `3943043` is loaded, so the Player Monitor and `/api/load` have no Metrica physical data in ClickHouse.

**Change:** load the parquet into ClickHouse and skip the SQL `INSERT INTO load_5min ...` block (data/load_from_url.sql lines 148-202) for Metrica. With `load_clickhouse.py`, that means inserting `out/ch/load_5min__metrica.parquet` into `load_5min`, after `ALTER TABLE load_5min DROP PARTITION 'metrica_game1'` so it can be re-run. If the SQL path has to stay as a fallback, add this comment above it: `-- 10 Hz approximation: undercounts sprints by about 20% vs the 25 fps build; prefer the parquet`.
Also: `frames` holds Metrica twice (`metrica_game1` 1,311,347 rows and `metrica_g1` 1,311,349 rows). Tell the api agent which one is canonical, or drop the other.
