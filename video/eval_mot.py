"""Score pipeline rows against MOT ground-truth boxes (frame,id,x,y,w,h in pixels, x/y = top-left).

    .venv/Scripts/python eval_mot.py out/soccertrack_118577_rows.parquet clips/st_mot_118577.txt
"""
import json
import sys

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

IOU = 0.5


def iou_matrix(a, b):
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = lambda r: (r[:, 2] - r[:, 0]) * (r[:, 3] - r[:, 1])
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def score(rows, truth_path):
    """Share of ground-truth boxes we found (IoU > 0.5), how many of our boxes are real, and how often an id changes."""
    gt = pd.read_csv(truth_path, header=None, usecols=range(6), names=["frame", "id", "x", "y", "w", "h"])
    pred = rows[rows.team != "ball"]
    frames = sorted(set(pred.frame.unique()))
    gt = gt[gt.frame.isin(frames)]
    pred_by, gt_by = dict(tuple(pred.groupby("frame"))), dict(tuple(gt.groupby("frame")))
    matched = matched_players = 0
    last, switches, team_votes, foot_err = {}, 0, {}, []
    for f in frames:
        g, p = gt_by.get(f), pred_by.get(f)
        if g is None or p is None:
            continue
        gb = np.stack([g.x, g.y, g.x + g.w, g.y + g.h], axis=1)
        pb = np.stack([p.px - p.bw / 2, p.py - p.bh, p.px + p.bw / 2, p.py], axis=1)
        iou = iou_matrix(gb, pb)
        gi, pi = linear_sum_assignment(-iou)
        for i, j in zip(gi, pi):
            if iou[i, j] <= IOU:
                continue
            matched += 1
            gid, row = int(g.id.iloc[i]), p.iloc[j]
            matched_players += row.team in ("home", "away")
            if gid in last and last[gid] != row.player_id:
                switches += 1
            last[gid] = row.player_id
            team_votes.setdefault(gid, []).append(row.team)
            foot_err.append(float(np.hypot(row.px - (gb[i, 0] + gb[i, 2]) / 2, row.py - gb[i, 3])))
    players = int(pred.team.isin(["home", "away"]).sum())
    purity = [max(v.count(t) for t in set(v)) / len(v) for v in team_votes.values()]
    return {
        "truth": "SoccerTrack v2 MOT ground-truth boxes",
        "iou_threshold": IOU,
        "frames_scored": len(frames),
        "truth_boxes": int(len(gt)),
        "truth_boxes_matched": int(matched),
        "recall": round(matched / max(len(gt), 1), 4),
        "our_player_boxes": players,
        "precision_players": round(matched_players / max(players, 1), 4),
        "id_switches": int(switches),
        "truth_players": int(gt.id.nunique()),
        "team_label_consistency": round(float(np.mean(purity)), 4) if purity else None,
        "median_foot_error_px": round(float(np.median(foot_err)), 1) if foot_err else None,
    }


if __name__ == "__main__":
    print(json.dumps(score(pd.read_parquet(sys.argv[1]), sys.argv[2]), indent=1))
