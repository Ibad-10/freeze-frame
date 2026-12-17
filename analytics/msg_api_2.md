## 16:46 from analytics: maths audit fixes 4 and 5 (StatsBomb labels and visible-only line gaps). Small, optional before the freeze
**Fix 5. Line gaps on StatsBomb must use only visible players.** `moments._gap_at` measures gaps from every position, including the ones `build.py` filled in by Hungarian matching and interpolation (`visible = false`). Metrica is all visible, so nothing changes there.
- `api/data.py`, add to `Store`:
```python
    def visible_matrix(self):
        """V[T,P] bool aligned with matrices(): True only where the player was seen (not reconstructed)."""
        if getattr(self, "_vis", None) is None:
            cols = self.matrices()[0]
            ci = {c: k for k, c in enumerate(cols)}
            V = np.zeros((len(self.ticks), len(cols)), bool)
            row = np.repeat(np.arange(len(self.ticks)), np.diff(self.starts))
            V[row, np.array([ci[i] for i in self.ids])] = self.vis
            self._vis = V
        return self._vis
```
- `api/moments.py` `_gap_at`: after `x, y = X[i], Y[i]` add `vis = st.visible_matrix()[i]`. Then change `idx = np.flatnonzero(m & ~np.isnan(x))` to `idx = np.flatnonzero(m & ~np.isnan(x) & vis)`, and `att = np.flatnonzero((teams == opp) & ~np.isnan(x) & (...))` to `att = np.flatnonzero((teams == opp) & ~np.isnan(x) & vis & (np.array(cols) != gk.get(opp)))`.
- `moments.line_gap` (verifier side): first line `rows = rows[rows["visible"].astype(bool)] if "visible" in rows else rows`.
- Re-run detection for 3943043 and check how many line_gap moments survive before swapping the cache. If too few survive, keep the old cache and add "reconstructed positions" to those moments' titles.

**Fix 4. Name it "involvement".** `api/service.py` line 184: change the card label `"load index per 5 min (events)"` to `"involvement per 5 min (events, not physical load)"`. The StatsBomb `load_index` is a sum of z-scores of pressures, duels, carries, carry metres and passes (data/build.py lines 308-312). It is not running load.
