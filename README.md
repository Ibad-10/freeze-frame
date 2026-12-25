# Freeze Frame

**Insight at the speed of the match.**

Built in one day at Cottage Clásico '26, Craven Cottage, for Track 2: Modal "The Moment Machine".

Match analysis usually arrives after the moment has gone. Freeze Frame works while the match plays. A live commentator calls the play. When something matters, the picture freezes. The Gaffer explains it out loud, drawing on the pitch or the video as he talks. Fans can then drag defenders to ask "what if?", tap a player to see his fatigue and load, type a question, or phone the Gaffer and ask him live.

- **Live site:** https://freezeframe-live.vercel.app
- **App:** https://freezeframe-live.vercel.app/app
- **How it works page:** https://freezeframe-live.vercel.app/how.html
- **Code:** https://github.com/Ibad-10/freeze-frame
- **Demo story, models and agents:** [DEMO.md](DEMO.md)

## What you can do

| Feature | What the fan sees | How it works |
|---|---|---|
| Live commentary | Play-by-play voice and captions during the replay: "Walker... finds Foden. Cleared by Laporte." | Lines built from StatsBomb events in ClickHouse (passes, carries, pressures, shots). ElevenLabs Flash v2.5. On video, built from GPU tracking: ball carrier, speed, nearest presser |
| Freeze and explain | The play stops, the Gaffer explains with feeling, and ink draws on each spoken word | Moment detectors in SQL and pandas. The pundit script comes from the Modal Model APIs model (DeepSeek V4.1 Flash) and from Mistral. A verifier checks every number against ClickHouse. ElevenLabs v3 voice with word timestamps drives the ink |
| Telestrator ink | Rings, the defensive line, gap brackets with metres, run arrows, zones | rough.js marks with a word clock. On video, a pitch-to-pixel homography (about 1 px error) |
| What if | Drag one or more defenders and get "+42 m² of space won" and the chance of conceding | 10,000 Monte Carlo futures over Spearman pitch control on Modal L4 GPUs (up to 20 containers), with common random numbers and a 95% interval |
| Player Monitor | Tap a player: photo, live speed, distance, high-speed running, sprints, a 15-minute fatigue forecast, load risk, and a pass network | ClickHouse window queries over 1.3M frames. Fatigue is high-speed running against the player's own first 15 minutes. Forecast by GPU Monte Carlo. Load is labelled "from tracking, not a medical assessment" |
| Live strip | Tactics, fatigue and load always visible during play | Fresh numbers polled from the API as the replay clock moves |
| Ask | A chat thread with the Gaffer about any player or moment | A tool-using agent writes SQL and Python and runs it in a **Modal Sandbox**. Answers carry the code, the numbers and a Langfuse trace |
| Call the Gaffer | A live voice call. Ask anything and he answers with real numbers | ElevenLabs Agent with webhook tools for match overview, ask_match_data and run_what_if, served by our Modal API |
| Video | Real footage tracked on GPUs, with speed pills, a mini radar, voiced moments (sprints, a line gap, team shape) and ink on the video | YOLO person detection on Modal L4 fanned out over chunks, tracking, team clustering and homography. Rows streamed into ClickHouse |

## Models and services

| Job | Model or service |
|---|---|
| Pundit scripts, verifier, Ask agent | Modal Model APIs (DeepSeek V4.1 Flash), Mistral medium |
| Gaffer voice | ElevenLabs `eleven_v3`, voice "Nathaniel" (British live football commentator) |
| Live commentary voice | ElevenLabs `eleven_flash_v2_5`, same voice |
| Voice call | ElevenLabs Agents (`eleven_flash_v2`) with webhook tools into our API |
| Pitch control, what-if, fatigue forecast, substitution simulation | Our own vectorised array code on Modal L4 GPUs |
| Player detection on video | YOLO11x person detector on Modal L4, recall 0.97 on SoccerTrack |
| Agent-written code | Modal Sandboxes |
| Storage and live queries | ClickHouse Cloud |
| Tracing | Langfuse (traces synced back into ClickHouse) |

## Architecture

```mermaid
flowchart LR
  subgraph Data
    SB[StatsBomb events + 360] --> CH[(ClickHouse Cloud)]
    MET[Metrica tracking] --> CH
    VID[Match video] --> GPU1[Modal L4: detect + track + homography] --> CH
  end
  subgraph Modal
    API[FastAPI on Modal<br/>freeze-frame-api]
    MC[GPU Monte Carlo<br/>pitch control, what-if, forecast]
    LLM[Model APIs<br/>DeepSeek V4.1 Flash]
    SBX[Modal Sandbox<br/>agent-written code]
  end
  CH <--> API
  API --> MC
  API --> LLM
  API --> SBX
  API --> EL[ElevenLabs<br/>v3 Gaffer, Flash commentary]
  API --> LF[Langfuse traces]
  LF --> CH
  WEB[Web app on Vercel<br/>React, three.js, rough.js] <--> API
  CALL[ElevenLabs voice agent] -->|webhook tools| API
  WEB --- CALL
```

### One moment, end to end

```mermaid
sequenceDiagram
  participant W as Web (replay clock)
  participant A as API (Modal)
  participant C as ClickHouse
  participant M as Model APIs
  participant V as Verifier
  participant E as ElevenLabs
  W->>A: GET /api/commentary (60 s ahead)
  A->>C: events in window
  A->>E: Flash TTS (cached)
  W->>A: moment reached, GET /api/moment/{id}
  A->>C: frames + freeze at t
  A->>M: pundit script with facts
  M-->>A: beats + draws (at_word)
  A->>V: check every number with SQL
  V->>C: recompute
  A->>E: v3 TTS with word timestamps
  A-->>W: beats, audio, word_times, draws
  W->>W: freeze, play voice, ink on each word
```

## ClickHouse schema

| Table | Engine | Rows | Order by | What |
|---|---|---|---|---|
| `frames` | MergeTree | 3.96M | match_id, t, id | Player and ball positions in metres (Euro 2024 final, Metrica Game 1, video) |
| `metrica_raw` | MergeTree | 3.28M | side, id, frame | Raw 25 Hz Metrica tracking |
| `freeze` | MergeTree | 47K | match_id, t, id | StatsBomb 360 freeze-frames |
| `events` | MergeTree | 5K | match_id, t, id | Passes, carries, shots, pressures and more |
| `load_5min` | MergeTree | 447 | match_id, t, id | Distance and high-speed running per player per 5 minutes |
| `moments` | MergeTree | 16 | match_id, t, id | Detected moments with facts |
| `player_names` | ReplacingMergeTree | 29 | match_id, id | Known names (Rodri, Lamine Yamal) |
| `video_frames`, `video_progress` | MergeTree | streaming | match_id, t, id | GPU tracking rows, streamed chunk by chunk |
| `draw_log`, `ask_log` | MergeTree | grows | | Every ink mark and every question |
| `lf_traces`, `lf_observations`, `lf_scores` | ReplacingMergeTree | 44K | trace_id, id | Langfuse traces synced back into ClickHouse (`scripts/langfuse_to_clickhouse.py`) |

Queries run in 10-90 ms. The footer ticker reads `system.query_log` live.

## Langfuse traces

```mermaid
flowchart TD
  T[moment.analyze · agent] --> R[ch.query · retriever]
  T --> P[model.pitch_control · tool]
  T --> G[llm.pundit · generation]
  T --> V[verifier · guardrail]
  V --> S[score: verified 0/1]
  Q[ask.player · agent] --> SQ[query_clickhouse · tool]
  Q --> SB[run_python · Modal Sandbox]
  C[commentary · tts]
```

Each trace carries session = match id, the moment id and the clock time. Scores record whether every number was verified.

## Honesty rules

- Every number comes from a query, and the verifier rejects any claim it can't recompute.
- We say **load**, never injury: "Load risk from tracking, not a medical assessment."
- Video players are anonymous, so they are shown as "Player 7" and never given invented names.
- Model outputs are labelled "model estimate", with 95% intervals.

## Maths

Pitch control follows Spearman (2018), checked against Laurie Shaw's LaurieOnTracking code: mean absolute error 0.003 per cell. Speed uses Savitzky-Golay smoothing. High-speed running is above 5.5 m/s; a sprint is above 7 m/s for at least 1 s. See `research/MATHS_AUDIT.md` and `web/public/METHODS.md`.

## The live site is a saved replay

The GPUs are switched off to stop the daily bill. The website plays saved files from `web/public/snapshot`: the full match, every moment, player stats, the commentary clips recorded so far, player answers that passed the number check, and one real GPU what-if run per moment. New simulations, new questions and calls to the Gaffer need the live server. To test those, [contact Ibad](https://github.com/Ibad-10).

- **Turn it back on:** deploy the two Modal apps below, then build the website with `VITE_LIVE_API=https://<your-modal-api-url>`.
- **Turn it off again:** remove `VITE_LIVE_API`, redeploy the site, then run `modal app stop` for `freeze-frame-api`, `moment-models` and `moment-sandbox`.
- **Refresh the saved files:** `python deploy/snapshot.py <raw_dir> --live` while the API is up.
- **Publish it:** `vercel deploy --prod` in `web/`, then `vercel alias set <deployment-url> freezeframe-live.vercel.app`. That address does not follow new deployments by itself.
- **Check it:** `npm run build`, `npx vite preview --port 4319`, then `node static.mjs` in `web/`. It blocks every outside request.

## Run it

```bash
python -m venv .venv && .venv/Scripts/pip install -r api/requirements.txt
cd api && ../.venv/Scripts/python -m uvicorn main:app --port 8000
cd web && npm i && npm run dev            # http://localhost:5173
modal deploy models/modal_models.py       # GPU models + Model APIs pundit
modal deploy deploy/modal_api.py          # hosted API
```

Secrets live in `.env` (see `.env.example`) and in Modal Secrets. Nothing secret is committed.

## Data credits

StatsBomb open data (Euro 2024 final, events and 360). Metrica Sports sample data. SoccerTrack v2 (Scott et al., CC BY 4.0). Player photos from Wikimedia Commons. No club logos or broadcast footage.
