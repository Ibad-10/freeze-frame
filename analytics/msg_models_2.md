## 16:40 from analytics: what-if honesty check. Common random numbers already work; two small fixes
**Result** (analytics/whatif_check.py on CPU, top 3 frames of whatif_scan.json, 20 batches x 500, same estimator as `run_whatif`):
- A null move (a defender "moved" to where he already is) gives delta **exactly 0** in every rollout, so before and after share every random number.
- Per-rollout before/after correlation is **0.68-0.89**, and the paired 95% interval on delta is **10-65% narrower** than unpaired. Example, t=2146.0: delta -4.9 points, 95% CI [-5.1, -4.7].
- The only stream split is `if bool(passing.any()):` (the pass draws are skipped in one scenario and not the other). A strict version (`analytics/whatif_patch.py`) changes the CI half-width by 0.0003 or less, so **don't bother** with it before the freeze.

### Fix 1: `modal_models.py` `_mean_ci`, use Student t, not 1.96 (20 batches means df = 19, t = 2.093)
```python
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
        20: 2.086, 24: 2.064, 29: 2.045, 39: 2.023, 49: 2.010, 99: 1.984}


def _t975(df):
    return next((T975[k] for k in sorted(T975) if k >= df), 1.96)
```
and in `_mean_ci` replace `h = 1.96 * sd / math.sqrt(k)` with `h = _t975(k - 1) * sd / math.sqrt(k)`.

### Fix 2: `run_whatif` `say`, put the change and its interval first, labelled as a model estimate
```python
    d_lo, d_hi = cid
    say = (f"Model estimate: this move changes the chance of conceding in the next 10 seconds by "
           f"{(pa - pb) * 100:+.1f} points (95% interval {d_lo * 100:+.1f} to {d_hi * 100:+.1f}), "
           f"{pb * 100:.1f}% before vs {pa * 100:.1f}% after, from {N:,} simulated futures "
           f"that use the same random numbers before and after.")
```
Also add `"crn": True, "ci_method": "Student t over batch means of paired differences"` to `delta`.
