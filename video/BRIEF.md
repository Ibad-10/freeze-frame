# Brief: video analysis on Modal GPUs (the primary feed)

You own `video/`. Build the pipeline that turns match video into player and ball positions in metres, fanned out across Modal L4 GPUs. This is our strongest answer to Modal's wish ("best use of serverless GPUs").

**Read first:** `../research/VIDEO_PIPELINE.md`, which has the weights, the Google Drive file ids, the pitfalls and the fan-out pattern.

## Build
1. **Clip.** Download the roboflow sample `2e57b9_0.mp4` with `pip install gdown`, then `gdown 19PGw55V8aA6GZu5-Aac5_9mCy3fNxmEf`. It's about 30 s of broadcast footage. Label it "research sample clip" everywhere.
   - If a SoccerTrack v2 clip (CC BY 4.0) is available in `video/clips/`, prefer it; the orchestrator will put it there if the Hugging Face access is accepted.
2. **Modal app `moment-video`** in `video/modal_video.py`:
   - A `modal.Volume` named `moment-video-vol` holds the weights (from the roboflow/sports `setup.sh` Drive ids) and the clips. Download the weights once into the Volume, never on every run.
   - The image installs `git+https://github.com/roboflow/sports.git`, `supervision`, `ultralytics`, `transformers`, `umap-learn`, `scikit-learn`, `opencv-python-headless` and `ffmpeg`.
   - `fit_teams(clip)`: one GPU pass over sampled player crops (SigLIP, UMAP, KMeans) that saves the fitted team classifier to the Volume.
   - `process_chunk(clip, start_frame, end_frame)` with `gpu="L4"`: detect players, ball and pitch keypoints, track with ByteTrack, apply the saved team classifier, then map each player's feet to pitch metres with a homography (smooth it over time).
     - Returns rows `{frame, t, track_id (namespaced chunk*100000+id), team, px, py, x, y, conf}`.
     - Check the pitch units: the radar config may be in cm; we need metres, 105 × 68.
   - `run(clip, n_chunks=10)`: splits the clip, runs `process_chunk.map(...)` with `max_containers=10`, merges the results, and writes `video/out/<clip>_rows.parquet` plus `video/out/video.json` in the contract shape (`../contracts/CONTRACT.md`, GET /api/video: `overlay_frames` with px/py and x/y, `gpu_containers`, `frames_processed`, `ms`).
   - Record the real timings: wall time and per-chunk times.
3. **Rendered overlay.** Write `video/out/<clip>_overlay.mp4`, the clip with ellipse rings under each player in team colours (supervision's annotators are fine), for the UI's video panel.
4. **"Live" mode** (stretch): a `@modal.asgi_app` or a function that processes the clip in 2-second windows in order and pushes rows to a `modal.Queue` named `moment-live-rows`, so the backend can stream them as a live feed.

## Rules
- You **may** run `modal run`, `modal deploy`, `modal volume` and `modal app stop`. GPU is L4 only, `max_containers` at 10 or fewer, timeouts of 600 s or less, and `min_containers=0`.
- Budget: keep total GPU time under about 1 hour. Never loop runs unattended.
- Python: create your own venv in `video/` with `uv venv` (`uv` is installed), or use `../.venv`.
- Test: `test_video.py` with asserts:
  - the rows have x within [−5, 110] and y within [−5, 73];
  - at least 15 tracks are present in the middle frame;
  - both teams are present.
- Never commit; you may delete the clips.
- **Times:**
  - weights in the Volume and one chunk working by 16:00;
  - full fan-out plus `video.json` by 16:30;
  - overlay mp4 by 16:50;
  - live mode only after that.
