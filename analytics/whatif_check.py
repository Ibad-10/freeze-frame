"""What-if honesty check: are "before" and "after" driven by the same random numbers?

python whatif_check.py  -> writes whatif_check.json

For the 5 best demo frames in models/fixtures/whatif_scan.json (real Metrica, defender move)
we run models/pc_core.simulate (current) and whatif_patch.simulate (strict common random
numbers) on CPU, and measure:
  - null move: a move that changes nothing must give delta exactly 0 in every rollout;
  - pairing: correlation of per-rollout outcomes before/after, and the variance ratio
    var(after - before) / (var(after) + var(before)) (1 = independent draws, 0 = perfect pairing);
  - delta with a 95% t-interval across batches (the same estimator the API reports).
"""
import json
import math
import os

import torch

import whatif_patch
from pc_ref import HERE, ROOT, pc_core

FIX = os.path.join(ROOT, "models", "fixtures")
# two-sided 97.5% Student t quantiles for df = batches - 1
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
        20: 2.086, 24: 2.064, 29: 2.045, 39: 2.023, 49: 2.010, 99: 1.984}


def t975(df):
    return next((T975[k] for k in sorted(T975) if k >= df), 1.96)


def mean_ci_t(xs):
    k = len(xs)
    m = sum(xs) / k
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (k - 1))
    h = t975(k - 1) * sd / math.sqrt(k)
    return m, [m - h, m + h]


def tensors(frame, prev, moves):
    f = pc_core.apply_moves(frame, moves)
    _, pos, vel, home, valid, ball = pc_core.stack_frames([f], torch.device("cpu"), [prev] if prev else None)
    return pos[0], vel[0], home[0], valid[0], ball[0]


def paired(sim, frame, prev, moves, att_home, n, seed):
    with torch.no_grad():
        vb, _ = sim(*tensors(frame, prev, []), n, seed, att_home, torch.device("cpu"))
        va, _ = sim(*tensors(frame, prev, moves), n, seed, att_home, torch.device("cpu"))
    return vb, va


def pairing_stats(vb, va):
    d = va - vb
    denom = float(va.var() + vb.var())
    corr = float(torch.corrcoef(torch.stack([vb, va]))[0, 1]) if float(vb.std()) > 0 and float(va.std()) > 0 else float("nan")
    return {"corr": round(corr, 4), "var_ratio": round(float(d.var()) / denom, 4) if denom > 0 else None,
            "identical_rollouts": round(float((d == 0).float().mean()), 4)}


def null_move(frame, att):
    """Move a defender to where they already are (a no-op that still goes through apply_moves)."""
    p = next(q for q in frame["players"] if q["team"] != att and q.get("x") is not None)
    return [{"id": p["id"], "x": p["x"], "y": p["y"]}]


def run(n_frames=5, batches=20, batch=500):
    scan = json.load(open(os.path.join(FIX, "whatif_scan.json")))
    frames = {round(it["frame"]["t"], 2): it for it in json.load(open(os.path.join(FIX, "real_frames.json")))}
    out = []
    for s in scan[:n_frames]:
        it = frames[round(s["t"], 2)]
        f, prev, att = it["frame"], it["prev_frame"], s["attacking"]
        row = {"label": s["label"], "t": s["t"], "moves": s["moves"]}
        for name, sim in (("current", pc_core.simulate), ("strict_crn", whatif_patch.simulate)):
            vb, va = paired(sim, f, prev, null_move(f, att), att == "home", batch, 7)
            null_abs = float((va - vb).abs().max())
            vb, va = paired(sim, f, prev, s["moves"], att == "home", batch, 7)
            stats = pairing_stats(vb, va)
            deltas, befores, afters = [], [], []
            for b in range(batches):
                vb, va = paired(sim, f, prev, s["moves"], att == "home", batch, b)
                deltas.append(float((va - vb).mean()))
                befores.append(float(vb.mean()))
                afters.append(float(va.mean()))
            m, ci = mean_ci_t(deltas)
            mi_b, ci_b = mean_ci_t(befores)
            mi_a, ci_a = mean_ci_t(afters)
            row[name] = {"null_move_max_abs_delta": round(null_abs, 6), **stats,
                         "before": round(mi_b, 4), "after": round(mi_a, 4), "delta": round(m, 4),
                         "delta_ci95_t": [round(c, 4) for c in ci], "delta_ci_halfwidth": round((ci[1] - ci[0]) / 2, 4),
                         "unpaired_ci_halfwidth": round(t975(batches - 1) * math.sqrt(
                             (sum((x - mi_b) ** 2 for x in befores) + sum((x - mi_a) ** 2 for x in afters)) / (batches - 1) / batches), 4)}
        out.append(row)
        print(row["label"], {k: (row[k]["delta"], row[k]["delta_ci95_t"], row[k]["var_ratio"]) for k in ("current", "strict_crn")})
    res = {"n_frames": len(out), "batches": batches, "batch": batch, "rows": out}
    with open(os.path.join(HERE, "whatif_check.json"), "w") as fh:
        json.dump(res, fh, indent=1)
    return res


if __name__ == "__main__":
    run()
