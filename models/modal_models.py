"""moment-models: live GPU models for the Moment Machine on Modal.

1. PitchModel (L4): Spearman-style pitch control in torch, single frame or a batch.
2. What-if: Monte Carlo rollouts fanned out with PitchModel.rollout_batch.map(...).
3. PunditLLM (L4): Qwen3-8B behind vLLM, following Modal's low-latency vLLM example.
4. api: one FastAPI asgi_app with POST /pitch_control, /whatif, /pundit.

Deploy:  modal deploy modal_models.py   (run from this folder)
"""
import asyncio
import math
import os
import subprocess
import time

import modal

APP_NAME = "moment-models"
MINUTES = 60
app = modal.App(APP_NAME)

# ------------------------------------------------------------------ images

gpu_image = (
    modal.Image.debian_slim(python_version="3.11")
    .uv_pip_install("torch==2.5.1", "numpy<2.3")
    .add_local_python_source("pc_core")
)

web_image = (
    modal.Image.debian_slim(python_version="3.11")
    .uv_pip_install("fastapi[standard]==0.115.6", "httpx==0.28.1")
    .add_local_python_source("pundit_core")
    .add_local_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "submc_data.json"),
                    "/root/submc_data.json")
)

# ------------------------------------------------------------------ 1+2. pitch control + rollouts

WARM_FRAME = {
    "t": 0.0,
    "ball": {"x": 52.5, "y": 34.0},
    "players": [
        {"id": f"#P{i + 1}", "team": "home" if i < 11 else "away",
         "x": 5.0 + (i % 11) * 9.0, "y": 6.0 + (i * 7) % 56, "speed": 0.0}
        for i in range(22)
    ],
}


@app.cls(
    gpu="L4",
    image=gpu_image,
    min_containers=0,
    max_containers=20,
    scaledown_window=300,
    timeout=120,
    startup_timeout=300,
)
class PitchModel:
    @modal.enter()
    def warm(self):
        import torch

        import pc_core

        self.dev = pc_core.device()
        self.gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
        self.container = os.environ.get("MODAL_TASK_ID", "local")
        # compile/cache the CUDA kernels so the first real call is warm
        pc_core.pitch_control_frames([WARM_FRAME] * 4, self.dev)
        pc_core.rollout_batch(WARM_FRAME, [], 64, 0, dev=self.dev)
        pc_core.forecast_player({"id": "#W", "series": [{"minute_start": 5 * i, "hsr_m": 50.0 + i} for i in range(6)]},
                                15, 256, 0, 1.0, self.dev)
        if torch.cuda.is_available():
            torch.cuda.synchronize()

    def _sync(self):
        import torch

        if torch.cuda.is_available():
            torch.cuda.synchronize()

    @modal.method()
    def pitch_control(self, frame: dict, prev: dict | None = None, attacking: str | None = None) -> dict:
        import pc_core

        return pc_core.pitch_control_frames([frame], self.dev, [prev] if prev else None, attacking)[0]

    @modal.method()
    def pitch_control_batch(self, frames: list) -> dict:
        import pc_core

        t0 = time.perf_counter()
        out = []
        for i in range(0, len(frames), 256):  # chunk to bound GPU memory
            out += pc_core.pitch_control_frames(frames[i:i + 256], self.dev)
        self._sync()
        return {"controls": out, "n_frames": len(frames), "gpu": _gpu_label(self.gpu),
                "gpu_ms": round((time.perf_counter() - t0) * 1000, 1)}

    @modal.method()
    def rollout_batch(self, frame: dict, moves: list, n: int, seed: int,
                      prev: dict | None = None, with_control: bool = False,
                      attacking: str | None = None) -> dict:
        import pc_core

        t0 = time.perf_counter()
        r = pc_core.rollout_batch(frame, moves, n, seed, prev, self.dev, attacking)
        if with_control:
            r["controls"] = pc_core.pitch_control_frames(
                [frame, pc_core.apply_moves(frame, moves)], self.dev, [prev, prev] if prev else None, attacking)
        self._sync()
        r.update(container=self.container, gpu=self.gpu, gpu_ms=round((time.perf_counter() - t0) * 1000, 1))
        return r

    @modal.method()
    def forecast_chunk(self, players: list, horizon_min: int, n_sims: int, drop: float, seed: int) -> dict:
        import pc_core

        t0 = time.perf_counter()
        out = [pc_core.forecast_player(p, horizon_min, n_sims, seed + i, drop, self.dev) for i, p in enumerate(players)]
        self._sync()
        return {"players": out, "container": self.container, "gpu": self.gpu,
                "gpu_ms": round((time.perf_counter() - t0) * 1000, 1)}

    @modal.method()
    def best_moves_player(self, frame: dict, pid: str, n: int, seed: int,
                          prev: dict | None = None, attacking: str | None = None) -> dict:
        import pc_core

        t0 = time.perf_counter()
        r = pc_core.eval_player_moves(frame, pid, n, seed, prev, attacking, self.dev)
        self._sync()
        r.update(container=self.container, gpu=self.gpu, gpu_ms=round((time.perf_counter() - t0) * 1000, 1))
        return r

    @modal.method()
    def submc_batch(self, rate_before: float, rate_after: float, xg_pool: list, minutes: float,
                    n: int, seed: int) -> dict:
        import pc_core

        r = pc_core.submc_batch(rate_before, rate_after, xg_pool, minutes, n, seed, self.dev)
        r.update(container=self.container, gpu=self.gpu)
        return r

    @modal.method()
    def ping(self, hold_s: float = 0.0) -> str:
        time.sleep(hold_s)
        return self.container


def _gpu_label(name: str) -> str:
    for g in ("L4", "A10", "A100", "H100", "T4", "L40S"):
        if g in name:
            return g
    return name


T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
        20: 2.086, 24: 2.064, 29: 2.045, 39: 2.023, 49: 2.010, 99: 1.984}


def _t975(df):
    return next((T975[k] for k in sorted(T975) if k >= df), 1.96)


def _mean_ci(xs, floor=0.0):
    k = len(xs)
    m = sum(xs) / k
    if k < 2:
        return m, [round(m, 4), round(m, 4)]
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (k - 1))
    h = _t975(k - 1) * sd / math.sqrt(k)
    lo = m - h if floor is None else max(floor, m - h)
    return m, [round(lo, 4), round(m + h, 4)]


async def run_whatif(frame: dict, moves: list, n: int = 10000, batch: int = 500,
                     prev: dict | None = None, seed: int = 0, attacking: str | None = None) -> dict:
    t0 = time.perf_counter()
    n = int(min(max(n, batch), 50000))
    nb = math.ceil(n / batch)
    m = PitchModel()
    results = []
    async for r in m.rollout_batch.map.aio(
        [frame] * nb, [moves or []] * nb, [batch] * nb,
        [seed * 100003 + i for i in range(nb)], [prev] * nb, [i == 0 for i in range(nb)], [attacking] * nb,
    ):
        results.append(r)
    ms = round((time.perf_counter() - t0) * 1000)
    N = sum(r["n"] for r in results)
    ctrl = next(r["controls"] for r in results if "controls" in r)
    mb, cib = _mean_ci([r["before"]["sum"] / r["n"] for r in results])
    ma, cia = _mean_ci([r["after"]["sum"] / r["n"] for r in results])
    _, cid = _mean_ci([(r["after"]["sum"] - r["before"]["sum"]) / r["n"] for r in results], floor=None)
    pb = sum(r["before"]["sum"] for r in results) / N
    pa = sum(r["after"]["sum"] for r in results) / N
    base = sum(r["baseline"]["sum"] for r in results) / N
    att = results[0]["attacking"]
    def pct(x):
        return f"{x * 100:.1f}%" if x >= 0.01 or x == 0 else f"{x * 100:.2f}%"

    d_lo, d_hi = cid
    say = (f"Model estimate: this move changes the chance of conceding in the next 10 seconds by "
           f"{(pa - pb) * 100:+.1f} points (95% interval {d_lo * 100:+.1f} to {d_hi * 100:+.1f}), "
           f"{pct(pb)} before vs {pct(pa)} after, from {N:,} simulated futures "
           f"that use the same random numbers before and after.")
    return {
        "say": say,
        "n_rollouts": N,
        "batches": nb,
        "containers": len({r["container"] for r in results}),
        "gpu": _gpu_label(results[0]["gpu"]),
        "ms": ms,
        "gpu_ms_total": round(sum(r["gpu_ms"] for r in results)),
        "attacking": att,
        "defending": "away" if att == "home" else "home",
        "before": {"p_concede": round(pb, 4), "ci95": cib, "control": ctrl[0],
                   "shot_rate": round(sum(r["before"]["shots"] for r in results) / N, 4)},
        "after": {"p_concede": round(pa, 4), "ci95": cia, "control": ctrl[1],
                  "shot_rate": round(sum(r["after"]["shots"] for r in results) / N, 4)},
        "delta": {"p_concede": round(pa - pb, 4), "ci95": cid, "crn": True,
                  "ci_method": "Student t over batch means of paired differences"},
        "baseline": {"model": "ball-only", "p_concede": round(base, 4),
                     "note": "ignores every player, so it cannot see the move"},
        "model": "pitch-control-weighted pass/shot Monte Carlo, 10 s horizon, xG fitted on StatsBomb open data (analytics/METHODS.md); hand-set tackle/pass/shot rates, see models/README.md",
    }


async def run_best_move(frame: dict, prev: dict | None = None, attacking: str | None = None,
                        n_search: int = 500, max_players: int = 8, confirm_n: int = 10000) -> dict:
    """Search 16 candidate positions (2.5 m and 5 m in 8 directions) for each of the defending
    outfield players nearest the ball, in parallel, then confirm the best one with a full what-if."""
    t0 = time.perf_counter()
    n_search, max_players = min(max(n_search, 50), 2000), min(max(max_players, 1), 10)
    b = frame["ball"]
    if attacking not in ("home", "away"):
        near = min((p for p in frame["players"] if p.get("x") is not None),
                   key=lambda p: (p["x"] - b["x"]) ** 2 + (p["y"] - b["y"]) ** 2)
        attacking = near["team"]
    dfn = [p for p in frame["players"] if p.get("team") in ("home", "away") and p["team"] != attacking
           and p.get("x") is not None]
    gx = 105.0 if attacking == "home" else 0.0
    if dfn:
        gk = min(dfn, key=lambda p: (p["x"] - gx) ** 2 + (p["y"] - 34.0) ** 2)
        dfn = [p for p in dfn if p["id"] != gk["id"]]
    dfn = sorted(dfn, key=lambda p: (p["x"] - b["x"]) ** 2 + (p["y"] - b["y"]) ** 2)[:max_players]
    m = PitchModel()
    res = []
    async for r in m.best_moves_player.map.aio([frame] * len(dfn), [p["id"] for p in dfn], [n_search] * len(dfn),
                                                [7] * len(dfn), [prev] * len(dfn), [attacking] * len(dfn)):
        res.append(r)
    search_ms = round((time.perf_counter() - t0) * 1000)
    ranked = sorted(({**mv, "gain": r["base"] - mv["p_concede"]} for r in res for mv in r["moves"]),
                    key=lambda x: -x["gain"])
    best = ranked[0]
    w = await run_whatif(frame, [{"id": best["id"], "x": best["x"], "y": best["y"]}], confirm_n, prev=prev,
                         attacking=attacking)
    cur = next(p for p in frame["players"] if p["id"] == best["id"])
    dist = math.hypot(best["x"] - cur["x"], best["y"] - cur["y"])
    return {
        "best": {"id": best["id"], "x": best["x"], "y": best["y"], "moved_m": round(dist, 1)},
        "confirmed": {k: w[k] for k in ("n_rollouts", "containers", "ms", "say", "delta", "baseline")}
                     | {"before": {"p_concede": w["before"]["p_concede"], "ci95": w["before"]["ci95"]},
                        "after": {"p_concede": w["after"]["p_concede"], "ci95": w["after"]["ci95"]}},
        "draw": {"type": "ghost_run", "refs": [best["id"]], "points": [[cur["x"], cur["y"]], [best["x"], best["y"]]],
                 "label": f"{dist:.1f} m", "color": "safe"},
        "ranked": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in x.items()} for x in ranked[:5]],
        "searched": {"players": len(res), "candidates": sum(len(r["moves"]) for r in res),
                     "rollouts": sum((len(r["moves"]) + 1) * n_search for r in res),
                     "containers": len({r["container"] for r in res}), "ms": search_ms},
        "attacking": attacking,
        "ms": round((time.perf_counter() - t0) * 1000),
        "gpu": _gpu_label(res[0]["gpu"]) if res else None,
        "note": "search uses 500 rollouts per candidate with shared random numbers; the best move is re-run at 10,000",
    }


PRIOR_SHOTS_PER_MIN = 12.0 / 90  # typical top-level team, used to shrink early-match rates
PRIOR_MIN = 20.0  # weight of that prior, in minutes
PRIOR_XG = 0.10  # typical xG per shot
FRESH_FACTOR = 1.1


def _submc_inputs(match_id, t, team, off_id, on_id):
    import json

    data = json.load(open("/root/submc_data.json"))
    d = data.get(str(match_id))
    if d is None:
        raise KeyError(f"unknown match_id {match_id}; known: {sorted(data)}")
    off = d["players"].get(off_id)
    if team not in ("home", "away"):
        team = off["team"] if off else "home"
    elapsed = float(t) / 60.0
    remaining = max(0.0, d["duration_min"] - elapsed)
    shots = [s for s in d["shots"] if s["team"] == team and s["t"] <= t]
    rate = (len(shots) + PRIOR_SHOTS_PER_MIN * PRIOR_MIN) / (elapsed + PRIOR_MIN)
    pool = [s["xg"] for s in shots] + [PRIOR_XG] * 2
    done = [w for w in (off or {}).get("series", []) if w["minute_start"] + 5 <= elapsed + 1e-6]
    recent = done[-3:]
    pct_off = sum(w["pct"] for w in recent) / len(recent) if recent else 0.0
    f_off = min(max(1.0 + pct_off / 100.0, 0.5), 1.3)
    factor = 1.0 + (FRESH_FACTOR - f_off) / 11.0
    return {"team": team, "elapsed_min": elapsed, "remaining_min": remaining, "shots_so_far": len(shots),
            "xg_so_far": round(sum(s["xg"] for s in shots), 3), "shot_rate_per_min": rate, "xg_pool": pool,
            "off_pct_vs_first15": round(pct_off, 1), "off_factor": round(f_off, 3), "on_factor": FRESH_FACTOR,
            "rate_factor": factor, "load_metric": d["load_metric"], "off_found": off is not None,
            "on_found": on_id in d["players"]}


async def run_submc(match_id, t, team, off_id, on_id, n_sims=20000, batches=20) -> dict:
    t0 = time.perf_counter()
    p = _submc_inputs(match_id, t, team, off_id, on_id)
    n_sims = int(min(max(n_sims, 1000), 200000))
    per = math.ceil(n_sims / batches)
    rb, ra = p["shot_rate_per_min"], p["shot_rate_per_min"] * p["rate_factor"]
    m = PitchModel()
    res = []
    async for r in m.submc_batch.map.aio([rb] * batches, [ra] * batches, [p["xg_pool"]] * batches,
                                          [p["remaining_min"]] * batches, [per] * batches,
                                          [9000 + i for i in range(batches)]):
        res.append(r)
    N = sum(r["n"] for r in res)
    pb = sum(r["before"] for r in res) / N
    pa = sum(r["after"] for r in res) / N
    _, ci = _mean_ci([(r["after"] - r["before"]) / r["n"] for r in res], floor=None)
    minute = int(p["elapsed_min"])
    explain = (f"Model estimate: bringing on {on_id} for {off_id} at {minute}' moves {p['team']}'s chance of scoring "
               f"in the remaining {p['remaining_min']:.0f} minutes from {pb * 100:.0f}% to {pa * 100:.0f}%.")
    return {
        "p_score_before": round(pb, 4), "p_score_after": round(pa, 4), "delta": round(pa - pb, 4),
        "ci95": ci, "n_sims": N, "explain": explain, "label": "model estimate",
        "gpu": {"containers": len({r["container"] for r in res}), "ms": round((time.perf_counter() - t0) * 1000),
                "type": _gpu_label(res[0]["gpu"])},
        "inputs": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in p.items() if k != "xg_pool"},
        "method": ("Rest of match as a Poisson process of shots: the team's shot rate so far (shrunk towards 12 "
                   "shots per 90 with 20 minutes of prior weight), shot xG resampled from the team's shots so far, "
                   "a goal when a uniform draw falls under the xG. The substitution scales the rate by "
                   "1 + (1.1 - outgoing player's load factor)/11, where the load factor is 1 + his last-15-minute "
                   "change vs his own first 15 minutes. Before and after share random numbers (thinning)."),
    }


def _team_drop(players):
    """Team-wide second-half drop in hsr per 5 min (same as pc_core.team_second_half_drop, no torch)."""
    ratios = []
    for p in players:
        s = [{**w, "hsr_m": w["hsr_m"] * 5.0 / w["minutes_on"] if w.get("minutes_on") else w["hsr_m"]}
             for w in p.get("series") or [] if w.get("minutes_on") is None or w["minutes_on"] >= 2.0]
        h1 = [w["hsr_m"] for w in s if w.get("period", 1 if w["minute_start"] < 45 else 2) == 1]
        h2 = [w["hsr_m"] for w in s if w.get("period", 1 if w["minute_start"] < 45 else 2) == 2]
        if len(h1) >= 2 and h2 and sum(h1) > 0:
            ratios.append((sum(h2) / len(h2)) / (sum(h1) / len(h1)))
    return (sum(ratios) / len(ratios), len(ratios)) if ratios else (1.0, 0)


async def run_forecast(players: list, horizon_min: int = 15, n_sims: int = 2000,
                       team_drop: float | None = None, chunk: int = 6) -> dict:
    t0 = time.perf_counter()
    n_sims = int(min(max(n_sims, 100), 20000))
    if team_drop is None:
        drop, n_drop = _team_drop(players)
    else:
        drop, n_drop = float(team_drop), None
    chunks = [players[i:i + chunk] for i in range(0, len(players), chunk)] or [[]]
    m = PitchModel()
    results = []
    async for r in m.forecast_chunk.map.aio(chunks, [horizon_min] * len(chunks), [n_sims] * len(chunks),
                                             [drop] * len(chunks), [i * 1000 for i in range(len(chunks))]):
        results.append(r)
    return {
        "horizon_min": horizon_min,
        "metric": "hsr_m per 5 min",
        "n_sims": n_sims,
        "players": [p for r in results for p in r["players"]],
        "team_second_half_drop": round(drop, 3),
        "team_drop_players": n_drop,
        "gpu": {"containers": len({r["container"] for r in results}), "ms": round((time.perf_counter() - t0) * 1000),
                "gpu_ms_total": round(sum(r["gpu_ms"] for r in results)), "type": _gpu_label(results[0]["gpu"])},
        "method": ("Block bootstrap (blocks of 2) of the player's own 5-minute high-speed-running windows around a "
                   "least-squares linear drift with drift uncertainty, times the team-wide second-half drop for "
                   "future second-half windows when the player has no second-half data yet. Load, not injury."),
    }


@app.function(image=web_image, timeout=300)
async def forecast(players: list, horizon_min: int = 15, n_sims: int = 2000) -> dict:
    return await run_forecast(players, horizon_min, n_sims)


@app.function(image=web_image, timeout=300)
async def whatif(frame: dict, moves: list, n: int = 10000, prev: dict | None = None,
                 attacking: str | None = None) -> dict:
    return await run_whatif(frame, moves, n, prev=prev, attacking=attacking)


# ------------------------------------------------------------------ 3. pundit LLM
# PUNDIT_BACKEND=model_api: Modal Model APIs (pay per token, no cold start). Needs the Modal
#   secret "moment-pundit-api" with MODAL_PROXY_TOKEN_ID, MODAL_PROXY_TOKEN_SECRET, MODEL_API_URL
#   and optionally MODEL_API_MODEL. This is the default.
# PUNDIT_BACKEND=vllm (fallback): self-served Qwen3-8B on an L4 via vLLM (below), called with the same proxy token.

PUNDIT_BACKEND = os.environ.get("PUNDIT_BACKEND", "model_api")
MODEL_API_MODEL = os.environ.get("MODEL_API_MODEL", "deepseek-ai/DeepSeek-V4.1-Flash-1214-Fast")
PUNDIT_SECRETS = [modal.Secret.from_name("moment-pundit-api")]
PUNDIT_ENV = {"PUNDIT_BACKEND": PUNDIT_BACKEND}

MODEL_NAME = "Qwen/Qwen3-8B"
MODEL_REVISION = "b968826d9c46dd6066d109eabc6255188de91218"
VLLM_PORT = 8000
HF_CACHE_PATH = "/root/.cache/huggingface"
hf_cache_vol = modal.Volume.from_name("huggingface-cache", create_if_missing=True)
vllm_cache_vol = modal.Volume.from_name("vllm-cache", create_if_missing=True)

vllm_image = (
    modal.Image.from_registry("nvidia/cuda:12.4.0-devel-ubuntu22.04", add_python="3.11")
    .uv_pip_install("vllm==0.11.2", "huggingface-hub==0.36.0", "requests")
    .env({
        "TORCH_CPP_LOG_LEVEL": "FATAL",
        "HF_HUB_CACHE": HF_CACHE_PATH,
        "HF_XET_HIGH_PERFORMANCE": "1",
    })
)

with vllm_image.imports():
    import requests


def _vllm_wait_ready(proc, timeout=10 * MINUTES):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if (rc := proc.poll()) is not None:
            raise subprocess.CalledProcessError(rc, cmd=proc.args)
        try:
            requests.get(f"http://127.0.0.1:{VLLM_PORT}/health", timeout=5).raise_for_status()
            return
        except Exception:
            time.sleep(3)
    raise TimeoutError("vLLM not ready")


def _vllm_warmup():
    payload = {"model": MODEL_NAME, "max_tokens": 16,
               "messages": [{"role": "user", "content": "Say hello in five words."}],
               "chat_template_kwargs": {"enable_thinking": False}}
    for _ in range(3):
        requests.post(f"http://127.0.0.1:{VLLM_PORT}/v1/chat/completions", json=payload, timeout=60).raise_for_status()


@app.server(
    image=vllm_image,
    gpu="L4",
    memory=32768,
    volumes={HF_CACHE_PATH: hf_cache_vol, "/root/.cache/vllm": vllm_cache_vol},
    min_containers=0,
    max_containers=2,
    scaledown_window=300,
    startup_timeout=20 * MINUTES,
    port=VLLM_PORT,
    exit_grace_period=5,
    target_concurrency=16,
)
class PunditLLM:
    @modal.enter()
    def startup(self):
        cmd = [
            "vllm", "serve", MODEL_NAME,
            "--revision", MODEL_REVISION,
            "--served-model-name", MODEL_NAME,
            "--host", "0.0.0.0", "--port", str(VLLM_PORT),
            "--uvicorn-log-level", "error",
            "--disable-uvicorn-access-log", "--disable-log-requests",
            "--max-model-len", "4096",
            "--gpu-memory-utilization", "0.85",
            "--enforce-eager",  # skip torch.compile + graph capture: faster, more robust boot
            "--quantization", "fp8",  # L4 (Ada) runs FP8: half the weight bytes, faster decode
            "--max-num-seqs", "16",
        ]
        self.process = subprocess.Popen(cmd)
        _vllm_wait_ready(self.process)
        _vllm_warmup()

    @modal.exit()
    def stop(self):
        self.process.terminate()


async def _llm_url():
    try:
        return await PunditLLM.get_url.aio()
    except Exception:
        return await modal.Server.from_name(APP_NAME, "PunditLLM").get_url.aio()


async def _llm_target():
    """(base_url, model, headers, extra payload) for the configured pundit backend."""
    headers = {"Modal-Routing-Affinity-Key": "pundit", "Modal-Key": os.environ["MODAL_PROXY_TOKEN_ID"],
               "Modal-Secret": os.environ["MODAL_PROXY_TOKEN_SECRET"]}
    if PUNDIT_BACKEND == "model_api":
        extra = {"max_tokens": 600, "response_format": {"type": "json_object"},
                 "chat_template_kwargs": {"thinking": False, "enable_thinking": False}}
        return os.environ["MODEL_API_URL"].rstrip("/"), MODEL_API_MODEL, headers, extra
    return (await _llm_url()).rstrip("/"), MODEL_NAME, headers, {"chat_template_kwargs": {"enable_thinking": False}}


async def run_pundit(scene, wait_s: float = 25.0) -> dict:
    import httpx

    import pundit_core as pc

    t0 = time.perf_counter()
    reason, attempts, model = None, 0, None
    try:
        url, model, headers, extra = await _llm_target()
        deadline = time.time() + wait_s
        async with httpx.AsyncClient(timeout=httpx.Timeout(max(5.0, wait_s))) as c:
            while attempts < 2:
                payload = {"model": model, "messages": pc.messages(scene, reason, "response_format" in extra),
                           "max_tokens": 80, "temperature": 0.7 if attempts == 0 else 0.3, **extra}
                r = await c.post(f"{url}/v1/chat/completions", json=payload, headers=headers)
                if r.status_code in (429, 503) and time.time() < deadline:  # booting or rate limited
                    await asyncio.sleep(1.0)
                    continue
                r.raise_for_status()
                attempts += 1
                ch = r.json()["choices"][0]
                text = pc.clean(pc.parse_reply(ch["message"].get("content")))
                ok, refs, reason = pc.check(text, scene)
                if ch.get("finish_reason") == "length":
                    ok, reason = False, "cut off at max_tokens"
                if not text:
                    reason = f"empty (finish_reason={ch.get('finish_reason')})"
                if ok:
                    return {"text": text, "refs": refs, "source": "llm", "backend": PUNDIT_BACKEND,
                            "model": model, "attempts": attempts,
                            "ms": round((time.perf_counter() - t0) * 1000)}
    except Exception as e:  # noqa: BLE001 - any LLM failure falls back to the template
        reason = f"llm error: {type(e).__name__}"
    text, refs = pc.template(scene)
    return {"text": text, "refs": refs, "source": "template", "backend": PUNDIT_BACKEND, "model": "template",
            "attempts": attempts, "fallback_reason": reason,
            "ms": round((time.perf_counter() - t0) * 1000)}


@app.function(image=web_image, timeout=300, secrets=PUNDIT_SECRETS, env=PUNDIT_ENV)
async def pundit(scene, wait_s: float = 25.0) -> dict:
    return await run_pundit(scene, wait_s)


# ------------------------------------------------------------------ 4. HTTP API


@app.function(image=web_image, min_containers=0, max_containers=4, scaledown_window=300, timeout=600,
              secrets=PUNDIT_SECRETS, env=PUNDIT_ENV)
@modal.concurrent(max_inputs=50)
@modal.asgi_app(requires_proxy_auth=True)
def api():
    from fastapi import Body, FastAPI, HTTPException
    from fastapi.middleware.cors import CORSMiddleware

    web = FastAPI(title="moment-models")
    web.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @web.get("/health")
    async def health():
        return {"ok": True, "app": APP_NAME}

    @web.post("/pitch_control")
    async def pitch_control(body: dict = Body(...)):
        """Body: a frame, {"frame": frame, "prev_frame"?: frame}, or {"frames": [frame, ...]}."""
        m = PitchModel()
        if "frames" in body:
            return await m.pitch_control_batch.remote.aio(body["frames"])
        frame = body.get("frame", body)
        if "players" not in frame:
            raise HTTPException(400, "need a frame with players")
        return await m.pitch_control.remote.aio(frame, body.get("prev_frame"), body.get("attacking"))

    @web.post("/whatif")
    async def whatif_ep(body: dict = Body(...)):
        """Body: {frame, moves:[{id,x,y}], n?=10000, prev_frame?, attacking?: "home"|"away"}."""
        if "frame" not in body:
            raise HTTPException(400, "need frame")
        return await run_whatif(body["frame"], body.get("moves") or [], int(body.get("n", 10000)),
                                prev=body.get("prev_frame"), seed=int(body.get("seed", 0)),
                                attacking=body.get("attacking"))

    @web.post("/best_move")
    async def best_move_ep(body: dict = Body(...)):
        """Body: {frame, prev_frame?, attacking?}. Finds the single defender reposition (<= 5 m) that most
        lowers p_concede and returns it with a ghost_run draw object."""
        if "frame" not in body:
            raise HTTPException(400, "need frame")
        return await run_best_move(body["frame"], body.get("prev_frame"), body.get("attacking"),
                                   int(body.get("n_search", 500)), int(body.get("max_players", 8)))

    @web.post("/submc")
    async def submc_ep(body: dict = Body(...)):
        """Body: {match_id: "metrica_g1"|"3943043", t (match seconds), team: "home"|"away", off_id, on_id,
        n_sims?: 20000}."""
        for k in ("match_id", "t", "off_id", "on_id"):
            if k not in body:
                raise HTTPException(400, f"need {k}")
        try:
            return await run_submc(body["match_id"], float(body["t"]), body.get("team"), body["off_id"],
                                   body["on_id"], int(body.get("n_sims", 20000)))
        except KeyError as e:
            raise HTTPException(404, str(e))

    @web.post("/forecast")
    async def forecast_ep(body: dict = Body(...)):
        """Body: {players:[{id, series:[{minute_start, hsr_m, distance_m, sprints}]}], horizon_min?:15, n_sims?:2000,
        team_drop?: float}."""
        if not body.get("players"):
            raise HTTPException(400, "need players")
        return await run_forecast(body["players"], int(body.get("horizon_min", 15)), int(body.get("n_sims", 2000)),
                                  body.get("team_drop"))

    @web.post("/pundit")
    async def pundit_ep(body: dict = Body(...)):
        """Body: {scene: "numbered scene list" | [lines], wait_s?}."""
        return await run_pundit(body.get("scene", ""), float(body.get("wait_s", 25.0)))

    @web.post("/warm")
    async def warm(body: dict = Body(default={})):
        """Spin up GPU containers before the demo. Body: {containers?: 20, pundit?: true}."""
        k = int(min(max(int(body.get("containers", 20)), 1), 20))
        t0 = time.perf_counter()
        out = {}
        if body.get("pundit", True):  # background call keeps the LLM replica booting past the 150 s HTTP limit
            call = await pundit.spawn.aio("#P4 home CB\n#P5 home CB\n#G1 gap #P4-#P5 = 11.4 m", 280.0)
            out["pundit_call_id"] = call.object_id
        ids = set()
        async for c in PitchModel().ping.map.aio([float(body.get("hold_s", 6.0))] * k):
            ids.add(c)
        out.update(gpu_containers=len(ids), ms=round((time.perf_counter() - t0) * 1000))
        return out

    return web


@app.local_entrypoint()
def main(frames_path: str = "../contracts/mock/frames.json"):
    import json

    frames = json.load(open(frames_path))
    f = frames[0]
    m = PitchModel()
    pc = m.pitch_control.remote(f)
    print("pitch control cells", len(pc["cells"]), "first row", pc["cells"][:21])
    b = m.pitch_control_batch.remote(frames[:100])
    print("batch", b["n_frames"], "frames in", b["gpu_ms"], "ms on", b["gpu"])
