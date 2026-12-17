"""Pitch control and Monte Carlo what-if rollouts, vectorised in torch.

Runs on CPU or GPU. All coordinates are pitch metres: x 0..105 left to right,
y 0..68 top to bottom. Home attacks to the right (goal at x=105).
"""
import math

import torch

PITCH_W, PITCH_H = 105.0, 68.0
GRID_W, GRID_H = 21, 14

# Spearman (2018) / Shaw-style parameters
VMAX = 5.0  # m/s, player max speed
REACT = 0.7  # s, reaction time
SIGMA = 0.45  # s, uncertainty in arrival time
LAMBDA = 4.3  # 1/s, control rate once a player is at the ball
BALL_SPEED = 15.0  # m/s, average pass speed
GK_FACTOR = 3.0  # Shaw/LaurieOnTracking: lambda_gk = 3 * lambda_def (keepers can catch the ball)
PI_SIG = math.pi / (math.sqrt(3.0) * SIGMA)

GOAL_HALF = 3.66  # m, half the goal mouth


def device():
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


# ---------------------------------------------------------------- frames -> tensors

def apply_moves(frame, moves):
    if not moves:
        return frame
    mv = {m["id"]: m for m in moves}
    players = []
    for p in frame["players"]:
        if p["id"] in mv:
            p = {**p, "x": float(mv[p["id"]]["x"]), "y": float(mv[p["id"]]["y"]), "vx": 0.0, "vy": 0.0, "moved": True}
        players.append(p)
    return {**frame, "players": players}


def frame_arrays(frame, prev=None):
    """Return ids, pos [N,2], vel [N,2], home [N] (bool), ball [2] as python lists."""
    prev_pos, dt = {}, None
    if prev:
        dt = float(frame.get("t", 0)) - float(prev.get("t", 0))
        prev_pos = {p["id"]: (p["x"], p["y"]) for p in prev["players"] if p.get("x") is not None}
    ids, pos, vel, home = [], [], [], []
    for p in frame["players"]:
        if p.get("x") is None or p.get("team") not in ("home", "away"):
            continue
        ids.append(p["id"])
        pos.append([float(p["x"]), float(p["y"])])
        if p.get("vx") is not None and p.get("vy") is not None:
            v = [float(p["vx"]), float(p["vy"])]
        elif p["id"] in prev_pos and dt and dt > 0:
            px, py = prev_pos[p["id"]]
            v = [(p["x"] - px) / dt, (p["y"] - py) / dt]
        else:
            v = [0.0, 0.0]
        sp = math.hypot(*v)
        if sp > VMAX * 2:  # tracking glitch guard
            v = [v[0] * VMAX / sp, v[1] * VMAX / sp]
        vel.append(v)
        home.append(p["team"] == "home")
    b = frame.get("ball") or {}
    ball = [float(b.get("x", PITCH_W / 2) or PITCH_W / 2), float(b.get("y", PITCH_H / 2) or PITCH_H / 2)]
    return ids, pos, vel, home, ball


def stack_frames(frames, dev, prevs=None):
    """Pad a list of frames to tensors [B,N,2] etc. with a validity mask."""
    arrs = [frame_arrays(f, (prevs or [None] * len(frames))[i]) for i, f in enumerate(frames)]
    B, N = len(arrs), max(1, max(len(a[0]) for a in arrs))
    pos = torch.zeros(B, N, 2)
    vel = torch.zeros(B, N, 2)
    home = torch.zeros(B, N, dtype=torch.bool)
    valid = torch.zeros(B, N, dtype=torch.bool)
    ball = torch.zeros(B, 2)
    for i, (ids, p, v, h, b) in enumerate(arrs):
        n = len(ids)
        if n:
            pos[i, :n] = torch.tensor(p)
            vel[i, :n] = torch.tensor(v)
            home[i, :n] = torch.tensor(h)
            valid[i, :n] = True
        ball[i] = torch.tensor(b)
    return [a[0] for a in arrs], pos.to(dev), vel.to(dev), home.to(dev), valid.to(dev), ball.to(dev)


def grid_points(dev):
    xs = (torch.arange(GRID_W, device=dev, dtype=torch.float32) + 0.5) * PITCH_W / GRID_W
    ys = (torch.arange(GRID_H, device=dev, dtype=torch.float32) + 0.5) * PITCH_H / GRID_H
    gy, gx = torch.meshgrid(ys, xs, indexing="ij")  # row-major from the top-left
    return torch.stack([gx.reshape(-1), gy.reshape(-1)], dim=-1)  # [H*W, 2]


# ---------------------------------------------------------------- pitch control

def control_at(pos, vel, home, valid, ball, pts, dt=0.08, steps=60, gk=None):
    """Home team's probability of controlling a ball played to each point.

    pos, vel: [B,N,2]; home, valid: [B,N]; ball: [B,2]; pts: [B,Q,2].
    Time to intercept = reaction + straight-line run at VMAX from the position
    after the reaction time. Arrival uncertainty is logistic (sigma). Control is
    integrated from the moment the ball arrives (ball at BALL_SPEED), as in
    Spearman (2018), using an exact exponential step for stability.
    gk: optional [B,N] bool, True for the defending team's keeper (control rate x GK_FACTOR).
    Returns [B,Q] in 0..1.
    """
    r = pos + vel * REACT
    tti = REACT + torch.cdist(pts, r) / VMAX  # [B,Q,N]
    tball = (pts - ball[:, None, :]).norm(dim=-1) / BALL_SPEED  # [B,Q]
    w = valid.float() if gk is None else valid.float() * torch.where(gk, GK_FACTOR, 1.0)
    hm = (w * home.float())[:, None, :]
    am = (w * (~home).float())[:, None, :]
    H = torch.zeros_like(tball)
    A = torch.zeros_like(tball)
    for k in range(steps):
        p = torch.sigmoid(((tball + k * dt)[..., None] - tti) * PI_SIG)
        ph = (p * hm).sum(-1)
        pa = (p * am).sum(-1)
        tot = ph + pa
        cap = (1.0 - H - A) * (1.0 - torch.exp(-LAMBDA * dt * tot))
        fh = ph / tot.clamp_min(1e-9)
        H = H + cap * fh
        A = A + cap * (1.0 - fh)
    return (H + 1e-6) / (H + A + 2e-6)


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


# ---------------------------------------------------------------- xG

def xg(ball, goal_x):
    """Logistic xG fitted on 5,388 StatsBomb open-data open-play shots (analytics/xg_coef.json), foot shot.
    Held-out WC 2022: AUC 0.784, Brier 0.085 (StatsBomb's own xG: 0.817 / 0.077).
    logit = -1.53436 + 1.55834 * angle(rad) - 0.10128 * distance(m). ball: [...,2]
    """
    dx = (goal_x - ball[..., 0]).abs()
    dy = ball[..., 1] - PITCH_H / 2
    dist = torch.sqrt(dx * dx + dy * dy).clamp_min(0.5)
    a1 = torch.atan2(dy + GOAL_HALF, dx)
    a2 = torch.atan2(dy - GOAL_HALF, dx)
    angle = (a1 - a2).abs().clamp(0, math.pi)
    return torch.sigmoid(-1.53436 + 1.55834 * angle - 0.10128 * dist)


# ---------------------------------------------------------------- possession

def possession(frame):
    """Team of the outfield player nearest the ball and that player's id."""
    ids, pos, _, home, ball = frame_arrays(frame)
    best, bd = None, 1e9
    for i, p in enumerate(pos):
        d = math.hypot(p[0] - ball[0], p[1] - ball[1])
        if d < bd:
            best, bd = i, d
    if best is None:
        return "home", None
    return ("home" if home[best] else "away"), ids[best]


# ---------------------------------------------------------------- Monte Carlo rollouts

def simulate(pos0, vel0, home, valid, ball0, R, seed, att_home, dev,
             steps=20, dt=0.5, ball_only=False):
    """R rollouts of the next steps*dt seconds. Returns per-rollout xG-weighted
    shot value [R] (0 when the move ends without a shot) and shot flags [R].

    pos0, vel0: [N,2]; home, valid: [N]; ball0: [2]. Attackers = team in possession.
    """
    g = torch.Generator(device=dev)
    g.manual_seed(int(seed))

    def randn(*s):
        return torch.randn(*s, generator=g, device=dev)

    def rand(*s):
        return torch.rand(*s, generator=g, device=dev)

    N = pos0.shape[0]
    att = (home if att_home else ~home) & valid
    dfn = (~att) & valid
    goal_x = PITCH_W if att_home else 0.0
    fwd = 1.0 if att_home else -1.0
    goal = torch.tensor([goal_x, PITCH_H / 2], device=dev)
    inf = torch.tensor(float("inf"), device=dev)
    ar = torch.arange(R, device=dev)

    d0 = torch.where(att, (pos0 - ball0).norm(dim=-1), inf)
    c0 = int(torch.argmin(d0))
    P = pos0[None].repeat(R, 1, 1).clone()
    P[:, c0] = ball0
    carrier = torch.full((R,), c0, device=dev, dtype=torch.long)
    dg = torch.where(dfn, (pos0 - goal).norm(dim=-1), inf)
    gk = int(torch.argmin(dg)) if bool(dfn.any()) else -1
    gkm = torch.zeros(N, dtype=torch.bool, device=dev)
    if gk >= 0:
        gkm[gk] = True
    gk_b = gkm[None].expand(R, -1)

    # each attacker's run for this future: forward drift + lateral noise, plus current momentum
    run_v = torch.stack([fwd * (1.5 + 1.5 * randn(R, N)), 1.5 * randn(R, N)], dim=-1) + 0.5 * vel0[None]
    sp = run_v.norm(dim=-1, keepdim=True).clamp_min(1e-6)
    run_v = run_v * (sp.clamp(max=VMAX) / sp)

    value = torch.zeros(R, device=dev)
    shots = torch.zeros(R, dtype=torch.bool, device=dev)
    alive = torch.ones(R, dtype=torch.bool, device=dev)
    attm = att[None, :, None]
    zeros_v = torch.zeros_like(P)
    home_b = home[None].expand(R, -1)
    valid_b = valid[None].expand(R, -1)

    for s in range(steps):
        ball = P[ar, carrier]
        # attackers: runs with noise
        newP = P + (run_v + 0.6 * randn(R, N, 2)) * dt
        # carrier dribbles towards goal with angular noise
        to_goal = goal[None] - ball
        ang = torch.atan2(to_goal[:, 1], to_goal[:, 0]) + 0.45 * randn(R)
        spd = (3.0 + 1.0 * randn(R)).clamp(0.5, VMAX)
        newP[ar, carrier] = ball + torch.stack([torch.cos(ang), torch.sin(ang)], -1) * (spd * dt)[:, None]

        if not ball_only:
            # defenders: goal-side of nearest attacker; nearest outfield defender presses the ball; GK holds
            Dm = torch.cdist(P, P)
            Dm = torch.where(att[None, None, :], Dm, inf)
            near = Dm.argmin(-1)  # [R,N]
            tgt = torch.gather(P, 1, near[..., None].expand(-1, -1, 2))
            gdir = goal[None, None] - tgt
            tgt = tgt + 2.0 * gdir / gdir.norm(dim=-1, keepdim=True).clamp_min(1e-6)
            db = torch.where(dfn[None], (P - ball[:, None]).norm(dim=-1), inf)
            if gk >= 0:
                db[:, gk] = inf
                bdir = ball - goal[None]
                tgt[:, gk] = goal[None] + 4.0 * bdir / bdir.norm(dim=-1, keepdim=True).clamp_min(1e-6)
            presser = db.argmin(-1)
            tgt[ar, presser] = ball
            mv = tgt - P
            dist = mv.norm(dim=-1, keepdim=True).clamp_min(1e-6)
            vmax = VMAX * (0.5 if s == 0 else 1.0) * (0.75 + 0.25 * rand(R, N, 1))  # reaction on first step
            stepd = torch.minimum(dist, vmax * dt)
            newD = P + mv / dist * stepd
            newP = torch.where(attm, newP, newD)

        newP[..., 0].clamp_(0, PITCH_W)
        newP[..., 1].clamp_(0, PITCH_H)
        P = torch.where(alive[:, None, None], newP, P)
        ball = P[ar, carrier]

        if ball_only:
            dmin = torch.full((R,), 99.0, device=dev)
        else:
            dmin = torch.where(dfn[None], (P - ball[:, None]).norm(dim=-1), inf).min(-1).values

        # tackle / interception by the nearest defender
        p_tackle = 0.35 * (1.0 - dmin / 2.0).clamp(0, 1)
        alive = alive & ~(rand(R) < p_tackle)

        # shot
        x = xg(ball, goal_x)
        press = (1.0 - dmin / 3.0).clamp(0, 1)
        p_shot = ((x - 0.02) * 4.0).clamp(0, 0.8)
        shoot = alive & (rand(R) < p_shot)
        value = torch.where(shoot, x * (1.0 - 0.5 * press), value)
        shots = shots | shoot
        alive = alive & ~shoot

        # pass, weighted by the attackers' pitch control at each team-mate and forward progress
        if not ball_only:
            passing = alive & (rand(R) < 0.15 + 0.35 * press)  # pressure forces the pass
            if bool(passing.any()):
                ctrl = control_at(P, zeros_v, home_b, valid_b, ball, P, dt=0.2, steps=16, gk=gk_b)
                actl = ctrl if att_home else 1.0 - ctrl
                prog = (P[..., 0] - ball[:, None, 0]) * fwd
                w = actl * torch.exp((prog / 10.0).clamp(-5, 5)) * att[None].float()
                w[ar, carrier] = 0.0
                recv = torch.multinomial(w + 1e-9, 1, generator=g).squeeze(-1)
                pd = (P[ar, recv] - ball).norm(dim=-1)
                ok = rand(R) < actl[ar, recv] * torch.exp(-pd / 50.0) * (1.0 - 0.5 * press)  # hurried pass
                carrier = torch.where(passing & ok, recv, carrier)
                alive = alive & ~(passing & ~ok)
        if not bool(alive.any()):
            break
    return value, shots


def rollout_batch(frame, moves, n, seed, prev=None, dev=None, attacking=None):
    """Run n rollouts before and after the moves with common random numbers,
    plus a ball-only baseline. Returns sums so batches can be combined.
    attacking: "home"/"away" to override the nearest-player possession guess."""
    dev = dev or device()
    team = attacking if attacking in ("home", "away") else possession(frame)[0]
    att_home = team == "home"
    out = {}
    for key, f in (("before", frame), ("after", apply_moves(frame, moves))):
        _, pos, vel, home, valid, ball = stack_frames([f], dev, [prev] if prev else None)
        with torch.no_grad():
            v, sh = simulate(pos[0], vel[0], home[0], valid[0], ball[0], n, seed, att_home, dev)
        out[key] = {"sum": float(v.sum()), "sumsq": float((v * v).sum()), "shots": int(sh.sum())}
        if key == "before":
            with torch.no_grad():
                vb, _ = simulate(pos[0], vel[0], home[0], valid[0], ball[0], n, seed, att_home, dev, ball_only=True)
            out["baseline"] = {"sum": float(vb.sum())}
    out["n"] = n
    out["attacking"] = team
    return out


# ---------------------------------------------------------------- fatigue / load forecast

def forecast_player(p, horizon_min=15, n_sims=2000, seed=0, drop=1.0, dev=None, window=5, block=2):
    """Block bootstrap of the player's own 5-minute hsr windows around a fitted linear drift,
    with the team-wide second-half drop applied to future first-to-second-half windows."""
    dev = dev or device()
    s = []
    for w in sorted(p.get("series") or [], key=lambda w: (w["minute_start"], w.get("period", 0))):
        on = w.get("minutes_on")
        if on is not None and on < 2.0:  # too short to be a fair 5-minute window
            continue
        scale = window / on if on else 1.0  # partial windows -> per-5-minute rate
        s.append({**w, "hsr_m": float(w["hsr_m"]) * scale})
    k = len(s)
    steps = max(1, int(round(horizon_min / window)))
    out = {"id": p.get("id"), "n_sims": n_sims, "n_windows": k}
    if k == 0:
        return {**out, "p10": None, "p50": None, "p90": None, "below_80pct_at_min": None, "note": "no data"}
    y = torch.tensor([float(w["hsr_m"]) for w in s], device=dev)
    i = torch.arange(k, device=dev, dtype=torch.float32)
    if k >= 3:
        im = i.mean()
        b = ((i - im) * (y - y.mean())).sum() / ((i - im) ** 2).sum()
        a = y.mean() - b * im
        res = y - (a + b * i)
        se_b = torch.sqrt((res ** 2).sum() / (k - 2) / ((i - im) ** 2).sum())
    else:
        b = torch.tensor(0.0, device=dev)
        a = y.mean()
        res = y - a
        se_b = torch.tensor(0.0, device=dev)
    g = torch.Generator(device=dev)
    g.manual_seed(int(seed))
    bs = torch.randn(n_sims, generator=g, device=dev) * se_b + b  # drift uncertainty
    nblk = math.ceil(steps / block)
    starts = torch.randint(0, k, (n_sims, nblk), generator=g, device=dev)
    idx = (starts[..., None] + torch.arange(block, device=dev)).reshape(n_sims, -1)[:, :steps] % k  # circular blocks
    last = s[-1]["minute_start"]
    fut_min = [last + window * (j + 1) for j in range(steps)]
    has_h2 = any(w["minute_start"] >= 45 for w in s)
    mult = torch.tensor([drop if (m >= 45 and not has_h2) else 1.0 for m in fut_min], device=dev)
    fut_i = torch.arange(k, k + steps, device=dev, dtype=torch.float32)
    trend = a + bs[:, None] * fut_i[None]
    sims = ((trend + res[idx]) * mult[None]).clamp_min(0)
    q = torch.quantile(sims, torch.tensor([0.1, 0.5, 0.9], device=dev), dim=0).cpu().tolist()
    base = [float(w["hsr_m"]) for w in s if w["minute_start"] < 15]
    base15 = sum(base) / len(base) if base else None
    below = None
    if base15:
        for m, v in zip(fut_min, q[1]):
            if v < 0.8 * base15:
                below = m
                break
    r = lambda xs: [round(v, 1) for v in xs]
    return {**out, "window_starts": fut_min, "p10": r(q[0]), "p50": r(q[1]), "p90": r(q[2]),
            "baseline_first15": round(base15, 1) if base15 else None, "below_80pct_at_min": below,
            "drift_per_window": round(float(b), 2), "second_half_drop_applied": [float(x) != 1.0 for x in mult.tolist()]}


# ---------------------------------------------------------------- best move search (ghost runs)

def candidate_moves(frame, pid, radii=(2.5, 5.0), n_dir=8):
    p = next(q for q in frame["players"] if q["id"] == pid)
    out = []
    for r in radii:
        for k in range(n_dir):
            a = 2 * math.pi * k / n_dir
            x = min(max(p["x"] + r * math.cos(a), 0.0), PITCH_W)
            y = min(max(p["y"] + r * math.sin(a), 0.0), PITCH_H)
            out.append({"id": pid, "x": round(x, 2), "y": round(y, 2)})
    return out


def eval_player_moves(frame, pid, n, seed, prev=None, attacking=None, dev=None):
    """p_concede for the current shape and for each candidate move of one player, same random numbers."""
    dev = dev or device()
    team = attacking if attacking in ("home", "away") else possession(frame)[0]
    att_home = team == "home"
    cands = candidate_moves(frame, pid)
    frames = [frame] + [apply_moves(frame, [m]) for m in cands]
    vals = []
    for f in frames:
        _, pos, vel, home, valid, ball = stack_frames([f], dev, [prev] if prev else None)
        with torch.no_grad():
            v, _ = simulate(pos[0], vel[0], home[0], valid[0], ball[0], n, seed, att_home, dev)
        vals.append(float(v.mean()))
    return {"id": pid, "base": vals[0], "moves": [{**m, "p_concede": vals[i + 1]} for i, m in enumerate(cands)],
            "attacking": team}


# ---------------------------------------------------------------- substitution Monte Carlo

def submc_batch(rate_before, rate_after, xg_pool, minutes, n, seed, dev=None):
    """Rest-of-match chance creation as a Poisson process, simulated by thinning so before and after
    share every random number. Returns per-batch counts of sims with at least one goal."""
    dev = dev or device()
    g = torch.Generator(device=dev)
    g.manual_seed(int(seed))
    rmax = max(rate_before, rate_after, 1e-9)
    lam = rmax * max(minutes, 0.0)
    kmax = int(lam + 6 * math.sqrt(lam + 1) + 10)
    K = torch.poisson(torch.full((n,), lam, device=dev), generator=g)
    slot = torch.arange(kmax, device=dev)[None].expand(n, -1)
    present = slot < K[:, None]
    u_keep = torch.rand(n, kmax, generator=g, device=dev)
    pool = torch.tensor(xg_pool, device=dev, dtype=torch.float32)
    xgs = pool[torch.randint(0, len(xg_pool), (n, kmax), generator=g, device=dev)]
    goal = torch.rand(n, kmax, generator=g, device=dev) < xgs
    sb = (present & (u_keep < rate_before / rmax) & goal).any(-1)
    sa = (present & (u_keep < rate_after / rmax) & goal).any(-1)
    return {"n": n, "before": int(sb.sum()), "after": int(sa.sum())}
