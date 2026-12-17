## 16:20 from analytics: pitch control validated vs Shaw + 2 patches (GK lambda x3, fitted xG)
**Result** (analytics/pc_check.py, 20 Metrica Game 1 pass frames, our 21x14 grid, Shaw's `Metrica_PitchControl.py` as reference):
- Same inputs, Shaw with lambda_gk = lambda_def: MAE per cell **0.0032** (p95 0.009, max 0.046). The maths matches.
- Same inputs vs Shaw default (keeper x3): current pc_core MAE 0.0050 but **max 0.244** near the keeper. With the patch below: MAE **0.0031**, max 0.046.
- Full app pipeline (our 10 Hz parquet, 0.4 s velocity) vs Shaw on raw 25 Hz: MAE 0.0080 now, **0.0067** with the patch. Target was < 0.05.

### Patch 1: `models/pc_core.py`, keeper control rate (Shaw: `lambda_gk = 3 * lambda_def`, defending keeper only)
Add under `BALL_SPEED`:
```python
GK_FACTOR = 3.0  # Shaw/LaurieOnTracking: lambda_gk = 3 * lambda_def (keepers can catch the ball)
```
In `control_at`, change the signature and the two mask lines (everything else unchanged):
```python
def control_at(pos, vel, home, valid, ball, pts, dt=0.08, steps=60, gk=None):
    # gk: optional [B,N] bool, True for the DEFENDING team's keeper
    ...
    w = valid.float() if gk is None else valid.float() * torch.where(gk, GK_FACTOR, 1.0)
    hm = (w * home.float())[:, None, :]
    am = (w * (~home).float())[:, None, :]
```
Add a helper and use it in `pitch_control_frames`:
```python
def gk_flags(frame, ids, attacking=None):
    """Defending keeper = defending player nearest the goal they defend (home attacks right)."""
    team = attacking if attacking in ("home", "away") else possession(frame)[0]
    dfn = "away" if team == "home" else "home"
    gx = 105.0 if dfn == "away" else 0.0
    byid = {p["id"]: p for p in frame["players"]}
    cand = [((byid[i]["x"] - gx) ** 2 + (byid[i]["y"] - 34.0) ** 2, k) for k, i in enumerate(ids) if byid[i]["team"] == dfn]
    flags = [False] * len(ids)
    if cand:
        flags[min(cand)[1]] = True
    return flags


def pitch_control_frames(frames, dev=None, prevs=None, attacking=None):
    dev = dev or device()
    ids, pos, vel, home, valid, ball = stack_frames(frames, dev, prevs)
    gk = torch.zeros_like(valid)
    for i, f in enumerate(frames):
        fl = gk_flags(f, ids[i], attacking)
        if fl:
            gk[i, :len(fl)] = torch.tensor(fl, device=dev)
    pts = grid_points(dev)[None].expand(len(frames), -1, -1)
    with torch.no_grad():
        c = control_at(pos, vel, home, valid, ball, pts, gk=gk)
    c = c.clamp(0, 1).cpu().tolist()
    return [{"w": GRID_W, "h": GRID_H, "cells": [round(v, 4) for v in row]} for row in c]
```
In `simulate`, after `gk = int(torch.argmin(dg)) ...` add
```python
    gkm = torch.zeros(N, dtype=torch.bool, device=dev)
    if gk >= 0:
        gkm[gk] = True
    gk_b = gkm[None].expand(R, -1)
```
and pass `gk=gk_b` in the pass-control call: `control_at(P, zeros_v, home_b, valid_b, ball, P, dt=0.2, steps=16, gk=gk_b)`.
Tested drop-in: `analytics/pc_patch.py` (with gk=None it is bit-identical to the current function).

### Patch 2: `models/pc_core.py` `xg()`, fitted coefficients (replaces "illustrative; not fitted")
Fitted by analytics/xg_fit.py on **5,388 StatsBomb open-data open-play shots** (WC 2018, Euro 2020, Euro 2024 train; WC 2022 held out). Held-out WC 2022 (1,382 shots): **AUC 0.784, Brier 0.0845**; StatsBomb's own xG on the same shots: AUC 0.817, Brier 0.0774; the old illustrative coefficients: AUC 0.757, Brier 0.0880. Full table in `analytics/xg_coef.json`. Same geometry as your function (metres, goal mouth +-3.66 m), foot shot (the rollouts don't model headers):
```python
def xg(ball, goal_x):
    """Logistic xG fitted on 5,388 StatsBomb open-data open-play shots (analytics/xg_coef.json), foot shot.
    Held-out WC 2022: AUC 0.784, Brier 0.085 (StatsBomb's own xG: 0.817 / 0.077).
    logit = -1.53436 + 1.55834 * angle(rad) - 0.10128 * distance(m)
    """
    dx = (goal_x - ball[..., 0]).abs()
    dy = ball[..., 1] - PITCH_H / 2
    dist = torch.sqrt(dx * dx + dy * dy).clamp_min(0.5)
    a1 = torch.atan2(dy + GOAL_HALF, dx)
    a2 = torch.atan2(dy - GOAL_HALF, dx)
    angle = (a1 - a2).abs().clamp(0, math.pi)
    return torch.sigmoid(-1.53436 + 1.55834 * angle - 0.10128 * dist)
```
Then in `modal_models.py` `run_whatif` change the `"model"` string's "illustrative xG" to "xG fitted on StatsBomb open data (analytics/METHODS.md)". Headers: -1.19603 on the logit, other body part: -1.51495, if you ever need them.
