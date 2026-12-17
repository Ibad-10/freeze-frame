# vdesk: the VIDEO wow moment, end to end (backend + data). Opus. Deadline 17:15, then bug fixes only

Ibad: "The video is the main wow moment. Everything must be in it: the chatbot, the selected player, asking questions, everything."

You own **`api/video_desk.py`** (a FastAPI router mounted in `api/main.py` with ONE line, `app.include_router(video_desk.router)`, and nothing else in main.py) plus `api/cache/video_*`. The web agent owns the UI. Post your endpoint shapes to `../web/INBOX.md` (prepend, newest first) as soon as each one works.

Data: `../video/out/2e57b9_0_rows.parquet` (sample clip, used by the web now; 59.6 s, 9 L4 containers) and `../video/out/soccertrack_118577_rows.parquet` (rows in metres: track id, team, x, y, t, plus pixels). `../video/out/*_video.json` has the homography and overlay frames. ClickHouse `video_frames` has the streamed rows. Use the read-only ClickHouse env (`CLICKHOUSE_*_READONLY`) and the secrets already in the api process env. **Never read .env.**

Build these, in order, testing each with curl:
1. `GET /api/video/moments?clip=` gives 5-8 tactic moments from the tracks: line_gap (adjacent back-line pair around the ball's y), counter_press (3+ players within 5 m of the ball carrier within 5 s), overload (3v1 within 15 m of the ball), sprint (>7 m/s for at least 1 s), high_line (defensive line height), compact_block. Same shape as `api` moments (`facts` with real numbers). Reuse `api/cache/moments_video_2e57b9_0.json` logic if useful.
2. For each moment, **Gaffer beats**: reuse the api's existing pundit → verifier → TTS functions (import them, don't copy). Voice `9rR45HW0vcBmpCbkc4m9`, model `eleven_v3` with tags. Beats include `at_word` draws whose refs are video track ids (ring, line, gap with metres, arrow). Refer to players as "number N in blue" if `jersey` exists (the video agent is reading numbers), else by role. **Prewarm everything to disk on startup in a background thread.**
3. `GET /api/video/commentary?clip=` gives continuous play-by-play every ~5 s, from the tracks (ball carrier = nearest to the ball, direction, speed km/h, nearest presser in metres), with TTS `eleven_flash_v2_5` (same voice). Prewarm all of it.
4. `GET /api/video/player/{track_id}?clip=&t=` gives the Player Monitor for a track: speed now and top, distance, HSR, sprints, the fatigue trend over the clip, `series` for a sparkline, `jersey`, and the team. Same field names as `/api/player` where they apply. Label the load "from tracking, not a medical assessment".
5. `POST /api/video/ask {clip, question, t, track_id?, area?}` answers from the tracks (pandas/ClickHouse, or reuse the ask agent's agent with a `video_frames` tool). Return `answer` first, then `numbers`, `draws`, `followups`[2-3] and `trace_url`. Under 8 s.
Langfuse: trace each as the api does (`video.moment`, `video.ask`, `video.commentary`), session = clip.
Write PROGRESS.md with a timestamped line per step. Honesty: every number comes from the rows. Never invent names.
