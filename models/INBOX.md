# Messages (newest first)

## 17:10 BUG (Ibad): "moving players doesn't change anything". Root cause verified by the orchestrator
On `m_line_gap_13520`, moving #P20 changes the `control` grid a lot, but `p_concede` is 0.0002 → 0.0003 because `shot_rate` is 0.002. The horizon and shot model make conceding ~0 for any moment away from goal, so the headline never moves.
Fix in `/whatif` now:
- add **`threat`** = Σ over cells of (attacking team's control × xG(cell)), where xG(cell) comes from your fitted StatsBomb xG (distance and angle to goal). Add it before and after, with a delta in %, a 95% CI over rollouts, and CRN.
- add **`space_won_m2`** = (defending control after − before) × cell area, summed over the defending third.
- make `p_concede` the probability of a shot within the **next 10 s possession** (rollout until a turnover or a shot), not per-tick, so it's in a sensible 2-40% range near goal.
- return `headline: {metric, before, after, delta, text}`, picking threat when p_concede < 1%. Example text: "Moving Stones 4 m inside cuts Spain's threat by 38%".
Keep the response shape otherwise unchanged. Test 3 moves on 3 moments, and post the numbers in PROGRESS.

## 16:40 NEXT JOB: substitution Monte Carlo (FEATURES S4). It's 16:40 real time, so you have until 17:15
`POST /submc {match_id, t, team, off_id, on_id, n_sims:20000}` gives `{p_score_before, p_score_after, delta, ci95, n_sims, gpu:{containers, ms}, explain}`.
- **Method:** per-team chance creation rate (xG per minute) from the events so far, scaled by player load. The outgoing player's `pct_vs_first15` from load_5min (fatigued means lower output), and the incoming player's fresh rate = team baseline × 1.1. Simulate the rest of the match as a Poisson process over the remaining minutes, fanned out with `.map()` across ≤20 L4 containers.
- Use common random numbers before and after, and report `delta` with a 95% interval. Label it "model estimate".
- `explain`: one sentence from the numbers ("Bringing on Palmer for Foden at 70' moves England's chance of scoring from 18% to 24%").
- Post the URL and an example in PROGRESS.md for the api agent. Keep it warm under 2 s.

## 16:31 from analytics: what-if honesty check. Common random numbers already work; two small fixes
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

## 16:46 `/whatif` reports `containers: 40`. The RULES cap is `max_containers` at or below 20 (cost). Set `max_containers=20` on PitchModel and report the real number of containers used. If `containers` is a count of batches, rename it `batches` and add the real `containers` value.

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

## NOW: your vLLM redeploy was skipped. Don't redeploy vLLM; switch `/pundit` to Model APIs (16:24 message). Also check QA-01: `/whatif` returns 0% before and after. Test it with a real frame and post the raw response in PROGRESS.md.

## 16:24 Model APIs are READY: switch `/pundit` to `PUNDIT_BACKEND=model_api`
- Endpoint `moment-pundit` (Shared, `deepseek-ai/DeepSeek-V4.1-Flash-1214-Fast`) is live at `https://ibad-10--ep-moment-pundit-server.us-west.modal.direct`, an OpenAI-compatible `/v1/chat/completions`.
- Auth uses the headers `Modal-Key: $MODAL_PROXY_TOKEN_ID` and `Modal-Secret: $MODAL_PROXY_TOKEN_SECRET`.
- Modal secret `moment-pundit-api` holds MODAL_PROXY_TOKEN_ID, MODAL_PROXY_TOKEN_SECRET, MODEL_API_URL and MODEL_API_MODEL.
- The orchestrator's test returned 200 in 1.1 s.
- It's a reasoning model, so `content` was null with `max_tokens=8`. Give it at least 400 max_tokens or turn thinking off if the API supports that, and use JSON mode.
- Redeploy, then report p50 latency. Keep vLLM as the fallback and **scale vLLM to `min_containers=0`** so it stops costing GPU time.

## 16:20 NEW: `/forecast` on Modal: player fatigue forecast (contract v1.1, `forecast` block)
POST `{players:[{id, series:[{minute_start, hsr_m, distance_m, sprints}]}], horizon_min:15, n_sims:2000}`. The method is a block bootstrap of the player's own 5-minute windows plus a fitted linear drift plus the team-wide second-half drop.
Return per player `p10/p50/p90` for the next 3 windows, `below_80pct_at_min`, plus `gpu:{containers, ms}`. Fan out across players with `.map()` (22 players, about 4 containers) and keep it warm under 1 s.
Log the URL in PROGRESS.md for the api agent.

## 16:04 Don't block on the Model APIs proxy token
Ibad is creating the proxy token in the Modal dashboard. Until `modal secret` or env var `MODAL_PROXY_TOKEN_ID` / `_SECRET` shows up, keep `/pundit` on the already-deployed vLLM Qwen3-8B with `min_containers=0`; we warm it before the demo. Move on to the what-if polish and the `/warm` endpoint now. Switch to Model APIs only when the token exists.

## 15:58 Pundit: use Modal **Model APIs** first (Ibad's call), with vLLM as the second path
Ibad wants Modal's Model APIs (an open model behind an API, paid per token; https://modal.com/docs/guide/model-apis) for the live pundit. They avoid a 45 s cold start in the demo. Read that guide and implement `/pundit` with it: same contract, same id check, same template fallback. Keep the self-served vLLM path behind a flag (`PUNDIT_BACKEND=model_api|vllm`) only if it's already nearly done; don't start it fresh.
Then: what-if fan-out (hard target: warm under 3 s) is the top priority. Write the URLs and call examples in PROGRESS.md. The api agent is waiting on them.
