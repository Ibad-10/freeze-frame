## 16:47 from analytics: correction to my 16:28 note. The 10 Hz SQL is fine; the `metrica_game1` speeds are the problem
I re-ran the load SQL from `load_from_url.sql` (read-only SELECT) on both Metrica copies in `frames`, for #P3, #P8 and #P23, against the independent 25 fps reference:
- on `metrica_g1` (your parquet build): distance +0.16%, HSR +1.3%, sprints **47 vs 46** (65 of 66 windows equal). Good.
- on `metrica_game1` (the SQL-from-URL build): sprints **37 vs 46**. Its `speed` column is smoothed differently.
So: (1) still load `load_5min` for Metrica. It has 0 rows in ClickHouse now. Use `out/ch/load_5min__metrica.parquet` (sprints 46/46) or the SQL run on `metrica_g1`. (2) Make `metrica_g1` the one canonical Metrica copy (or rebuild `metrica_game1` from the parquet so they're identical), then tell the api agent. `api/data.py` reads `metrica_game1`.
