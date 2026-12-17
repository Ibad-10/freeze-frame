# Football video analysis on a Modal GPU (researched 17 Dec 2026; not run yet)

## Pick: roboflow/sports soccer pipeline (repo is MIT)
```bash
pip install git+https://github.com/roboflow/sports.git
cd examples/soccer && pip install -r requirements.txt && ./setup.sh   # gdown, no Roboflow key
python main.py --source_video_path data/2e57b9_0.mp4 --target_video_path data/out.mp4 --device cuda --mode RADAR
```
- **Weights:** three models downloaded from Google Drive by gdown. Cache them in a `modal.Volume`, because Drive has download quotas.
  - `football-player-detection.pt` (17PXFNlx-jI7VjVo_vQnB1sONjRyvoB-q)
  - `football-ball-detection.pt` (1isw4wx-MK9h9LMr36VvIWlJD6ppUvw7V)
  - `football-pitch-detection.pt` (1Ma5Kt86tgpdjCTKfum79YMgNnSjcoOyf)
- **How it works:**
  - Players, goalkeepers and referees: YOLO at imgsz 1280.
  - Ball: YOLO over 640×640 slices (`sv.InferenceSlicer`).
  - Pitch: 32 keypoints, then a homography (`ViewTransformer`) maps each player's feet onto the pitch.
  - Teams: SigLIP, then UMAP, then KMeans(2).
  - Tracking: `sv.ByteTrack`.
- **Modes:** PITCH_DETECTION, PLAYER_DETECTION, BALL_DETECTION, PLAYER_TRACKING, TEAM_CLASSIFICATION, RADAR.
- **Pitfalls:**
  - It writes a rendered video only. We must add a dump of `(frame, track_id, team, x, y)` rows for ClickHouse.
  - Pitch units are probably cm (12000×7000), so divide by 100. Unverified.
  - It processes one frame at a time; there is no batching.
  - `--device` defaults to cpu, so always pass cuda.
- **Licences:**
  - YOLO via ultralytics is AGPL-3.0: fine for a hackathon, a problem for a product.
  - The licence of the football weights isn't stated.
  - RF-DETR (Apache-2.0) has no football weights.
- **Fallbacks on Hugging Face:**
  - Players: `uisikdag/yolo-v8-football-players-detection` (no licence stated).
  - Pitch: `Simon9/football-field-detection-roboflow` needs a Roboflow key.

## Fanning out on Modal
1. Put the video and the weights on a Volume.
2. Cut the video into N chunks with ffmpeg, overlapping by 1–2 s.
3. `@app.function(gpu="L4", volumes=..., max_containers=10)` `process(chunk)`, then `for rows in process.map(chunks): insert into ClickHouse`.
4. **Fit the team classifier once** on the whole video before fanning out. Otherwise each chunk can come back with the teams' labels swapped.
5. Track IDs restart in every chunk. Namespace them as `chunk*100000 + id`.
6. Smooth the homography over time, because pitch keypoints are noisy when few are visible.

Closest Modal examples: `blender_video` (parallel video), `finetune_yolo`, `webrtc_yolo` (real-time streaming), `batched_whisper`.

## Time for a 30 s 1080p clip (750 frames; estimate, not benchmarked)
| Setup | Wall time |
|---|---|
| 1 × L4 (~4–8 fps) | ~2–5 min including cold start |
| 10 × L4 via `.map` | ~1–2 min cold, ~30–45 s warm |

The cold start dominates, so bake the weights into the image or Volume and warm the containers before the demo. L4 is the best value; an H100 gains little here.

## Test clips
- Roboflow samples: `gdown 12TqauVZ9tLAv8kWxTTBFWtgt2hNQ4_ZF -O 0bfacc_0.mp4` and `gdown 19PGw55V8aA6GZu5-Aac5_9mCy3fNxmEf -O 2e57b9_0.mp4`. They're about 30 s of DFL broadcast footage. **The licence to show them is unclear, so say "research sample" on screen.**
- Kaggle DFL Shootout: terms not checked; probably competition use only.
- Stock footage (Pexels and similar): usually no wide view of the pitch, so the keypoints fail.

## How it fits the demo
- **Organisers provide video:** process it with `.map` across 10 GPUs. The Modal dashboard full of containers is the tiebreaker shot. The rows stream into ClickHouse, and the rest of the product runs on them.
- **No video:** run one sample clip as a proof that "any camera" works (N1), while Metrica drives the main live board.
