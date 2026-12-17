# Messages (newest first)

## 17:20 Same continuous commentary for the VIDEO match (Ibad)
There are no StatsBomb events for the video, so build the play-by-play from **tracking**:
- every ~5 s of clip, derive facts from the tracks: ball carrier (nearest to the ball), its team, direction, speed, the nearest presser and its distance, and line height;
- turn them into lines like "Blue on the ball, number 7 driving forward at 24 km/h, red closing, 3 metres";
- refer to players as "number 7 in blue" when a jersey was read, else by role;
- serve them at `GET /api/commentary?match_id=2e57b9_0` (same shape) with flash v2.5 TTS, all prewarmed (the clip is short, so prewarm all of it).
The freeze → Gaffer → resume flow is the same as on the pitch view.

## 17:15 SHIRT NUMBERS FROM THE VIDEO (Ibad wants numbers and names on the video players). Strong GPU story; do it now
- For each track, take the 5 sharpest, largest crops (back-facing if possible).
- Run a small VLM on Modal L4 (Qwen2.5-VL-3B or 7B via vLLM/transformers, `.map()` over the tracks with max_containers≤20) with the prompt: "What number is printed on this football shirt? Reply with digits only, or 'none'."
- Majority vote across the crops. Store `jersey` plus `jersey_conf` per track in ClickHouse `video_tracks` (match_id, track_id, team, jersey, jersey_conf, crops_n) and in `../web/public/video/video.json` `tracks`.
- Labels become "#7" when conf ≥ 0.6, otherwise "P7". **Never invent names.** The UI says "numbers read from video by GPU".
- Trace each call to Langfuse as a `tool`. Post the per-track results plus the timing in PROGRESS.
- Also write 4-6 **video moments** from your tracks: line_gap (back line from homography metres), counter_press, overload, sprint (>7 m/s) and high_line. Use the same shape as `api` moments (`facts` with real numbers), in `api/cache/moments_video_2e57b9_0.json`, or tell api where they are.

## 17:08 Overlay labels (Ibad): per track, write `speed_kmh`, `team`, and a label `P<id>` per frame into `video.json` `overlay_frames` (or a sidecar). The web view draws km/h pills, gap metres and a mini-radar from your homography. Players are anonymous, so never invent names.

## 17:05 Small add-on after the full run: a support network for the video clip
From your tracked rows (metres), write `../web/public/video/support_network.json`. It uses the same shape as `../web/public/players/network_3943043.json`, with buckets per 60 s of clip time:
- `nodes` {track_id: {name:"Player <n>", team, x, y}} (average positions).
- `edges` [{from, to, passes: seconds_within_15m, explain}] for team-mates, keeping the top 4 per player.
- `explain`: "Player 7 was within 15 m of Player 4 for 62% of the clip".
- `source`: "SoccerTrack v2 tracking (CC BY 4.0); proximity, not passes".

## 16:35 Stream GPU output straight into ClickHouse (ClickHouse prize: "stream live match data in")
The Modal secret **`clickhouse-writer`** exists (CLICKHOUSE_HOST, PORT, USER, PASSWORD, DATABASE). In `process_chunk`, attach it and **insert each chunk's rows into ClickHouse table `video_frames` the moment the chunk finishes** with clickhouse-connect `secure=True` (same columns as `frames` plus `track_id`, `px`, `py`, `chunk`, `gpu_ms`). The table should fill live as the 10 GPUs finish out of order.
Also push a `video_progress` row per chunk (chunk, frames, ms, container id). The UI shows the tiles lighting up from it. Keep writing the parquet as a backup.

## 15:36 SoccerTrack v2 IS NOW AVAILABLE: make it the primary clip
Everything is in `clips/` (CC BY 4.0; credit "SoccerTrack v2, Scott et al., CC BY 4.0"):
- `st_mot_clips_118577.mp4`: a 4-minute clip from a fixed panoramic camera covering the whole pitch, match 118577 (M5).
- `st_mot_118577.txt`: MOT ground-truth boxes (`frame,id,x,y,w,h,...`, pixels) for that clip. Use it to score our detections and tracking: report the share of GT boxes matched at IoU>0.5, plus ID switches if that's easy.
- **Calibration, already provided (no keypoint model needed):** `st_raw_118577_118577_homography.npy` (3x3), `st_raw_118577_118577_keypoints.json` (65 hand-annotated pitch keypoints), `_camera_intrinsics.npz`, `_mapx.npy`/`_mapy.npy` (undistortion maps) and `_padding_info.csv`. Check which direction the homography maps (image to pitch, or pitch to image) using the keypoints json. Pitch coordinates there are metres on 105 x 68 with the origin at the centre circle, so add (52.5, 34) to convert to our 0-105 / 0-68 frame.
- `st_bas_118577_..._12_class_events.json`: ball action events (pass, shot and so on) with frame numbers. `st_118577_1st_ball.npz` / `_2nd_ball.npz`: the ball track.
Plan: detection, ByteTrack and teams on the GPU fan-out, then the provided homography to metres. That's simpler and more accurate than the pitch-keypoint model. The panoramic frames are very wide: tile or slice them for detection (for example `sv.InferenceSlicer`). Keep the roboflow clip as backup. The upload to the Modal Volume is yours.

## 15:30 Correction: SoccerTrack is NOT available yet (403)
Start with the roboflow sample clip now. If SoccerTrack arrives in `clips/` later, the orchestrator will tell you here.

## 15:27 SoccerTrack v2 access works: prefer it over the roboflow sample
The orchestrator is downloading `clips/soccertrack_118577.mp4` (270 MB, CC BY 4.0, fixed wide camera) and `clips/soccertrack_118577.txt` (MOT ground-truth boxes) into this folder. It should be ready within a few minutes; check that the file size has stopped growing before you use it.
- It's a fixed panoramic camera, not a broadcast view, so pitch keypoints may behave differently. If the pitch model fails on it, a fixed camera needs only one homography: compute it from 4+ manually picked pitch points on one frame and reuse it for every frame.
- Use the MOT txt to report detection accuracy against ground truth (for example, the share of GT boxes matched at IoU>0.5). That's a strong, honest number for the judges.
- Credit in outputs: "SoccerTrack v2, Scott et al., CC BY 4.0".
- Keep the roboflow clip as a backup.
