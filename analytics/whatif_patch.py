"""Proposed drop-in for models/pc_core.simulate: strict common random numbers.

pc_core.simulate already seeds "before" and "after" with the same seed, but the pass branch
`if bool(passing.any()):` draws its multinomial + rand only when someone passes, so the two
streams drift apart after the first step where one scenario passes and the other doesn't.
Here every step draws the same tensors in the same order whatever happens, and the pass
receiver is drawn by inverse-CDF from a pre-drawn uniform, so rollout i in "before" and
rollout i in "after" see identical noise. The behaviour model is unchanged. (The early
`break` is harmless: once every rollout has ended, later draws cannot change anything.)
"""
import torch

from pc_ref import pc_core

VMAX, PITCH_W, PITCH_H = pc_core.VMAX, pc_core.PITCH_W, pc_core.PITCH_H


def simulate(pos0, vel0, home, valid, ball0, R, seed, att_home, dev, steps=20, dt=0.5, ball_only=False):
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
        # every random number for this step, drawn up front in a fixed order
        z_run, z_ang, z_spd = randn(R, N, 2), randn(R), randn(R)
        u_vmax, u_tackle, u_shot, u_pass, u_recv, u_ok = rand(R, N, 1), rand(R), rand(R), rand(R), rand(R), rand(R)

        ball = P[ar, carrier]
        newP = P + (run_v + 0.6 * z_run) * dt
        to_goal = goal[None] - ball
        ang = torch.atan2(to_goal[:, 1], to_goal[:, 0]) + 0.45 * z_ang
        spd = (3.0 + 1.0 * z_spd).clamp(0.5, VMAX)
        newP[ar, carrier] = ball + torch.stack([torch.cos(ang), torch.sin(ang)], -1) * (spd * dt)[:, None]

        if not ball_only:
            Dm = torch.cdist(P, P)
            Dm = torch.where(att[None, None, :], Dm, inf)
            near = Dm.argmin(-1)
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
            vmax = VMAX * (0.5 if s == 0 else 1.0) * (0.75 + 0.25 * u_vmax)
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

        p_tackle = 0.35 * (1.0 - dmin / 2.0).clamp(0, 1)
        alive = alive & ~(u_tackle < p_tackle)

        x = pc_core.xg(ball, goal_x)
        press = (1.0 - dmin / 3.0).clamp(0, 1)
        p_shot = ((x - 0.02) * 4.0).clamp(0, 0.8)
        shoot = alive & (u_shot < p_shot)
        value = torch.where(shoot, x * (1.0 - 0.5 * press), value)
        shots = shots | shoot
        alive = alive & ~shoot

        if not ball_only:
            passing = alive & (u_pass < 0.15 + 0.35 * press)
            if bool(passing.any()):  # skipping the maths is fine: the draws above were already taken
                ctrl = pc_core.control_at(P, zeros_v, home_b, valid_b, ball, P, dt=0.2, steps=16)
                actl = ctrl if att_home else 1.0 - ctrl
                prog = (P[..., 0] - ball[:, None, 0]) * fwd
                w = actl * torch.exp((prog / 10.0).clamp(-5, 5)) * att[None].float()
                w[ar, carrier] = 0.0
                cw = (w + 1e-9).cumsum(-1)
                recv = (cw < u_recv[:, None] * cw[:, -1:]).sum(-1).clamp(max=N - 1)
                pd = (P[ar, recv] - ball).norm(dim=-1)
                ok = u_ok < actl[ar, recv] * torch.exp(-pd / 50.0) * (1.0 - 0.5 * press)
                carrier = torch.where(passing & ok, recv, carrier)
                alive = alive & ~(passing & ~ok)
        if not bool(alive.any()):
            break
    return value, shots
