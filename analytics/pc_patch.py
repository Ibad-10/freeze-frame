"""Proposed drop-in for models/pc_core.py control_at: goalkeeper control rate x3.

Shaw (LaurieOnTracking, Metrica_PitchControl.default_model_params) sets
lambda_gk = 3 * lambda_def "because they can catch it". With gk=None this is
numerically identical to the current pc_core.control_at.
"""
import torch

from pc_ref import pc_core

GK_FACTOR = 3.0


def control_at(pos, vel, home, valid, ball, pts, dt=0.08, steps=60, gk=None):
    """Home team's probability of controlling a ball played to each point.

    gk: optional [B,N] bool, True for the DEFENDING team's goalkeeper (control rate
    LAMBDA * GK_FACTOR). Shaw gives lambda_gk only through lambda_def, so the keeper of
    the team in possession keeps the normal rate.
    Each player's control hazard is lambda_j * f_j(t), as in Spearman (2018) eq. 3.
    """
    c = pc_core
    r = pos + vel * c.REACT
    tti = c.REACT + torch.cdist(pts, r) / c.VMAX
    tball = (pts - ball[:, None, :]).norm(dim=-1) / c.BALL_SPEED
    w = valid.float() if gk is None else valid.float() * torch.where(gk, GK_FACTOR, 1.0)
    hm = (w * home.float())[:, None, :]
    am = (w * (~home).float())[:, None, :]
    H = torch.zeros_like(tball)
    A = torch.zeros_like(tball)
    for k in range(steps):
        p = torch.sigmoid(((tball + k * dt)[..., None] - tti) * c.PI_SIG)
        ph = (p * hm).sum(-1)
        pa = (p * am).sum(-1)
        tot = ph + pa
        cap = (1.0 - H - A) * (1.0 - torch.exp(-c.LAMBDA * dt * tot))
        fh = ph / tot.clamp_min(1e-9)
        H = H + cap * fh
        A = A + cap * (1.0 - fh)
    return (H + 1e-6) / (H + A + 2e-6)


def gk_flags(frame, ids, attacking=None):
    """Defending keeper = defending player nearest the goal they defend (home attacks right)."""
    team = attacking if attacking in ("home", "away") else pc_core.possession(frame)[0]
    dfn = "away" if team == "home" else "home"
    gx = 105.0 if dfn == "away" else 0.0
    byid = {p["id"]: p for p in frame["players"]}
    cand = [((byid[i]["x"] - gx) ** 2 + (byid[i]["y"] - 34.0) ** 2, k) for k, i in enumerate(ids) if byid[i]["team"] == dfn]
    flags = [False] * len(ids)
    if cand:
        flags[min(cand)[1]] = True
    return flags


def pitch_control_frames(frames, dev=None, prevs=None, attacking=None):
    """The exact replacement sent to models for pc_core.pitch_control_frames."""
    dev = dev or pc_core.device()
    ids, pos, vel, home, valid, ball = pc_core.stack_frames(frames, dev, prevs)
    gk = torch.zeros_like(valid)
    for i, f in enumerate(frames):
        fl = gk_flags(f, ids[i], attacking)
        if fl:
            gk[i, :len(fl)] = torch.tensor(fl, device=dev)
    pts = pc_core.grid_points(dev)[None].expand(len(frames), -1, -1)
    with torch.no_grad():
        c = control_at(pos, vel, home, valid, ball, pts, gk=gk)
    c = c.clamp(0, 1).cpu().tolist()
    return [{"w": pc_core.GRID_W, "h": pc_core.GRID_H, "cells": [round(v, 4) for v in row]} for row in c]


def gk_mask(frame_players, defending, home_attacks_right=True):
    """Flag the defending team's keeper: explicit gk/position field if present, else the
    defending player nearest the centre of the goal they defend."""
    mine = [p.get("team") == defending for p in frame_players]
    flags = [m and (bool(p.get("gk")) or str(p.get("position", "")).upper() in ("GK", "GOALKEEPER"))
             for p, m in zip(frame_players, mine)]
    if any(flags):
        return flags
    gx = 0.0 if (defending == "home") == home_attacks_right else 105.0
    cand = [((p["x"] - gx) ** 2 + (p["y"] - 34.0) ** 2, i) for i, (p, m) in enumerate(zip(frame_players, mine)) if m]
    if cand:
        flags[min(cand)[1]] = True
    return flags
