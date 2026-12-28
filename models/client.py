"""How to call moment-models, from Python (Modal SDK) or over HTTP.

python client.py            # HTTP examples against the deployed API
python client.py --sdk      # same calls through modal.Cls / modal.Function .from_name

The HTTP API needs a Modal proxy token: set MODAL_PROXY_TOKEN_ID and MODAL_PROXY_TOKEN_SECRET.
"""
import json
import os
import sys
import time
import urllib.request

APP = "moment-models"
API = os.environ.get("MODELS_API_URL", "https://ibad-10--moment-models-api.us-east.modal.run")
HERE = os.path.dirname(os.path.abspath(__file__))

SCENE = "\n".join([
    "#P4 home CB x=16.3 y=37.1 speed=3.2",
    "#P5 home LB x=23.5 y=54.9 speed=3.7",
    "#P21 away ST x=20.1 y=45.0 speed=6.8",
    "#G1 gap #P4-#P5 = 11.4 m",
])


def post(path, body, timeout=300):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Modal-Key": os.environ.get("MODAL_PROXY_TOKEN_ID", ""),
                                          "Modal-Secret": os.environ.get("MODAL_PROXY_TOKEN_SECRET", "")})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def demo_frame():
    """A real Metrica frame a few seconds before a shot, with the previous frame for velocities."""
    fx = os.path.join(HERE, "fixtures", "real_frames.json")
    if os.path.exists(fx):
        it = json.load(open(fx))[-1]
        return it["frame"], it["prev_frame"], it["shot_team"]
    f = json.load(open(os.path.join(HERE, "..", "contracts", "mock", "frames.json")))[0]
    return f, None, None


def defender_onto_ball(frame, attacking):
    b = frame["ball"]
    defn = [p for p in frame["players"] if p["team"] != attacking and "GK" not in str(p.get("name"))]
    far = max(defn, key=lambda p: (p["x"] - b["x"]) ** 2 + (p["y"] - b["y"]) ** 2)
    return [{"id": far["id"], "x": b["x"] + (0.8 if attacking == "home" else -0.8), "y": b["y"]}]


def http_examples():
    frame, prev, att = demo_frame()
    t = time.time()
    pc = post("/pitch_control", {"frame": frame, "prev_frame": prev})
    print(f"pitch_control {pc['w']}x{pc['h']} in {time.time() - t:.2f}s")
    b = post("/pitch_control", {"frames": [frame] * 100})
    print(f"pitch_control batch: {b['n_frames']} frames, {b['gpu_ms']} ms on {b['gpu']}")
    t = time.time()
    w = post("/whatif", {"frame": frame, "prev_frame": prev, "attacking": att,
                         "moves": defender_onto_ball(frame, att), "n": 10000})
    print(f"whatif {w['n_rollouts']} rollouts on {w['containers']} x {w['gpu']} in {w['ms']} ms "
          f"(round trip {time.time() - t:.2f}s): p_concede {w['before']['p_concede']} -> {w['after']['p_concede']}, "
          f"ball-only baseline {w['baseline']['p_concede']}")
    bm = post("/best_move", {"frame": frame, "prev_frame": prev, "attacking": att})
    print("best_move", bm["best"], bm["confirmed"]["say"], bm["searched"])
    sm = post("/submc", {"match_id": "metrica_g1", "t": 4200, "team": "home", "off_id": "#P10", "on_id": "#P12"})
    print("submc", sm["explain"], sm["ci95"], sm["gpu"])
    fx = os.path.join(HERE, "fixtures", "forecast_players.json")
    if os.path.exists(fx):
        fc = post("/forecast", {"players": json.load(open(fx)), "horizon_min": 15, "n_sims": 2000})
        print("forecast", fc["players"][0], fc["gpu"])
    print("pundit", post("/pundit", {"scene": SCENE}))


def sdk_examples():
    import modal

    frame, prev, att = demo_frame()
    PitchModel = modal.Cls.from_name(APP, "PitchModel")
    m = PitchModel()
    print("pitch_control cells:", len(m.pitch_control.remote(frame, prev)["cells"]))
    print("batch gpu_ms:", m.pitch_control_batch.remote([frame] * 100)["gpu_ms"])
    whatif = modal.Function.from_name(APP, "whatif")
    w = whatif.remote(frame, defender_onto_ball(frame, att), 10000, prev, att)
    print("whatif:", {k: w[k] for k in ("n_rollouts", "containers", "gpu", "ms")},
          w["before"]["p_concede"], "->", w["after"]["p_concede"])
    pundit = modal.Function.from_name(APP, "pundit")
    print("pundit:", pundit.remote(SCENE))


if __name__ == "__main__":
    sdk_examples() if "--sdk" in sys.argv else http_examples()
