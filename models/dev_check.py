"""Quick GPU sanity check of pc_core without the vLLM image. `modal run dev_check.py`"""
import json
import time

import modal

app = modal.App("moment-models-dev")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .uv_pip_install("torch==2.5.1", "numpy<2.3")
    .add_local_python_source("pc_core")
)


@app.function(gpu="L4", image=image, timeout=300, max_containers=1)
def check(fr: dict):
    import pc_core as c

    out = {}
    c.pitch_control_frames([fr])
    t = time.time()
    pc = c.pitch_control_frames([fr])[0]
    out["pc_ms"] = round((time.time() - t) * 1000, 1)
    cells = pc["cells"]

    def cell(x, y):
        return cells[min(13, int(y / 68 * 14)) * 21 + min(20, int(x / 105 * 21))]

    gk = {p["team"]: p for p in fr["players"] if "GK" in p.get("name", "")}
    out["near_home_gk"] = cell(gk["home"]["x"], gk["home"]["y"])
    out["near_away_gk"] = cell(gk["away"]["x"], gk["away"]["y"])
    out["grid"] = [" ".join("%.1f" % v for v in cells[r * 21:(r + 1) * 21]) for r in range(14)]
    out["possession"] = c.possession(fr)
    t = time.time()
    c.pitch_control_frames([fr] * 600)
    out["batch600_ms"] = round((time.time() - t) * 1000, 1)
    t = time.time()
    out["r250"] = c.rollout_batch(fr, [], 250, 1)
    out["r250_ms"] = round((time.time() - t) * 1000, 1)
    team, cid = c.possession(fr)
    defn = [p for p in fr["players"] if p["team"] != team and "GK" not in p.get("name", "")]
    b = fr["ball"]
    near = min(defn, key=lambda p: (p["x"] - b["x"]) ** 2 + (p["y"] - b["y"]) ** 2)
    mv = [{"id": near["id"], "x": b["x"] + 0.5, "y": b["y"]}]
    out["move"] = mv
    out["r_move"] = c.rollout_batch(fr, mv, 2000, 1)
    return out


@app.function(gpu="L4", image=image, timeout=600, max_containers=1)
def check_many(items: list):
    import pc_core as c

    c.rollout_batch(items[0]["frame"], [], 64, 0)
    res = []
    for it in items:
        fr, prev = it["frame"], it["prev_frame"]
        team, cid = it["shot_team"], None
        defn = [p for p in fr["players"] if p["team"] != team]
        b = fr["ball"]
        gx = 105.0 if team == "home" else 0.0
        far = max(defn, key=lambda p: (p["x"] - b["x"]) ** 2 + (p["y"] - b["y"]) ** 2)
        mv = [{"id": far["id"], "x": b["x"] + (0.8 if gx > b["x"] else -0.8), "y": b["y"]}]
        t = time.time()
        r = c.rollout_batch(fr, mv, 500, 1, prev, attacking=team)
        ms = round((time.time() - t) * 1000)
        n = r["n"]
        res.append({"label": it["label"], "att": team, "carrier": cid, "ball": b, "ms": ms,
                    "before": round(r["before"]["sum"] / n, 4), "after": round(r["after"]["sum"] / n, 4),
                    "base": round(r["baseline"]["sum"] / n, 4),
                    "shots_b": r["before"]["shots"] / n, "shots_a": r["after"]["shots"] / n})
    return res


@app.function(cpu=4, image=image, timeout=300, max_containers=1)  # CPU: GPU quota is held by the live app
def check_best(it: dict):
    import pc_core as c

    fr, att = it["frame"], it["shot_team"]
    c.rollout_batch(fr, [], 64, 0)
    dfn = [p for p in fr["players"] if p["team"] != att]
    b = fr["ball"]
    pid = min(dfn, key=lambda p: (p["x"] - b["x"]) ** 2 + (p["y"] - b["y"]) ** 2)["id"]
    t = time.time()
    r = c.eval_player_moves(fr, pid, 500, 7, it["prev_frame"], att)
    r["ms"] = round((time.time() - t) * 1000)
    r["moves"] = sorted(r["moves"], key=lambda m: m["p_concede"])[:3]
    return r


@app.local_entrypoint()
def best(t: float = 2146.0):
    it = next(x for x in json.load(open("fixtures/real_frames.json")) if x["frame"]["t"] == t)
    print(check_best.remote(it))


@app.local_entrypoint()
def main(idx: int = 0, path: str = "../contracts/mock/frames.json"):
    if path.endswith("real_frames.json"):
        for r in check_many.remote(json.load(open(path))[:16]):
            print(r)
        return
    if path.endswith("moment.json"):
        fr = json.load(open(path))["freeze_frame"]
    else:
        fr = json.load(open(path))[idx]
    out = check.remote(fr)
    out.pop("grid")
    print(json.dumps(out, indent=1))
