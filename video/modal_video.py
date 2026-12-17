"""moment-video: match video -> player and ball positions in pitch metres, fanned out across Modal L4 GPUs.

    modal run modal_video.py::setup                 # weights + clip into the Volume (once)
    modal run modal_video.py::run --clip 2e57b9_0   # fit teams, fan out, write video/out/*

The clip is a research sample clip (roboflow/sports sample); it is labelled as such in every output.
"""
import colorsys
import json
import os
import subprocess
import time
from pathlib import Path

import modal

APP_NAME = "moment-video"
VOL = "/vol"
WEIGHTS = {
    "football-player-detection.pt": "17PXFNlx-jI7VjVo_vQnB1sONjRyvoB-q",
    "football-ball-detection.pt": "1isw4wx-MK9h9LMr36VvIWlJD6ppUvw7V",
    "football-pitch-detection.pt": "1Ma5Kt86tgpdjCTKfum79YMgNnSjcoOyf",
}
CLIPS = {"2e57b9_0": "19PGw55V8aA6GZu5-Aac5_9mCy3fNxmEf"}
LABELS = {"2e57b9_0": "research sample clip", "soccertrack_118577": "SoccerTrack v2, Scott et al., CC BY 4.0"}
SIGLIP = "google/siglip-base-patch16-224"
BALL, GOALKEEPER, PLAYER, REFEREE = 0, 1, 2, 3
ROLE = {GOALKEEPER: "goalkeeper", PLAYER: "player", REFEREE: "referee"}
TEAMS = ["home", "away"]
TEAM_LABELS = TEAMS + ["other"]  # "other": people in neither team's kit (officials, and keepers when the detector has no keeper class)
PITCH_L, PITCH_W = 105.0, 68.0
WARMUP = 15
SMOOTH_FRAMES = 7
OUT = Path(__file__).parent / "out"

app = modal.App(APP_NAME)
vol = modal.Volume.from_name("moment-video-vol", create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "ffmpeg", "libgl1", "libglib2.0-0")
    .pip_install(
        "torch==2.5.1",
        "torchvision==0.20.1",
        "numpy==1.26.4",
        "ultralytics==8.3.40",
        "supervision==0.25.1",
        "transformers==4.46.3",
        "umap-learn==0.5.7",
        "scikit-learn==1.5.2",
        "opencv-python-headless==4.10.0.84",
        "gdown==5.2.0",
        "sentencepiece",
        "protobuf",
        "tqdm",
    )
    .pip_install("git+https://github.com/roboflow/sports.git")
    .pip_install("clickhouse-connect==0.8.11")
    .env({"HF_HOME": f"{VOL}/hf", "YOLO_CONFIG_DIR": "/tmp/ultralytics", "TQDM_DISABLE": "1"})
)
GPU = dict(image=image, gpu="L4", volumes={VOL: vol}, timeout=600, max_containers=10, min_containers=0, scaledown_window=15, cpu=4)
CPU = dict(image=image, volumes={VOL: vol}, timeout=600, max_containers=10, min_containers=0)


VIDEO_FRAMES_DDL = """CREATE TABLE IF NOT EXISTS video_frames (
    match_id LowCardinality(String), t Float64, period UInt8, id LowCardinality(String), name String DEFAULT '', num Nullable(UInt16),
    team LowCardinality(String), x Float32, y Float32, speed Nullable(Float32), visible Bool DEFAULT true, source LowCardinality(String) DEFAULT '',
    frame UInt32, track_id UInt32, px Float32, py Float32, chunk UInt16, gpu_ms UInt32,
    role LowCardinality(String) DEFAULT '', conf Float32 DEFAULT 0, run_id LowCardinality(String) DEFAULT '', inserted_at DateTime64(3) DEFAULT now64(3)
) ENGINE = MergeTree PARTITION BY match_id ORDER BY (match_id, t, id)"""
VIDEO_PROGRESS_DDL = """CREATE TABLE IF NOT EXISTS video_progress (
    match_id LowCardinality(String), run_id LowCardinality(String), chunk UInt16, start_frame UInt32, end_frame UInt32, frames UInt32, rows UInt32,
    ms UInt32, load_ms UInt32, infer_ms UInt32, container String, gpu LowCardinality(String), cold Bool, inserted_at DateTime64(3) DEFAULT now64(3)
) ENGINE = MergeTree ORDER BY (match_id, run_id, chunk)"""


def _publish(clip, run_id, res):
    """Insert a finished chunk into ClickHouse straight from its GPU container: rows -> video_frames, one row -> video_progress.

    Never fails the chunk (the parquet written by `run` is the backup); the outcome comes back in the result.
    """
    t0 = time.time()
    try:
        import clickhouse_connect

        client = clickhouse_connect.get_client(
            host=os.environ["CLICKHOUSE_HOST"], port=int(os.environ.get("CLICKHOUSE_PORT") or 8443), username=os.environ["CLICKHOUSE_USER"],
            password=os.environ["CLICKHOUSE_PASSWORD"], database=os.environ.get("CLICKHOUSE_DATABASE") or "default", secure=True)
        r = res["rows"]
        n = len(r["frame"])
        ms = round(res["total_s"] * 1000)
        frames = {
            "match_id": [clip] * n, "t": r["t"], "period": [1] * n, "id": ["#B" if team == "ball" else f"#P{tid}" for team, tid in zip(r["team"], r["track_id"])],
            "name": [""] * n, "num": [None] * n, "team": r["team"], "x": r["x"], "y": r["y"], "speed": [None] * n, "visible": [True] * n, "source": ["video"] * n,
            "frame": r["frame"], "track_id": r["track_id"], "px": r["px"], "py": r["py"], "chunk": [res["chunk"]] * n, "gpu_ms": [ms] * n,
            "role": r["role"], "conf": r["conf"], "run_id": [run_id] * n,
        }
        progress = {
            "match_id": [clip], "run_id": [run_id], "chunk": [res["chunk"]], "start_frame": [res["start_frame"]], "end_frame": [res["end_frame"]],
            "frames": [res["frames"]], "rows": [n], "ms": [ms], "load_ms": [round(res["load_s"] * 1000)], "infer_ms": [round(res["infer_s"] * 1000)],
            "container": [res["container"]], "gpu": ["L4"], "cold": [res["cold"]],
        }
        for table, ddl, data in (("video_frames", VIDEO_FRAMES_DDL, frames), ("video_progress", VIDEO_PROGRESS_DDL, progress)):
            client.command(ddl)
            types = {row[0]: row[1] for row in client.query(f"DESCRIBE TABLE {table}").result_rows}
            cols = [c for c in data if c in types]  # the table may have been created by someone else: write the columns it has
            for c in cols:
                if data[c] and data[c][0] is None and not types[c].startswith("Nullable"):
                    data[c] = [0] * len(data[c])
            if len(data[cols[0]]):
                client.insert(table, list(zip(*[data[c] for c in cols])), column_names=cols)
        return {"rows": n, "ms": round((time.time() - t0) * 1000), "error": None}
    except Exception as e:  # noqa: BLE001
        text = f"{type(e).__name__}: {e}"
        for key in ("CLICKHOUSE_HOST", "CLICKHOUSE_USER", "CLICKHOUSE_PASSWORD"):
            if os.environ.get(key):
                text = text.replace(os.environ[key], f"<{key.lower()}>")
        return {"rows": 0, "ms": round((time.time() - t0) * 1000), "error": text[:300]}


def pitch_vertices_m():
    """The 32 pitch keypoints in metres on a 105 x 68 pitch (the library default is 12000 x 7000 cm)."""
    import numpy as np
    from sports.configs.soccer import SoccerPitchConfiguration

    cfg = SoccerPitchConfiguration(width=6800, length=10500, penalty_box_width=4032, penalty_box_length=1650)
    return np.array(cfg.vertices, dtype=np.float32) / 100.0


def clip_label(clip):
    return LABELS.get(clip, "research sample clip")


def clip_meta(clip):
    import cv2

    cap = cv2.VideoCapture(f"{VOL}/clips/{clip}.mp4")
    meta = {
        "clip": clip,
        "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        "fps": float(cap.get(cv2.CAP_PROP_FPS)),
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    }
    cap.release()
    return meta


@app.function(**CPU)
def prepare(clip: str = "2e57b9_0") -> dict:
    """Download weights, clip and SigLIP into the Volume once; later calls only report what is there."""
    import dataclasses
    import pickle

    import gdown
    import numpy as np
    import torch
    from sports.configs.soccer import SoccerPitchConfiguration
    from transformers import SiglipImageProcessor, SiglipVisionModel

    downloaded = []
    for sub, name, file_id in [("weights", n, i) for n, i in WEIGHTS.items()] + [
        ("clips", f"{c}.mp4", i) for c, i in CLIPS.items()
    ]:
        path = Path(VOL) / sub / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            gdown.download(id=file_id, output=str(path), quiet=True)
            downloaded.append(name)
    siglip = Path(VOL) / "siglip-vision"
    if not siglip.exists():
        SiglipVisionModel.from_pretrained(SIGLIP, torch_dtype=torch.float16).save_pretrained(siglip)
        SiglipImageProcessor.from_pretrained(SIGLIP).save_pretrained(siglip)
        downloaded.append("siglip-vision")
    vertices = Path(VOL) / "pitch_vertices_m.npy"
    if not vertices.exists():
        np.save(vertices, pitch_vertices_m())
        downloaded.append(vertices.name)
    if downloaded:
        vol.commit()
    default = dataclasses.asdict(SoccerPitchConfiguration())
    assert default["length"] == 12000 and default["width"] == 7000, default
    files = {str(p.relative_to(VOL)): p.stat().st_size for s in ("weights", "clips") for p in (Path(VOL) / s).iterdir()}
    head = Path(VOL) / "teams" / f"{clip}_head.pkl"
    return {
        "downloaded": downloaded,
        "files": files,
        "pitch_default_cm": {k: v for k, v in default.items() if isinstance(v, (int, float))},
        "teams": pickle.loads(head.read_bytes())["summary"] if head.exists() else None,
        "fixed_camera": (Path(VOL) / "calib" / f"{clip}_px2m.npz").exists(),
        **clip_meta(clip),
    }


_M = {}


def _models():
    """Load the three YOLO models and the SigLIP vision tower from the Volume, in parallel, once per container."""
    if not _M:
        from concurrent.futures import ThreadPoolExecutor

        import torch
        from transformers import SiglipImageProcessor, SiglipVisionModel
        from ultralytics import YOLO

        def yolo(key):
            return YOLO(f"{VOL}/weights/football-{key}-detection.pt").to("cuda")

        def siglip():
            return SiglipVisionModel.from_pretrained(f"{VOL}/siglip-vision", torch_dtype=torch.float16).to("cuda").eval()

        torch.zeros(1).cuda()
        with ThreadPoolExecutor(4) as pool:
            jobs = {key: pool.submit(yolo, key) for key in ("player", "ball", "pitch")}
            jobs["siglip"] = pool.submit(siglip)
            loaded = {key: job.result() for key, job in jobs.items()}
        loaded["processor"] = SiglipImageProcessor.from_pretrained(f"{VOL}/siglip-vision")
        _M.update(loaded)
    return _M


def _person_model(m):
    """COCO person detector for wide fixed-camera clips. On SoccerTrack truth boxes it finds 97% of players at IoU > 0.5,
    the football model 73% (out/soccertrack_118577_detector_bakeoff.json)."""
    if "person" not in m:
        from ultralytics import YOLO

        m["person"] = YOLO(f"{VOL}/weights/yolo11x.pt").to("cuda")
    return m["person"]


def _embed(m, crops, batch=64):
    """SigLIP embedding per crop (mean of the last hidden state), as in sports.common.team.TeamClassifier."""
    import cv2
    import numpy as np
    import torch

    out = []
    with torch.no_grad():
        for i in range(0, len(crops), batch):
            images = [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in crops[i : i + batch]]
            pixels = m["processor"](images=images, return_tensors="pt")["pixel_values"].to("cuda", torch.float16)
            out.append(m["siglip"](pixel_values=pixels).last_hidden_state.mean(dim=1).float().cpu().numpy())
    return np.concatenate(out)


def _calib(clip):
    """Fixed-camera calibration (pixel -> metre lookup table, see calib_soccertrack.py), or None for a moving camera."""
    import numpy as np

    path = Path(VOL) / "calib" / f"{clip}_px2m.npz"
    if not path.exists():
        return None
    z = np.load(path)
    return {"lut": z["lut"], "step": float(z["step"]), "band": (int(z["band"][0]), int(z["band"][1]))}


def _lut_metres(calib, pts):
    import cv2
    import numpy as np

    pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2) / calib["step"]
    return cv2.remap(calib["lut"], pts[:, :1].copy(), pts[:, 1:].copy(), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(-1, 2)


def _people(m, batch, calib):
    """Player-model detections per frame. A wide fixed-camera frame is cut into overlapping 1280 px tiles over the pitch band."""
    import numpy as np
    import supervision as sv

    if calib is None:
        return [sv.Detections.from_ultralytics(r) for r in m["player"](batch, imgsz=1280, verbose=False, half=True)]
    y0, y1 = calib["band"]
    w = batch[0].shape[1]
    xs = np.linspace(0, w - 1280, int(np.ceil(w / 1024))).astype(int)
    res = _person_model(m)([frame[y0:y1, x : x + 1280] for frame in batch for x in xs], imgsz=1280, verbose=False, half=True, classes=[0])
    out = []
    for k in range(len(batch)):
        parts = []
        for j, x in enumerate(xs):
            d = sv.Detections.from_ultralytics(res[k * len(xs) + j])
            d.class_id = np.full(len(d), PLAYER)
            d.data = {}
            if len(d):  # a box cut by an inner tile edge is whole in the neighbouring tile, so drop the cut one
                d = d[((d.xyxy[:, 0] > 2) | (x == 0)) & ((d.xyxy[:, 2] < 1278) | (x + 1280 >= w))]
                d.xyxy = d.xyxy + np.array([x, y0, x, y0], dtype=np.float32)
            parts.append(d)
        out.append(sv.Detections.merge(parts))
    return out


def _seek(cap, frame):
    import cv2

    if frame and (not cap.set(cv2.CAP_PROP_POS_FRAMES, frame) or int(cap.get(cv2.CAP_PROP_POS_FRAMES)) != frame):
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        for _ in range(frame):
            cap.grab()


def _shirt(crop):
    """Mean colour (BGR) of the torso pixels that are not grass-green."""
    import cv2
    import numpy as np

    torso = np.ascontiguousarray(crop[int(crop.shape[0] * 0.15) : int(crop.shape[0] * 0.5), int(crop.shape[1] * 0.25) : int(crop.shape[1] * 0.75)]).reshape(-1, 1, 3)
    hsv = cv2.cvtColor(torso, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    keep = ~((hsv[:, 0] > 30) & (hsv[:, 0] < 90) & (hsv[:, 1] > 60))
    px = torso.reshape(-1, 3)
    return (px[keep] if keep.sum() >= 5 else px).mean(0)


def _hex(bgr):
    return "#%02x%02x%02x" % (int(bgr[2]), int(bgr[1]), int(bgr[0]))


@app.function(**GPU)
def fit_teams(clip: str = "2e57b9_0", samples: int = 30) -> dict:
    """One GPU pass over sampled player crops: SigLIP -> UMAP -> KMeans(2), saved to the Volume.

    A logistic head on the SigLIP embeddings is fitted to the KMeans labels, so every chunk
    applies the same split (same team = same label in every container) without re-running UMAP.
    """
    import pickle

    import cv2
    import numpy as np
    import supervision as sv
    import umap
    from sklearn.cluster import KMeans
    from sklearn.linear_model import LogisticRegression

    t0 = time.time()
    vol.reload()
    m = _models()
    calib = _calib(clip)
    t_load = time.time()
    crops = []
    cap = cv2.VideoCapture(f"{VOL}/clips/{clip}.mp4")
    stride = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) // samples)
    f = 0
    while True:
        if f % stride:
            if not cap.grab():
                break
        else:
            ok, frame = cap.read()
            if not ok:
                break
            det = _people(m, [frame], calib)[0]
            det = det[det.class_id == PLAYER].with_nms(threshold=0.5, class_agnostic=True)
            crops += [c for c in (sv.crop_image(frame, xyxy) for xyxy in det.xyxy) if min(c.shape[:2]) >= 4]
        f += 1
    cap.release()
    emb = _embed(m, crops)
    reducer = umap.UMAP(n_components=3)
    proj = reducer.fit_transform(emb)
    kmeans = KMeans(n_clusters=2, n_init=10)
    labels = kmeans.fit_predict(proj)
    if calib is not None:
        # the person detector has no referee class: try a third cluster and keep it only if it is a small one (officials, keepers)
        k3 = KMeans(n_clusters=3, n_init=10)
        l3 = k3.fit_predict(proj)
        order = np.argsort(-np.bincount(l3, minlength=3))
        if 0.02 <= (l3 == order[2]).mean() <= 0.25:
            kmeans, labels = k3, np.argsort(order)[l3]
    head = LogisticRegression(max_iter=2000).fit(emb, labels)
    coef, intercept = (np.vstack([np.zeros_like(head.coef_[0]), head.coef_[0]]), np.array([0.0, head.intercept_[0]])) if len(head.classes_) == 2 else (head.coef_, head.intercept_)
    shirts = np.array([_shirt(c) for c in crops])
    summary = {
        "crops": len(crops),
        "frames_sampled": (f + stride - 1) // stride,
        "cluster_sizes": [int((labels == k).sum()) for k in range(int(labels.max()) + 1)],
        "head_agreement": float((head.predict(emb) == labels).mean()),
        "colors": [_hex(np.median(shirts[labels == k], axis=0)) for k in (0, 1)],
        "load_s": round(t_load - t0, 2),
        "total_s": round(time.time() - t0, 2),
    }
    out = Path(VOL) / "teams"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{clip}.pkl").write_bytes(pickle.dumps({"reducer": reducer, "kmeans": kmeans, "head": head}))
    (out / f"{clip}_head.pkl").write_bytes(pickle.dumps({"coef": coef, "intercept": intercept, "summary": summary}))
    vol.commit()
    return summary


def _balls(model, batch):
    """Best ball detection per frame from overlapping 640 px tiles, all tiles of the batch in one call."""
    import numpy as np

    h, w = batch[0].shape[:2]
    xs = np.linspace(0, max(w - 640, 0), max(int(np.ceil(w / 480)), 1)).astype(int)
    ys = np.linspace(0, max(h - 640, 0), max(int(np.ceil(h / 640)), 1)).astype(int)
    offsets = [(k, x, y) for k in range(len(batch)) for y in ys for x in xs]
    results = model([batch[k][y : y + 640, x : x + 640] for k, x, y in offsets], imgsz=640, verbose=False, half=True)
    best = [None] * len(batch)
    for (k, ox, oy), res in zip(offsets, results):
        for (x1, y1, x2, y2), conf in zip(res.boxes.xyxy.tolist(), res.boxes.conf.tolist()):
            if best[k] is None or conf > best[k][2]:
                best[k] = ((x1 + x2) / 2 + ox, (y1 + y2) / 2 + oy, conf)
    return best


def _smooth_homographies(hs, window=5):
    """Fill frames without a homography from the nearest frame that has one, then average over a centred window."""
    import numpy as np

    valid = [i for i, h in enumerate(hs) if h is not None]
    if not valid:
        return None
    filled = np.stack([hs[min(valid, key=lambda j: abs(j - i))] for i in range(len(hs))])
    half = window // 2
    return np.stack([filled[max(0, i - half) : i + half + 1].mean(0) for i in range(len(hs))])


def _project(h, pts):
    import cv2
    import numpy as np

    return cv2.perspectiveTransform(np.asarray(pts, dtype=np.float32).reshape(-1, 1, 2), h).reshape(-1, 2)


def _majority(values):
    return max(set(values), key=values.count)


def _process(clip, start_frame, end_frame, chunk=0, warmup=WARMUP, batch_size=4, run_id=""):
    import pickle

    import cv2
    import numpy as np
    import supervision as sv

    t0 = time.time()
    vol.reload()
    cold = not _M
    m = _models()
    head = pickle.loads((Path(VOL) / "teams" / f"{clip}_head.pkl").read_bytes())
    vertices = np.load(Path(VOL) / "pitch_vertices_m.npy")
    calib = _calib(clip)
    t_load = time.time()

    cap = cv2.VideoCapture(f"{VOL}/clips/{clip}.mp4")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    first = max(0, start_frame - warmup)
    _seek(cap, first)
    crop_every = max(3, (end_frame - first) // 60)
    tracker = sv.ByteTrack(frame_rate=int(round(fps)), minimum_consecutive_frames=3)

    frames, hs, crops, crop_tid, seen = [], [], [], [], set()
    f = first
    while f < end_frame:
        batch = []
        while len(batch) < batch_size and f + len(batch) < end_frame:
            ok, frame = cap.read()
            if not ok:
                break
            batch.append(frame)
        if not batch:
            break
        people = _people(m, batch, calib)
        if calib is None:
            pitch_res = m["pitch"](batch, verbose=False, half=True)
            balls = _balls(m["ball"], batch)
        else:  # fixed camera: metres come from the calibration, and the ball is too small for the ball model at this scale
            pitch_res, balls = [None] * len(batch), [None] * len(batch)
        for k, frame in enumerate(batch):
            kp = sv.KeyPoints.from_ultralytics(pitch_res[k]) if calib is None else None
            h = None
            if kp is not None and len(kp.xy):
                xy, conf = kp.xy[0], kp.confidence[0]
                mask = (conf > 0.5) & (xy[:, 0] > 1) & (xy[:, 1] > 1)
                if mask.sum() >= 4:
                    h, _ = cv2.findHomography(xy[mask].astype(np.float32), vertices[mask])
                    h = None if h is None else h / h[2, 2]
            hs.append(h)

            det = people[k]
            det = det[det.class_id != BALL].with_nms(threshold=0.5, class_agnostic=True)
            if f + k == 0:  # the tracker wants 3 consecutive sightings; show it frame 0 three times so the clip starts with tracks
                for _ in range(2):
                    tracker.update_with_detections(det)
            det = tracker.update_with_detections(det)
            for xyxy, tid, cls in zip(det.xyxy, det.tracker_id, det.class_id):
                if cls == PLAYER and ((f + k) % crop_every == 0 or tid not in seen):
                    crop = sv.crop_image(frame, xyxy)
                    if min(crop.shape[:2]) >= 4:
                        crops.append(crop)
                        crop_tid.append(int(tid))
                        seen.add(tid)
            frames.append((f + k, det.xyxy.copy(), det.tracker_id.copy(), det.class_id.copy(), det.confidence.copy(), balls[k]))
        f += len(batch)
    cap.release()
    t_infer = time.time()

    # one role per track (majority), one team per player track (majority of the SigLIP head's votes)
    role_votes, team_votes = {}, {}
    for _, _, tids, clss, _, _ in frames:
        for tid, cls in zip(tids, clss):
            role_votes.setdefault(int(tid), []).append(int(cls))
    role = {tid: _majority(v) for tid, v in role_votes.items()}
    if crops:
        for tid, label in zip(crop_tid, (_embed(m, crops) @ head["coef"].T + head["intercept"]).argmax(axis=1)):
            team_votes.setdefault(tid, []).append(int(label))
    team = {tid: _majority(v) for tid, v in team_votes.items() if role[tid] == PLAYER}

    smooth = _smooth_homographies(hs) if calib is None else None
    to_metres = (lambda i, pts: _lut_metres(calib, pts)) if calib else (lambda i, pts: _project(smooth[i], pts))
    recs, gk_votes = [], {}
    for i, (f, xyxys, tids, _, confs, ball) in enumerate(frames):
        if calib is None and smooth is None:
            continue
        feet = np.stack([(xyxys[:, 0] + xyxys[:, 2]) / 2, xyxys[:, 3]], axis=1) if len(xyxys) else np.zeros((0, 2))
        xy = to_metres(i, feet) if len(feet) else feet
        tid_list = [int(t) for t in tids]
        for k in (0, 1):  # a goalkeeper joins the team whose outfield players are nearer, voted over the chunk
            sel = [j for j, t in enumerate(tid_list) if team.get(t) == k and role[t] == PLAYER and not np.isnan(xy[j]).any()]
            if sel:
                centroid = xy[sel].mean(0)
                for j, t in enumerate(tid_list):
                    if role[t] == GOALKEEPER and not np.isnan(xy[j]).any():
                        gk_votes.setdefault(t, {}).setdefault(k, []).append(float(np.linalg.norm(xy[j] - centroid)))
        for j, t in enumerate(tid_list):
            recs.append((f, t, role[t], float(feet[j][0]), float(feet[j][1]), float(xy[j][0]), float(xy[j][1]), float(confs[j]),
                         float(xyxys[j][2] - xyxys[j][0]), float(xyxys[j][3] - xyxys[j][1])))
        if ball:
            bx, by = to_metres(i, [[ball[0], ball[1]]])[0]
            recs.append((f, 0, BALL, ball[0], ball[1], float(bx), float(by), ball[2], 0.0, 0.0))
    for t, d in gk_votes.items():
        team[t] = min(d, key=lambda k: float(np.mean(d[k])))

    off_pitch = 0
    if recs:
        import pandas as pd

        rd = pd.DataFrame(recs, columns=["f", "t", "r", "px", "py", "x", "y", "conf", "bw", "bh"])
        seen_pitch = rd.x.notna() & rd.y.notna()
        off_pitch, rd = int((~seen_pitch).sum()), rd[seen_pitch].copy()
        moving = rd.r != BALL
        for c in ("x", "y"):  # centred rolling mean along each track takes out per-frame box jitter
            rd.loc[moving, c] = rd[moving].groupby("t")[c].transform(lambda v: v.rolling(SMOOTH_FRAMES, center=True, min_periods=1).mean())
        recs = list(rd.itertuples(index=False, name=None))

    cols = ["frame", "t", "track_id", "team", "role", "px", "py", "x", "y", "conf", "bw", "bh"]
    rows, warm = {c: [] for c in cols}, {c: [] for c in cols}
    for f, t, r, px, py, x, y, conf, bw, bh in recs:
        f, t, r = int(f), int(t), int(r)
        px, py, x, y, conf, bw, bh = (float(v) for v in (px, py, x, y, conf, bw, bh))
        if not (-3 <= x <= PITCH_L + 3 and -3 <= y <= PITCH_W + 3):
            off_pitch += 1
            continue
        if r == BALL:
            label, role_name = "ball", "ball"
        elif r == REFEREE:
            label, role_name = "referee", "referee"
        elif t in team:
            label = TEAM_LABELS[team[t]]
            role_name = ROLE[r] if label in TEAMS else "other"
        else:
            continue
        dst = rows if f >= start_frame else warm
        for c, v in zip(cols, (f, round(f / fps, 3), chunk * 100000 + t, label, role_name, round(px, 1), round(py, 1), round(x, 2), round(y, 2), round(conf, 3), round(bw, 1), round(bh, 1))):
            dst[c].append(v)
    t_end = time.time()
    res = {
        "chunk": chunk,
        "start_frame": start_frame,
        "end_frame": end_frame,
        "rows": rows,
        "warm": warm,
        "frames": sum(1 for fr in frames if fr[0] >= start_frame),
        "frames_inferred": len(frames),
        "frames_with_pitch": len(frames) if calib else sum(h is not None for h in hs),
        "off_pitch_dropped": off_pitch,
        "container": os.environ.get("MODAL_TASK_ID", ""),
        "cold": cold,
        "started_at": t0,
        "ended_at": t_end,
        "load_s": round(t_load - t0, 2),
        "infer_s": round(t_infer - t_load, 2),
        "post_s": round(t_end - t_infer, 2),
        "total_s": round(t_end - t0, 2),
    }
    if run_id:
        res["clickhouse"] = _publish(clip, run_id, res)
    return res


@app.function(**GPU, secrets=[modal.Secret.from_name("clickhouse-writer")])
def process_chunk(clip: str, start_frame: int, end_frame: int, chunk: int = 0, warmup: int = WARMUP, run_id: str = "") -> dict:
    """Detect, track, classify and project frames [start_frame, end_frame) of a clip on one L4.

    Starts `warmup` frames early so the tracker and the homography smoothing are settled by
    start_frame; those early rows come back separately (`warm`) and are only used to stitch
    track ids across chunks. With a run_id, the rows go into ClickHouse the moment the chunk finishes.
    """
    return _process(clip, start_frame, end_frame, chunk, warmup, run_id=run_id)


def _bgr(hex_color):
    v = hex_color.lstrip("#")
    return int(v[4:6], 16), int(v[2:4], 16), int(v[0:2], 16)


def _ring_color(hex_color):
    """Ring colour for a shirt colour: a coloured shirt keeps its hue at full brightness so it shows on grass."""
    b, g, r = _bgr(hex_color)
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if s < 0.2:
        return "#f4f4f4" if v > 0.35 else "#1b1b1b"
    r, g, b = colorsys.hsv_to_rgb(h, max(s, 0.75), 1.0)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def _out_width(w):
    return 1280 if w <= 1920 else 1920


def _encoder(path, w, h, fps):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-",
           "-vf", f"scale={_out_width(w)}:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-pix_fmt", "yuv420p", str(path)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


@app.function(cpu=4, **CPU)
def render_chunk(clip: str, start_frame: int, end_frame: int, rows: dict, colors: dict) -> bytes:
    """Draw team-coloured ellipse rings, ids and the ball on frames [start_frame, end_frame); returns an H.264 mp4."""
    import cv2
    import numpy as np
    import supervision as sv

    vol.reload()
    by_frame = {}
    for i, f in enumerate(rows["frame"]):
        by_frame.setdefault(f, []).append(i)
    order = ["home", "away", "referee", "other"]
    cap = cv2.VideoCapture(f"{VOL}/clips/{clip}.mp4")
    fps, w, h = cap.get(cv2.CAP_PROP_FPS) or 25.0, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    k = w / _out_width(w) / 1.5  # drawing scale, so rings and text keep their size in the downscaled output
    ellipse = sv.EllipseAnnotator(color=sv.ColorPalette.from_hex([colors[c] for c in order]), thickness=max(2, round(3 * k)))
    triangle = sv.TriangleAnnotator(color=sv.Color.from_hex(colors["ball"]), base=22, height=18)
    font, thick = 0.5 * k, max(1, round(k))
    label = clip_label(clip)
    _seek(cap, start_frame)
    path = f"/tmp/part_{start_frame}.mp4"
    enc = _encoder(path, w, h, fps)
    for f in range(start_frame, end_frame):
        ok, frame = cap.read()
        if not ok:
            break
        idx = by_frame.get(f, [])
        people = [i for i in idx if rows["team"][i] in order]
        if people:
            px, py, bw, bh = (np.array([rows[c][i] for i in people], dtype=np.float32) for c in ("px", "py", "bw", "bh"))
            det = sv.Detections(
                xyxy=np.stack([px - bw / 2, py - bh, px + bw / 2, py], axis=1),
                class_id=np.array([order.index(rows["team"][i]) for i in people]),
            )
            frame = ellipse.annotate(frame, det)
            for i in people:
                if rows["team"][i] not in TEAMS:
                    continue
                text = str(rows["player_id"][i])
                color = _bgr(colors[rows["team"][i]])
                (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font, thick)
                cx, cy = int(rows["px"][i]), int(rows["py"][i]) + int(12 * k) + th + 6
                cv2.rectangle(frame, (cx - tw // 2 - 5, cy - th - 4), (cx + tw // 2 + 5, cy + 5), color, -1)
                cv2.putText(frame, text, (cx - tw // 2, cy), cv2.FONT_HERSHEY_SIMPLEX, font, (0, 0, 0) if sum(color) > 380 else (255, 255, 255), thick, cv2.LINE_AA)
        for i in idx:
            if rows["team"][i] == "ball":
                bx, by = rows["px"][i], rows["py"][i]
                frame = triangle.annotate(frame, sv.Detections(xyxy=np.array([[bx - 10, by - 10, bx + 10, by + 10]], dtype=np.float32), class_id=np.array([0])))
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 1.3 * k, thick + 1)
        cv2.rectangle(frame, (24, 24), (24 + tw + 28, 24 + th + 28), (20, 16, 12), -1)
        cv2.putText(frame, label, (38, 38 + th), cv2.FONT_HERSHEY_SIMPLEX, 1.3 * k, (255, 255, 255), thick + 1, cv2.LINE_AA)
        enc.stdin.write(frame.tobytes())
    enc.stdin.close()
    enc.wait()
    cap.release()
    return Path(path).read_bytes()


@app.function(cpu=4, **CPU)
def finalize_video(clip: str, parts: list) -> dict:
    """Join the rendered parts into one mp4 and make a web-sized copy of the source clip."""
    vol.reload()
    Path("/tmp/parts.txt").write_text("".join(f"file '/tmp/p{i}.mp4'\n" for i in range(len(parts))))
    for i, part in enumerate(parts):
        Path(f"/tmp/p{i}.mp4").write_bytes(part)
    quiet = ["ffmpeg", "-y", "-loglevel", "error"]
    subprocess.run(quiet + ["-f", "concat", "-safe", "0", "-i", "/tmp/parts.txt", "-c", "copy", "-movflags", "+faststart", "/tmp/overlay.mp4"], check=True)
    subprocess.run(quiet + ["-i", f"{VOL}/clips/{clip}.mp4", "-vf", "scale='if(gt(iw,1920),1920,1280)':-2", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "25",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", "/tmp/web.mp4"], check=True)
    return {"overlay": Path("/tmp/overlay.mp4").read_bytes(), "web": Path("/tmp/web.mp4").read_bytes()}


def _stitch(results, max_px=40.0):
    """Give tracks that continue across a chunk boundary one player_id, matched on the overlapping warm-up frames."""
    import pandas as pd

    gid, next_id, prev = {}, 1, None
    for res in results:
        cur = pd.DataFrame(res["rows"])
        warm = pd.DataFrame(res["warm"])
        if prev is not None and len(warm) and len(prev):
            a = prev[prev.frame.isin(warm.frame.unique()) & (prev.team != "ball")]
            b = warm[warm.team != "ball"]
            pairs = a.merge(b, on="frame", suffixes=("_a", "_b"))
            pairs["d"] = ((pairs.px_a - pairs.px_b) ** 2 + (pairs.py_a - pairs.py_b) ** 2) ** 0.5
            cand = pairs.groupby(["track_id_a", "track_id_b"]).d.agg(["mean", "size"]).reset_index()
            cand = cand[(cand["mean"] < max_px) & (cand["size"] >= 3)].sort_values("mean")
            used_a, used_b = set(), set()
            for ta, tb in zip(cand.track_id_a, cand.track_id_b):
                if ta in used_a or tb in used_b or ta not in gid:
                    continue
                used_a.add(ta), used_b.add(tb)
                gid[tb] = gid[ta]
        for tid in list(cur.track_id.unique()) + (list(warm.track_id.unique()) if len(warm) else []):
            if tid not in gid:
                gid[tid] = next_id
                next_id += 1
        prev = cur
    return gid


def merge_rows(results, clip):
    """Chunk results -> one table: stitched player_id and one team per player."""
    import pandas as pd

    gid = _stitch(results)
    df = pd.concat([pd.DataFrame(r["rows"]) for r in results], ignore_index=True)
    df["player_id"] = df.track_id.map(gid)
    df.loc[df.team == "ball", "player_id"] = 0
    people = df.team.isin(TEAM_LABELS)
    df.loc[people, "team"] = df[people].groupby("player_id").team.transform(lambda s: s.mode().iloc[0])
    df = df.sort_values(["frame", "player_id"]).reset_index(drop=True)
    df["clip"] = clip
    df["source"] = clip_label(clip)
    return df


def overlay_frames(df, step=1):
    out = []
    for frame, g in df[df.frame % step == 0].groupby("frame"):
        entry = {"frame": int(frame), "t": float(g.t.iloc[0]), "players": [
            {"track_id": int(r.player_id), "team": r.team, "px": int(round(r.px)), "py": int(round(r.py)), "x": float(r.x), "y": float(r.y)}
            for r in g[g.team.isin(TEAMS)].itertuples()]}
        ball = g[g.team == "ball"]
        if len(ball):
            b = ball.iloc[0]
            entry["ball"] = {"px": int(round(b.px)), "py": int(round(b.py)), "x": float(b.x), "y": float(b.y)}
        out.append(entry)
    return out


@app.local_entrypoint()
def setup(clip: str = "2e57b9_0"):
    print(json.dumps(prepare.remote(clip), indent=1))


@app.local_entrypoint()
def run(clip: str = "2e57b9_0", n_chunks: int = 10, refit: bool = False, overlay: bool = True, max_frames: int = 0,
        primary: bool = True, cached: bool = False, publish: bool = True):
    """Fan a clip out over L4 containers and write video/out/*. `--cached` re-merges the last GPU results without re-running them."""
    OUT.mkdir(exist_ok=True)
    t_run = time.time()
    meta = prepare.remote(clip)
    print(f"prepare {time.time() - t_run:.1f} s")
    n = min(meta["frames"], max_frames) if max_frames else meta["frames"]
    fit = meta["teams"]
    if (refit or not fit) and not cached:
        t_fit = time.time()
        fit = fit_teams.remote(clip)
        print(f"fit_teams wall {time.time() - t_fit:.1f} s", fit)
    bounds = [round(i * n / n_chunks) for i in range(n_chunks + 1)]
    spans = [(bounds[i], bounds[i + 1]) for i in range(n_chunks) if bounds[i + 1] > bounds[i]]

    cache = OUT / f"{clip}_chunks.json"
    if cached:
        saved = json.loads(cache.read_text())
        results, wall_ms, t0, run_id = saved["results"], saved["wall_ms"], saved["t0"], saved.get("run_id", "")
        spans = [(r["start_frame"], r["end_frame"]) for r in results]
    else:
        t0 = time.time()
        run_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) if publish else ""
        results = list(process_chunk.map([clip] * len(spans), [s for s, _ in spans], [e for _, e in spans], range(len(spans)), kwargs={"run_id": run_id}))
        wall_ms = round((time.time() - t0) * 1000)
        cache.write_text(json.dumps({"results": results, "wall_ms": wall_ms, "t0": t0, "run_id": run_id}))
    for r in results:
        print(f"chunk {r['chunk']}: frames {r['start_frame']}-{r['end_frame']} rows={len(r['rows']['frame'])} cold={r['cold']} "
              f"queue+boot={r['started_at'] - t0:.1f}s load={r['load_s']}s infer={r['infer_s']}s post={r['post_s']}s pitch={r['frames_with_pitch']}/{r['frames_inferred']} "
              f"clickhouse={r.get('clickhouse')}")

    df = merge_rows(results, clip)
    df.to_parquet(OUT / f"{clip}_rows.parquet", index=False)
    colors = {"home": _ring_color(fit["colors"][0]), "away": _ring_color(fit["colors"][1]), "referee": "#ffd166", "other": "#ffd166", "ball": "#ffffff"}
    frames_done = int(sum(r["frames"] for r in results))
    step = 1 if frames_done <= 1500 else 5
    video = {
        "clip_url": f"{clip}_web.mp4",
        "overlay_url": f"{clip}_overlay.mp4",
        "rows_url": f"{clip}_rows.parquet",
        "clip": clip,
        "label": clip_label(clip),
        "fps": meta["fps"],
        "width": meta["width"],
        "height": meta["height"],
        "gpu": "L4",
        "gpu_containers": len({r["container"] for r in results}),
        "frames_processed": frames_done,
        "ms": wall_ms,
        "status": "done",
        "pitch": {"length_m": PITCH_L, "width_m": PITCH_W},
        "team_colors": colors,
        "shirt_colors": {"home": fit["colors"][0], "away": fit["colors"][1]},
        "overlay_step": step,
        "rows": len(df),
        "timings": {
            "fanout_wall_ms": wall_ms,
            "cold_containers": sum(r["cold"] for r in results),
            "fit_teams": fit,
            "render_wall_ms": None,
            "gpu_seconds": round(sum(r["total_s"] for r in results), 1),
            "chunks": [{k: (round(r[k] - t0, 2) if k == "started_at" else r[k]) for k in
                        ("chunk", "start_frame", "end_frame", "frames", "frames_inferred", "frames_with_pitch", "off_pitch_dropped",
                         "container", "cold", "started_at", "load_s", "infer_s", "post_s", "total_s")} for r in results],
        },
    }
    sent = [r["clickhouse"] for r in results if r.get("clickhouse")]
    if sent:
        video["clickhouse"] = {"table": "video_frames", "progress_table": "video_progress", "match_id": clip, "run_id": run_id,
                               "rows_inserted": sum(c["rows"] for c in sent), "errors": sorted({c["error"] for c in sent if c["error"]})}
    calib = OUT / f"{clip}_calib.json"
    if calib.exists():
        video["calibration"] = json.loads(calib.read_text())
    truth = OUT.parent / "clips" / "st_mot_118577.txt"
    if clip == "soccertrack_118577" and truth.exists():
        from eval_mot import score

        video["accuracy"] = score(df, truth)
        (OUT / f"{clip}_eval.json").write_text(json.dumps(video["accuracy"], indent=1))
        print("accuracy", video["accuracy"])
    video["overlay_frames"] = overlay_frames(df, step)

    def save():
        text = json.dumps(video, separators=(",", ":"))
        (OUT / f"{clip}_video.json").write_text(text)
        if primary:
            (OUT / "video.json").write_text(text)

    save()
    print(f"{len(df)} rows, {frames_done} frames, {video['gpu_containers']} L4 containers, fan-out wall {wall_ms} ms")
    if overlay:
        t1 = time.time()
        cols = ["frame", "team", "px", "py", "bw", "bh", "player_id"]
        parts = list(render_chunk.map(
            [clip] * len(spans), [s for s, _ in spans], [e for _, e in spans],
            [{c: df[(df.frame >= s) & (df.frame < e)][c].tolist() for c in cols} for s, e in spans], [colors] * len(spans)))
        final = finalize_video.remote(clip, parts)
        (OUT / f"{clip}_overlay.mp4").write_bytes(final["overlay"])
        (OUT / f"{clip}_web.mp4").write_bytes(final["web"])
        video["timings"]["render_wall_ms"] = round((time.time() - t1) * 1000)
        save()
        print(f"overlay written, render wall {video['timings']['render_wall_ms']} ms")
    print(f"run wall {time.time() - t_run:.1f} s")


@app.function(**GPU)
def bakeoff(clip: str, truth: dict) -> dict:
    """Compare detector settings on a few frames against ground-truth boxes (recall and precision at IoU > 0.5, no tracking)."""
    import cv2
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    from ultralytics import YOLO

    vol.reload()
    m, calib = _models(), _calib(clip)
    y0, y1 = calib["band"]
    coco_path = Path(VOL) / "weights" / "yolo11x.pt"
    if not coco_path.exists():
        os.chdir("/tmp")
        YOLO("yolo11x.pt")
        coco_path.write_bytes(Path("/tmp/yolo11x.pt").read_bytes())
        vol.commit()
    models = {"football": m["player"], "coco_person": YOLO(str(coco_path)).to("cuda")}

    def detect(model, frame, tile_w, scale, conf, classes):
        w = frame.shape[1]
        xs = np.linspace(0, w - tile_w, int(np.ceil(w / (tile_w * 0.8)))).astype(int)
        size = int(np.ceil(max(tile_w, y1 - y0) * scale / 32) * 32)
        res = model([frame[y0:y1, x : x + tile_w] for x in xs], imgsz=size, verbose=False, half=True, conf=conf, classes=classes)
        boxes = []
        for x, r in zip(xs, res):
            b = r.boxes.xyxy.cpu().numpy()
            keep = ((b[:, 0] > 2) | (x == 0)) & ((b[:, 2] < tile_w - 2) | (x + tile_w >= w))
            boxes.append(np.c_[b[keep] + [x, y0, x, y0], r.boxes.conf.cpu().numpy()[keep]])
        b = np.concatenate(boxes)
        idx = cv2.dnn.NMSBoxes([[v[0], v[1], v[2] - v[0], v[3] - v[1]] for v in b.tolist()], b[:, 4].tolist(), conf, 0.5)
        b = b[np.array(idx).reshape(-1)] if len(idx) else b[:0]
        feet = _lut_metres(calib, np.c_[(b[:, 0] + b[:, 2]) / 2, b[:, 3]]) if len(b) else np.zeros((0, 2))
        on = (feet[:, 0] >= -3) & (feet[:, 0] <= PITCH_L + 3) & (feet[:, 1] >= -3) & (feet[:, 1] <= PITCH_W + 3)
        return b[on]

    def iou(a, b):
        x1, y1_ = np.maximum(a[:, None, 0], b[None, :, 0]), np.maximum(a[:, None, 1], b[None, :, 1])
        x2, y2 = np.minimum(a[:, None, 2], b[None, :, 2]), np.minimum(a[:, None, 3], b[None, :, 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1_, 0, None)
        area = lambda r: (r[:, 2] - r[:, 0]) * (r[:, 3] - r[:, 1])
        return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)

    variants = [("football", 1280, 1.0, 0.25, [1, 2, 3]), ("football", 1280, 1.0, 0.1, [1, 2, 3]), ("football", 1024, 1.5, 0.25, [1, 2, 3]), ("football", 640, 2.0, 0.25, [1, 2, 3]),
                ("coco_person", 1280, 1.0, 0.25, [0]), ("coco_person", 1024, 1.5, 0.25, [0]), ("coco_person", 640, 2.0, 0.25, [0])]
    frames = {}
    cap = cv2.VideoCapture(f"{VOL}/clips/{clip}.mp4")
    for f in sorted(int(k) for k in truth):
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        frames[f] = cap.read()[1]
    out = []
    for name, tile_w, scale, conf, classes in variants:
        hit = total = preds = 0
        t0 = time.time()
        for f, frame in frames.items():
            b, g = detect(models[name], frame, tile_w, scale, conf, classes), np.array(truth[str(f)])
            total, preds = total + len(g), preds + len(b)
            if len(b):
                m_ = iou(g, b)
                gi, pi = linear_sum_assignment(-m_)
                hit += int((m_[gi, pi] > 0.5).sum())
        out.append({"model": name, "tile_w": tile_w, "scale": scale, "conf": conf, "recall": round(hit / total, 3), "precision": round(hit / max(preds, 1), 3),
                    "s_per_frame": round((time.time() - t0) / len(frames), 3)})
    return {"frames": sorted(frames), "variants": out}


@app.local_entrypoint()
def detectors(clip: str = "soccertrack_118577", n: int = 12):
    import pandas as pd

    gt = pd.read_csv(OUT.parent / "clips" / "st_mot_118577.txt", header=None, usecols=range(6), names=["frame", "id", "x", "y", "w", "h"])
    picks = [int(v) for v in pd.Series(sorted(gt.frame.unique())).iloc[:: max(1, gt.frame.nunique() // n)][:n]]
    truth = {str(f): [[r.x, r.y, r.x + r.w, r.y + r.h] for r in gt[gt.frame == f].itertuples()] for f in picks}
    res = bakeoff.remote(clip, truth)
    (OUT / f"{clip}_detector_bakeoff.json").write_text(json.dumps(res, indent=1))
    for v in res["variants"]:
        print(v)
