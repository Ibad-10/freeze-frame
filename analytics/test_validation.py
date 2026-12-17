"""Validation tests. Run: analytics/.venv/Scripts/python -m pytest analytics/test_validation.py -q

Fast unit tests run on synthetic inputs with the real code (pc_core, Shaw's reference, our fits).
Artifact tests read the JSON written by pc_check.py, xg_fit.py, whatif_check.py and phys_check.py
and fail if a published number drifts outside its stated tolerance.
"""
import json
import math
import os

import numpy as np
import pandas as pd
import pytest
import torch

import inbox_post
import pc_patch
import phys_check
import whatif_check
import xg_fit
from pc_ref import HERE, pc_core, shaw_pc


def art(name):
    path = os.path.join(HERE, name)
    if not os.path.exists(path):
        pytest.skip(f"{name} not built yet")
    return json.load(open(path))


# ----------------------------------------------------------------- pitch control

def random_frame(seed, B=3, N=22, Q=40):
    g = torch.Generator().manual_seed(seed)
    pos = torch.rand(B, N, 2, generator=g) * torch.tensor([105.0, 68.0])
    vel = (torch.rand(B, N, 2, generator=g) - 0.5) * 8
    home = torch.zeros(B, N, dtype=torch.bool)
    home[:, : N // 2] = True
    valid = torch.ones(B, N, dtype=torch.bool)
    ball = torch.rand(B, 2, generator=g) * torch.tensor([105.0, 68.0])
    pts = torch.rand(B, Q, 2, generator=g) * torch.tensor([105.0, 68.0])
    return pos, vel, home, valid, ball, pts


def test_patch_without_gk_is_identical_to_pc_core():
    args = random_frame(1)
    assert torch.equal(pc_patch.control_at(*args), pc_core.control_at(*args))


def test_gk_factor_only_helps_the_keepers_team_near_him():
    pos, vel, home, valid, ball, pts = random_frame(2, B=1)
    pos[0, 0] = torch.tensor([3.0, 34.0])  # home keeper on his line
    gk = torch.zeros_like(valid)
    gk[0, 0] = True
    near = torch.tensor([[[6.0, 34.0], [8.0, 30.0]]])
    far = torch.tensor([[[90.0, 10.0]]])
    for q in (near, far):
        a = pc_core.control_at(pos, vel, home, valid, ball, q)
        b = pc_patch.control_at(pos, vel, home, valid, ball, q, gk=gk)
        assert (b >= a - 1e-6).all()
    assert float(pc_patch.control_at(pos, vel, home, valid, ball, far, gk=gk) - pc_core.control_at(pos, vel, home, valid, ball, far)) < 0.01


def shaw_players(pos, vel, team, params):
    row = {}
    for i, ((x, y), (vx, vy)) in enumerate(zip(pos, vel)):
        row.update({f"{team}_{i + 1}_x": x, f"{team}_{i + 1}_y": y, f"{team}_{i + 1}_vx": vx, f"{team}_{i + 1}_vy": vy})
    return shaw_pc.initialise_players(pd.Series(row), team, params, "1")


def test_pc_core_matches_shaw_reference_on_synthetic_frame():
    """Run Shaw's own calculate_pitch_control_at_target and pc_core on the same 22 players."""
    rng = np.random.default_rng(3)
    hp_ = rng.uniform([-50, -32], [50, 32], (11, 2)); hv = rng.uniform(-3, 3, (11, 2))
    ap_ = rng.uniform([-50, -32], [50, 32], (11, 2)); av = rng.uniform(-3, 3, (11, 2))
    params = dict(shaw_pc.default_model_params())
    params["lambda_gk"] = params["lambda_def"]
    hp, ap = shaw_players(hp_, hv, "Home", params), shaw_players(ap_, av, "Away", params)
    ball = np.array([0.0, 0.0])
    pts = pc_core.grid_points(torch.device("cpu")).numpy()
    tg = np.stack([pts[:, 0] - 52.5, 34.0 - pts[:, 1]], -1)
    ref = np.array([shaw_pc.calculate_pitch_control_at_target(t, hp, ap, ball, params)[0] for t in tg])
    to_ours = lambda a: [[x + 52.5, 34.0 - y] for x, y in a]
    pos = torch.tensor([to_ours(np.r_[hp_, ap_])], dtype=torch.float32)
    vel = torch.tensor([[[vx, -vy] for vx, vy in np.r_[hv, av]]], dtype=torch.float32)
    home = torch.tensor([[True] * 11 + [False] * 11])
    ours = pc_core.control_at(pos, vel, home, torch.ones_like(home), torch.tensor([[52.5, 34.0]]),
                              torch.tensor(pts, dtype=torch.float32)[None])[0].numpy()
    assert np.abs(ours - ref).mean() < 0.01
    assert np.abs(ours - ref).max() < 0.08


def test_models_pitch_control_frames_matches_validated_patch():
    """Once models applied the GK patch, its pitch_control_frames must equal the version validated here."""
    fx = json.load(open(os.path.join(whatif_check.FIX, "real_frames.json")))[:4]
    fr, pv = [x["frame"] for x in fx], [x["prev_frame"] for x in fx]
    a = pc_core.pitch_control_frames(fr, torch.device("cpu"), pv)
    b = pc_patch.pitch_control_frames(fr, torch.device("cpu"), pv)
    if "gk" not in pc_core.control_at.__code__.co_varnames:
        pytest.skip("models has not applied the GK patch yet")
    assert all(x["cells"] == y["cells"] for x, y in zip(a, b))


def test_models_xg_uses_fitted_coefficients():
    c = art("xg_coef.json")["all_data_fit"]
    ball = torch.tensor([[94.5, 34.0], [80.0, 20.0]])
    f = xg_fit.features(pd.DataFrame({"x_sb": (ball[:, 0] * 120 / 105).tolist(), "y_sb": (ball[:, 1] * 80 / 68).tolist(),
                                      "body_part": ["Right Foot"] * 2}))
    want = xg_fit.sigmoid(c["intercept"] + c["coef"]["angle_rad"] * f.angle_rad + c["coef"]["distance_m"] * f.distance_m)
    assert pc_core.xg(ball, 105.0).numpy() == pytest.approx(want.to_numpy(), abs=1e-4)


def test_gk_flags_picks_defending_keeper():
    f = {"ball": {"x": 80, "y": 30}, "players": [
        {"id": "#P1", "team": "home", "x": 2.0, "y": 34.0}, {"id": "#P2", "team": "home", "x": 78.0, "y": 30.0},
        {"id": "#P3", "team": "away", "x": 101.0, "y": 33.0}, {"id": "#P4", "team": "away", "x": 70.0, "y": 34.0}]}
    ids = [p["id"] for p in f["players"]]
    assert pc_patch.gk_flags(f, ids, "home") == [False, False, True, False]
    assert pc_patch.gk_flags(f, ids, "away") == [True, False, False, False]


def test_pc_check_artifact_meets_target():
    d = art("pc_check.json")
    assert d["n_frames"] == 20
    for k in ("pc_core_vs_shaw_same_lambda", "patched_gk3_vs_shaw_default", "pipeline_patched_vs_shaw_default"):
        assert d[k]["mae_per_cell"] < 0.05, k
    assert d["patched_gk3_vs_shaw_default"]["max_abs"] < d["pc_core_vs_shaw_default"]["max_abs"]


# ----------------------------------------------------------------- xG

def test_xg_geometry_penalty_spot():
    f = xg_fit.features(pd.DataFrame({"x_sb": [108.0], "y_sb": [40.0], "body_part": ["Right Foot"]}))
    assert f.distance_m.iloc[0] == pytest.approx(12 * 105 / 120, abs=1e-6)
    assert f.angle_rad.iloc[0] == pytest.approx(2 * math.atan(3.66 / (12 * 105 / 120)), abs=1e-6)
    assert f.is_head.iloc[0] == 0


def test_logit_fit_recovers_known_coefficients():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(20000, 2))
    y = rng.random(20000) < 1 / (1 + np.exp(-(-1.0 + 0.8 * X[:, 0] - 0.5 * X[:, 1])))
    b0, b = xg_fit.logit_fit(X, y)
    assert b0 == pytest.approx(-1.0, abs=0.06)
    assert b == pytest.approx([0.8, -0.5], abs=0.06)


def test_auc_and_scores():
    assert xg_fit.auc([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8]) == pytest.approx(0.75)
    s = xg_fit.scores([0, 1], [0.0, 1.0])
    assert s["auc"] == 1.0 and s["brier"] == 0.0


def test_xg_artifact():
    d = art("xg_coef.json")
    assert d["n_train"] > 3000 and d["n_test"] > 1000
    ours, sb = d["test_scores"]["ours"], d["test_scores"]["statsbomb_xg"]
    assert 0.74 < ours["auc"] <= sb["auc"] + 0.01
    assert ours["brier"] < 0.1
    c = d["all_data_fit"]["coef"]
    assert c["distance_m"] < 0 and c["angle_rad"] > 0 and c["is_head"] < 0


# ----------------------------------------------------------------- what-if

def test_t_quantile_and_interval():
    assert whatif_check.t975(19) == pytest.approx(2.093)
    assert whatif_check.t975(500) == pytest.approx(1.96)
    m, ci = whatif_check.mean_ci_t([1.0, 2.0, 3.0])
    assert m == 2.0 and ci[0] == pytest.approx(2 - 4.303 / math.sqrt(3))


@pytest.mark.parametrize("sim", ["current", "strict_crn"])
def test_null_move_gives_zero_delta(sim):
    fn = pc_core.simulate if sim == "current" else __import__("whatif_patch").simulate
    fx = json.load(open(os.path.join(whatif_check.FIX, "real_frames.json")))[0]
    f, prev, att = fx["frame"], fx["prev_frame"], fx["shot_team"]
    vb, va = whatif_check.paired(fn, f, prev, whatif_check.null_move(f, att), att == "home", 64, 3)
    assert torch.equal(vb, va)


def test_whatif_artifact_pairing():
    d = art("whatif_check.json")
    for r in d["rows"]:
        for k in ("current", "strict_crn"):
            assert r[k]["null_move_max_abs_delta"] == 0
            assert r[k]["delta_ci_halfwidth"] < r[k]["unpaired_ci_halfwidth"]


# ----------------------------------------------------------------- physical

def test_physical_definitions_on_synthetic_run():
    fps = phys_check.FPS
    n = 60 * fps
    speed = np.full(n, 3.0)
    speed[600:650] = 8.0  # 2 s above 7 m/s -> one sprint, 16 m of HSR
    x = np.r_[0.0, np.cumsum(speed[1:] * phys_check.DT)]
    df = pd.DataFrame({"period_id": 1, "ts": np.arange(n) / fps, "home_9_x": x / 105.0, "home_9_y": 0.5})
    w = phys_check.windows_for(df, "home", 9, 105.0, 68.0)
    assert len(w) == 1
    assert w.distance_m.iloc[0] == pytest.approx(x[-1], rel=0.01)
    assert w.hsr_m.iloc[0] == pytest.approx(16.0, abs=1.5)
    assert w.sprints.iloc[0] == 1


def test_phys_artifact_parquet_agrees():
    d = art("phys_check.json")
    p = d["vs_parquet_build_py"]
    assert abs(p["distance_m"]["total_pct_diff"]) < 1.0
    assert abs(p["hsr_m"]["total_pct_diff"]) < 2.0
    assert p["sprints"]["total_ref"] == p["sprints"]["total_other"]


def test_api_sprint_patch_artifact():
    d = art("api_series_check.json")
    g1 = [r for r in d["rows"] if r["match_id"] == "metrica_g1"]
    assert g1
    for r in g1:
        assert abs(r["patched"]["sprints"] - r["sprints_ref"]) <= 1
        assert r["patched_fatigue_cte_ok"] and r["patched_live_sprints"] == pytest.approx(r["sprints_ref"], abs=1)
        assert r["current"]["distance_m"] == r["patched"]["distance_m"]


def test_methods_numbers_match_artifacts():
    """Every headline number quoted in METHODS.md must come from an artifact."""
    txt = open(os.path.join(HERE, "METHODS.md"), encoding="utf-8").read()
    xg, pc, ph, wi = art("xg_coef.json"), art("pc_check.json"), art("phys_check.json"), art("whatif_check.json")
    assert f"AUC {xg['test_scores']['ours']['auc']:.3f}" in txt
    assert f"AUC {xg['test_scores']['statsbomb_xg']['auc']:.3f}" in txt
    assert f"{xg['all_data_fit']['n']:,} open-play shots" in txt and f"{xg['n_test']:,} shots" in txt
    c = xg["all_data_fit"]
    assert f"{c['intercept']:.3f} + {c['coef']['angle_rad']:.3f} x angle - {-c['coef']['distance_m']:.3f} x distance" in txt
    assert f"{pc['patched_gk3_vs_shaw_default']['max_abs']:.3f}" in txt
    assert f"{pc['pipeline_patched_vs_shaw_default']['mae_per_cell']:.3f}" in txt
    p = ph["vs_parquet_build_py"]
    assert f"{p['distance_m']['total_pct_diff']:.2f}%" in txt and f"{p['hsr_m']['total_pct_diff']:.2f}%" in txt
    assert f"{p['sprints']['total_ref']} sprints" in txt
    r0 = wi["rows"][0]["current"]
    assert f"{-r0['delta'] * 100:.1f} points" in txt


def test_inbox_post_prepends(tmp_path, monkeypatch):
    monkeypatch.setattr(inbox_post, "ROOT", str(tmp_path))
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "INBOX.md").write_text("# Messages (newest first)\n\n## old\nbody\n", encoding="utf-8")
    inbox_post.post("x", "## new\nhello")
    txt = (tmp_path / "x" / "INBOX.md").read_text(encoding="utf-8")
    assert txt.index("## new") < txt.index("## old") and txt.startswith("# Messages")
