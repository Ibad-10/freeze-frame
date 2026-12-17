# Brief: analytics validation (owner: analytics agent, Opus)

The judges will ask "how is that calculated?". Your job is to make every number defensible, and to prove it with references and tests. Read `../research/MATHS_AUDIT.md` first: it lists what's correct and the seven fixes.

You own only `analytics/`. You never edit other agents' files. When their code needs changing, write the exact change (file, function, new code) into their INBOX (`../models/INBOX.md`, `../api/INBOX.md`, `../data/INBOX.md`, `../web/INBOX.md`), newest at the top.

## Tasks, in order
1. **Pitch control cross-check (by 16:55).**
   - Run Shaw's reference (`LaurieOnTracking` `Metrica_PitchControl.py`, cloned into `analytics/ref/`) and our `../models/pc_core.py` `control_at` on the same 20 Metrica frames.
   - Report the mean absolute difference per grid cell. The target is under 0.05.
   - Add the GK lambda ×3 as a patch for models.
2. **xG fit (by 17:05).**
   - Fit a logistic xG on StatsBomb open data shots (statsbombpy, free competitions, open play) with distance, angle, header and body part.
   - Write `analytics/xg_coef.json` with AUC and Brier scores, and compare against `shot_statsbomb_xg`.
   - Send models the new coefficients for `xg()`.
3. **What-if honesty (by 17:10).**
   - Check that `/whatif` uses the same random numbers for before and after.
   - Write the patch to report `delta` with a 95% interval across batches.
4. **Physical metrics cross-check.** Compute distance, HSR and sprints for 3 Metrica players with kloppy or floodlight independently, and compare with `load_5min` in ClickHouse (use `../.venv`, read-only user env vars `CLICKHOUSE_READONLY_USER` / `_PASSWORD` via `os.environ`, which the orchestrator exports).
5. Write `analytics/METHODS.md`: one short paragraph per metric with its formula, threshold, reference and validation result. The README and the Why drawer will link to it. Write it for a smart football fan.

Tests: `analytics/test_validation.py` (pytest) must run green. Post results in PROGRESS.md with numbers.
