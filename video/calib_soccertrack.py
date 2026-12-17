"""Fixed-camera calibration for the SoccerTrack v2 panoramic clip: image pixels -> pitch metres.

Uses the dataset's own files in clips/: fisheye intrinsics (K, D, Knew) and the 65 hand-annotated
pitch keypoints (pitch metres, origin at the far-left corner, 105 x 68). The dataset homography
alone is 1.3 m off at the median on those keypoints (13.7 m at the far corner), so this fits:
  undistort (fisheye) -> homography (least squares on the 65 points) -> thin-plate-spline residual.
Accuracy is reported leave-one-out. The result is a lookup table sampled every `STEP` pixels,
NaN outside the pitch, saved as out/<clip>_px2m.npz and uploaded to the Volume under calib/.

    .venv/Scripts/python calib_soccertrack.py
"""
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator

HERE = Path(__file__).parent
CLIP = "soccertrack_118577"
PREFIX = HERE / "clips" / "st_raw_118577_118577"
STEP = 4
W, H = 4096, 1080


def project(h, pts):
    return cv2.perspectiveTransform(np.asarray(pts, dtype=np.float64).reshape(-1, 1, 2), h).reshape(-1, 2)


def fit(raw, und, pitch):
    h, _ = cv2.findHomography(und, pitch)
    resid = RBFInterpolator(raw / 1000, pitch - project(h, und), kernel="thin_plate_spline", smoothing=0.01)
    return lambda r, u: project(h, u) + resid(r / 1000)


def main():
    z = np.load(f"{PREFIX}_camera_intrinsics.npz")
    k, d, knew = z["K"], z["D"], z["Knew"]
    kp = json.loads(Path(f"{PREFIX}_keypoints.json").read_text())
    pitch = np.array([[float(v) for v in key.strip("()").split(",")] for key in kp])
    raw = np.array(list(kp.values()), dtype=np.float64)
    undistort = lambda p: cv2.fisheye.undistortPoints(np.asarray(p, dtype=np.float64).reshape(-1, 1, 2), k, d, P=knew).reshape(-1, 2)
    und = undistort(raw)

    idx = np.arange(len(pitch))
    loo = np.array([np.linalg.norm(fit(raw[idx != i], und[idx != i], pitch[idx != i])(raw[i : i + 1], und[i : i + 1]) - pitch[i]) for i in idx])
    dataset_h = np.linalg.inv(np.load(f"{PREFIX}_homography.npy"))
    dataset_err = np.linalg.norm(project(dataset_h, und) - pitch, axis=1)

    model = fit(raw, und, pitch)
    gx, gy = np.meshgrid(np.arange(0, W, STEP, dtype=np.float64), np.arange(0, H, STEP, dtype=np.float64))
    grid = np.stack([gx.ravel(), gy.ravel()], axis=1)
    lut = model(grid, undistort(grid)).reshape(gy.shape[0], gy.shape[1], 2).astype(np.float32)

    # keep only the pitch as seen in the image: the outline through the touchline keypoints, grown by 30 px
    far = raw[pitch[:, 1] == 0][np.argsort(pitch[pitch[:, 1] == 0][:, 0])]
    near = raw[pitch[:, 1] == 68][np.argsort(pitch[pitch[:, 1] == 68][:, 0])]
    mask = np.zeros((H, W), np.uint8)
    cv2.fillPoly(mask, [np.vstack([far, near[::-1]]).astype(np.int32)], 1)
    mask = cv2.dilate(mask, np.ones((61, 61), np.uint8))
    lut[mask[::STEP, ::STEP] == 0] = np.nan
    ys = np.where(mask.any(axis=1))[0]
    band = np.array([max(0, ys.min() - 70), min(H, ys.max() + 12)])

    stats = {
        "clip": CLIP,
        "method": "fisheye undistort + homography + thin-plate-spline residual, fitted on the dataset's 65 annotated pitch keypoints",
        "keypoints": len(pitch),
        "leave_one_out_error_m": {"median": round(float(np.median(loo)), 2), "mean": round(float(loo.mean()), 2), "p90": round(float(np.quantile(loo, 0.9)), 2), "max": round(float(loo.max()), 2)},
        "dataset_homography_error_m": {"median": round(float(np.median(dataset_err)), 2), "max": round(float(dataset_err.max()), 2)},
        "step_px": STEP,
        "band_px": band.tolist(),
        "credit": "SoccerTrack v2, Scott et al., CC BY 4.0",
    }
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    np.savez_compressed(out / f"{CLIP}_px2m.npz", lut=lut, step=np.array(STEP), band=band)
    (out / f"{CLIP}_calib.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))
    inside = lut[~np.isnan(lut[..., 0])]
    print("lut", lut.shape, "x range", inside[:, 0].min(), inside[:, 0].max(), "y range", inside[:, 1].min(), inside[:, 1].max())


if __name__ == "__main__":
    main()
