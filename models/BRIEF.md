# Brief: live models on Modal GPUs

You own `models/`. Build the Modal app `moment-models` (one file, `models/modal_models.py`, plus helpers in the same folder) with three GPU-backed parts. Inputs are frames in the contract shape: players with id, team, x, y and speed, plus the ball. Use `../contracts/mock/frames.json` for development. Real data will be in `../data/out/` (being built now by another agent).

## 1. Pitch control on the GPU
- Spearman (2018)-style pitch control, or Fernández and Bornn's simplified model: time to intercept from position and velocity, max speed 5 m/s, reaction time 0.7 s, logistic control.
- Vectorised in torch on a grid of 21 × 14 cells over 105 × 68 m, returning the home team's control from 0 to 1 per cell, row-major from the top-left.
- `@app.cls(gpu="L4")` with `@modal.enter` (to warm up) and `pitch_control(frame) -> {w, h, cells}`.
- It must also batch many frames at once.

## 2. Monte Carlo what-if (the hero moment)
`whatif(frame, moves, n=10000) -> {n_rollouts, containers, gpu, ms, before:{p_concede, control}, after:{p_concede, control}}`
- Apply the moves (new x and y for player ids).
- Sample n short futures of 10 s. Perturb attackers' runs and the ball's progression with noise, apply a simple pass and shot model weighted by pitch control and by an xG-from-location model (distance and angle to goal). `p_concede` is the share of rollouts that end in a shot or goal against the defending team, weighted by xG.
- Fan out across containers: `rollout_batch.map(...)` over chunks, for example 40 batches of 250, with `max_containers` at 20 or fewer. Report the real number of containers used and the real time taken.
- Keep it honest: state the model's assumptions in `models/README.md`, and include a ball-only baseline so we can show the comparison.
- **Hard target:** a warm call returns in under 3 s.

## 3. Live pundit LLM served on Modal (vLLM)
- Follow Modal's low-latency vLLM example (https://modal.com/docs/examples/vllm_low_latency). Use an open instruction-tuned model that fits one L4 or A10, for example Qwen3-8B or a similar current model: check what the example uses.
- Endpoint `pundit(scene) -> {text, refs}`. The input is a numbered scene list (`#P4 home CB x= y= speed=`, `#G1 gap #P4-#P5 = 11.4 m`). The output is one or two short spoken-style lines of 25 words or fewer. They may refer only to ids from the scene list, and may contain no numbers that aren't in the scene.
- Add a server-side check that every id it mentions exists. If the check fails, retry once, then fall back to a template line.
- `scaledown_window=300`, `min_containers=0`. The orchestrator will warm it before the demo.

## 4. HTTP API for the backend
- One `@modal.asgi_app` (FastAPI) exposing `POST /pitch_control`, `POST /whatif` and `POST /pundit`, with JSON in and out as above.
- Write a `client.py` showing how to call it with `modal.Cls.from_name` / `Function.from_name` as well as over HTTP.

## Rules
- You **may** run `modal run`, `modal deploy`, `modal serve` and `modal app stop`. Use L4 by default (A10 only if vLLM needs it), `max_containers` at 20 or fewer, `min_containers=0`, timeouts on everything. Keep total GPU spend small.
- Python: `../.venv/Scripts/python` (modal is installed), or your own `uv venv`.
- Tests: `test_models.py`:
  - in the mock frame, pitch control is higher near the home goalkeeper than near the away goalkeeper;
  - moving a defender onto the attacker with the ball lowers `p_concede`;
  - the pundit output contains only ids that are in the scene.
- **Times:**
  - pitch control deployed by 15:55;
  - what-if fan-out by 16:20;
  - vLLM pundit by 16:45;
  - write in PROGRESS.md the URLs and the call examples for each.
