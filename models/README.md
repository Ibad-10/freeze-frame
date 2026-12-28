# moment-models: live GPU models on Modal

One Modal app, `moment-models` (`modal_models.py`), with three GPU-backed parts and one HTTP API.

| Part | Where | GPU |
|---|---|---|
| Pitch control (single frame or batch) | `PitchModel.pitch_control`, `PitchModel.pitch_control_batch` | L4 |
| Monte Carlo what-if, fanned out with `.map()` | `run_whatif` -> `PitchModel.rollout_batch.map(...)` | L4, up to 20 containers |
| Best-move search (ghost run) | `run_best_move` -> `PitchModel.best_moves_player.map(...)`, then a full what-if on the winner | L4 |
| Substitution Monte Carlo (rest of match) | `run_submc` -> `PitchModel.submc_batch.map(...)` | L4 |
| Load forecast (p10/p50/p90 HSR per 5 min) | `run_forecast` -> `PitchModel.forecast_chunk.map(...)` | L4 |
| Live pundit LLM | default `PUNDIT_BACKEND=model_api`: Modal Model APIs (DeepSeek-V4.1-Flash-1214-Fast, per-token, no cold start). Fallback `PUNDIT_BACKEND=vllm`: Qwen3-8B (FP8) on vLLM, `PunditLLM` server, `min_containers=0` | managed / L4 |
| HTTP API | `api` (FastAPI `asgi_app`): `POST /pitch_control`, `/whatif`, `/forecast`, `/pundit`, `/warm`, `GET /health` | CPU |

API base URL: `https://ibad-10--moment-models-api.us-east.modal.run`

Every route needs a Modal proxy token in the `Modal-Key` and `Modal-Secret` headers. `client.py` and the API read it from `MODAL_PROXY_TOKEN_ID` and `MODAL_PROXY_TOKEN_SECRET`.

## Deploy, call, test

```bash
cd models
../.venv/Scripts/python -m modal deploy modal_models.py      # Model APIs pundit (needs Modal secret moment-pundit-api)
PUNDIT_BACKEND=vllm ../.venv/Scripts/python -m modal deploy modal_models.py   # self-served vLLM pundit instead
../.venv/Scripts/python -m modal run dev_check.py --path fixtures/real_frames.json   # GPU check of pc_core on real frames
../.venv/Scripts/python client.py         # HTTP examples
../.venv/Scripts/python client.py --sdk   # modal.Cls.from_name / modal.Function.from_name examples
../.venv/Scripts/python real_frames.py    # rebuild fixtures/real_frames.json from ../data/out (real Metrica tracking)
../.venv/Scripts/python -m pytest -q test_models.py
```

Before a demo, call `POST /warm` with `{"containers": 20}` so the GPU containers are already up (they stay warm for 5 minutes, `scaledown_window=300`, `min_containers=0`). The workspace seems capped at about 10 L4s, so expect 7 to 10 containers.

Modal web endpoints answer with a 303 redirect after 150 s, so keep `/pundit` `wait_s` well under that. After a deploy, GPU containers from the old version can keep serving until they go idle; `modal container list` / `modal container stop -y <id>` clears them.

## Request and response shapes

- `POST /pitch_control` `{"frame": <frame>, "prev_frame"?: <frame>}` -> `{w:21, h:14, cells:[294 values]}`: the home team's control, 0 to 1, row-major from the top-left, cells of 5 m x 4.86 m.
  `{"frames": [...]}` -> `{controls:[...], n_frames, gpu, gpu_ms}` (batched on the GPU, 600 frames take about 200 ms on an L4).
- `POST /whatif` `{"frame", "moves":[{id,x,y}], "n"?:10000, "prev_frame"?, "attacking"?:"home"|"away"}` ->
  `{n_rollouts, batches, containers, gpu, ms, gpu_ms_total, attacking, defending, before:{p_concede, ci95, control, shot_rate}, after:{...}, delta:{p_concede, ci95}, baseline:{model:"ball-only", p_concede}}`.
  `containers` is the number of distinct Modal containers that actually ran a batch (from `MODAL_TASK_ID`). `ms` is the measured wall time of the fan-out on the server.
- `POST /best_move` `{"frame", "prev_frame"?, "attacking"?}` -> `{best:{id,x,y,moved_m}, confirmed:{before, after, delta, baseline, say}, draw:{type:"ghost_run", refs, points, label, color}, ranked, searched:{players, candidates, rollouts, containers, ms}, ms}`. It tries 16 spots (2.5 m and 5 m, 8 directions) for each of the 8 defending outfielders nearest the ball with 500 rollouts each (shared random numbers), then re-runs the winner at 10,000. Search noise means "best" is best among the candidates tried, not a global optimum.
- `POST /submc` `{"match_id": "metrica_g1"|"3943043", "t": seconds, "team": "home"|"away", "off_id", "on_id", "n_sims"?: 20000}` -> `{p_score_before, p_score_after, delta, ci95, n_sims, explain, label:"model estimate", gpu, inputs, method}`.
- `POST /forecast` `{"players":[{id, series:[{period?, minute_start, minutes_on?, hsr_m, distance_m, sprints}]}], "horizon_min"?:15, "n_sims"?:2000, "team_drop"?}` -> `{players:[{id, window_starts, p10, p50, p90, baseline_first15, below_80pct_at_min, drift_per_window, second_half_drop_applied}], team_second_half_drop, gpu:{containers, ms}, method}`.
- `POST /pundit` `{"scene": "numbered scene list" | [lines], "wait_s"?: 25}` -> `{text, refs, source:"llm"|"template", backend, model, attempts, ms}`.

## Model assumptions (read before quoting a number)

Frames give positions and speed but no direction, so velocity comes from `vx`/`vy` if present, otherwise from `prev_frame`, otherwise zero.

**Pitch control** follows Spearman (2018) as simplified in the Friends of Tracking code: time to intercept = 0.7 s reaction + straight run at 5 m/s from the position after the reaction; arrival uncertainty is logistic (sigma 0.45 s); control builds at rate 4.3/s per arriving player, from the moment a ball played at 15 m/s arrives. Both teams use the same parameters, except the defending goalkeeper, whose control rate is 3x (as in Shaw's code; keepers can catch the ball). No player-specific speeds, no ball flight, no offside. The analytics lane checked it against Shaw's reference implementation on 20 Metrica pass frames: mean absolute error per cell 0.003 on the same inputs, 0.007 through our full 10 Hz pipeline (`analytics/pc_check.py`).

**What-if Monte Carlo** (10 s horizon, 0.5 s steps, 20 batches of 500 rollouts):
- Attacking team = team of the outfield player nearest the ball, unless `attacking` is passed (the backend should pass it from the event data). That player takes the ball at the ball's position.
- Attackers' runs: forward drift (mean 1.5 m/s, sd 1.5) plus lateral noise (sd 1.5 m/s), capped at 5 m/s, plus half their current velocity. The ball carrier dribbles towards goal at about 3 m/s with angular noise.
- Defenders: the nearest outfield defender presses the ball, the goalkeeper holds a spot 4 m off the goal line towards the ball, the rest go goal-side (2 m) of their nearest attacker. Max 5 m/s, half speed in the first 0.5 s (reaction).
- Each step: tackle chance 0.35 x (1 - d/2 m) for the nearest defender at distance d; shot chance 4 x (xG - 0.02), capped at 0.8; pass chance 0.15 + 0.35 x pressure. The receiver is drawn by the attackers' pitch control at each team-mate times forward progress; the pass succeeds with probability control x exp(-distance/50 m) x (1 - 0.5 x pressure).
- xG from location: logistic on distance and goal-mouth angle, `-1.53436 + 1.55834*angle - 0.10128*distance`, fitted by the analytics lane on 5,388 StatsBomb open-data open-play shots (foot shots). Held-out World Cup 2022: AUC 0.784, Brier 0.085; StatsBomb's own xG scores 0.817 / 0.077 on the same shots (`analytics/xg_coef.json`).
- `p_concede` = the mean over rollouts of the shot's xG (zero if the move ends without a shot), with a shot under pressure losing up to half its xG. It is an expected-goals-against figure for the next 10 s, so it is roughly a probability of conceding.
- Before and after use the same random seeds (common random numbers), so `delta.ci95` measures the change itself, not two noisy numbers.
- **Ball-only baseline**: the same dribble-and-shoot process with no players at all. It cannot see any move, which is the point of showing it next to the player model. On real pre-shot frames it is several times higher than the player model, because defenders cut off most futures.

The tackle, pass and shot rates are hand-set, not learned. Treat the outputs as a transparent simulator for comparing two shapes of the same moment, not as a calibrated forecast. Do not claim anything about injuries; load is a separate metric owned by the data lane.

**Load forecast**: per player, the 5-minute high-speed-running series (partial windows scaled to 5 minutes, windows under 2 minutes dropped) gets a least-squares linear drift. Each of the 2,000 simulations draws a drift from its standard error and adds residuals resampled in circular blocks of 2 windows. Future second-half windows are multiplied by the team-wide second-half drop (mean 2nd-half / 1st-half HSR over players who have both) when the player has no second-half data yet. `below_80pct_at_min` is the first future window whose median falls below 80% of the player's first-15-minute mean. It forecasts running load. It says nothing about injury.

**Substitution Monte Carlo**: the rest of the match is a Poisson process of shots for the chosen team. The shot rate is the team's rate so far, shrunk towards 12 shots per 90 with 20 minutes of prior weight. Each shot's xG is resampled from the team's shots so far (plus two prior shots at 0.10), and it is a goal when a uniform draw falls under that xG. The substitution scales the rate by `1 + (1.1 - f_off)/11`, where `f_off = 1 + (outgoing player's last 15 minutes vs his own first 15)/100`, clamped to 0.5-1.3, and the incoming player is assumed to be at 1.1. Before and after share random numbers by thinning, so `ci95` is the interval on the change itself. It ignores the opponent, game state, tactics and who the incoming player is. It is a model estimate. Data: `fixtures/submc_data.json` from `build_submc_data.py`.

**Pundit**: the scene list goes in, one or two spoken lines (25 words or fewer) come out. The server checks that every `#ID` in the text exists in the scene and that every number in the text appears in the scene. It also rejects cut-off lines. If the check fails it retries once with the reason, then falls back to a template line built only from scene items. The Model API call uses JSON mode and asks for thinking off; the vLLM path runs Qwen3 with thinking off.

## Measured (17 Dec, real Metrica Game 1 frames)

- Pitch control: warm round trip from London about 0.8 s, cold about 45 s.
- What-if: 10,000 rollouts on 4 to 10 L4 containers, 0.9 to 1.6 s server-side, 1.3 to 2.0 s round trip when warm; about 9 s on a cold first call.
- On 16 real frames 3 to 5 s before a shot, moving the farthest defender goal-side of the ball lowered `p_concede` in 14 (with the keeper and fitted-xG patches). Demo frame t=2146.0: 16.1% to 11.3%, ball-only baseline 27%.
- Forecast: 23 players in 4 chunks, 0.2 to 0.4 s server-side warm.
- Pundit (Model APIs): 280 to 500 ms server-side, about 0.7 s round trip.

Mock data in `../contracts/mock/` is synthetic (the ball is often far from every player), so p_concede on mock frames is near zero.
