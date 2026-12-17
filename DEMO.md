# Freeze Frame: demo story (2 minutes, no slides)

## The pitch in one line

Match insight usually arrives after the moment has gone. Freeze Frame explains fatigue, load and tactics while the match plays, with a live commentator, a Gaffer who freezes the picture and draws on it, and GPU simulations that answer "what if?".

## The 2-minute script

| Time | Do this | Say this |
|---|---|---|
| 0:00 | Open the landing page, then **Live match** | "This is the Euro 2024 final, replayed as a live feed into ClickHouse." |
| 0:10 | Press **Kick off, with commentary** | "A live commentator calls every pass from the real event data. Watch the strip: tactics, fatigue and load update as it plays." |
| 0:30 | It freezes on a moment | "When something matters, it freezes. The Gaffer explains, and the ink lands on each word he says. Every number was checked against ClickHouse before he said it." |
| 0:50 | Drag one or two defenders | "What if Stones had stepped in? That's 10,000 futures on Modal GPUs, in about a second: space won in square metres, and the chance of conceding." |
| 1:10 | Tap a player | "The Player Monitor: live speed, high-speed running against his own first 15 minutes, a fatigue forecast, and load risk, which is from tracking, not medical." |
| 1:25 | Ask tab, then **Call the Gaffer** | "Ask anything. The agent writes its own query and runs it in a Modal Sandbox. Or just phone the Gaffer." |
| 1:40 | **Video** tab | "And it works on raw video. Modal GPUs tracked every player, and the same Gaffer and ink work on the footage." |
| 1:55 | Point at the ClickHouse ticker and a Langfuse link | "ClickHouse queries come back in milliseconds, and every agent step is traced in Langfuse." |

## What happens behind each feature

```mermaid
flowchart TD
  K[Kick off] --> R[Replay clock, 1x 'live']
  R --> C[Live commentary<br/>events from ClickHouse, ElevenLabs Flash]
  R --> L[Live strip<br/>tactics, fatigue, load from ClickHouse]
  R --> D{Moment reached?}
  D -- yes --> F[Freeze]
  F --> P[Pundit script<br/>Modal Model APIs, DeepSeek V4.1 Flash]
  P --> V[Verifier<br/>recomputes every number in ClickHouse]
  V --> G[Gaffer voice<br/>ElevenLabs v3 + word timestamps]
  G --> I[Ink on each word<br/>rough.js on pitch or video]
  F --> W[Drag defenders]
  W --> MC[What-if<br/>10,000 Monte Carlo futures, up to 20 Modal L4 GPUs]
  F --> T[Tap a player]
  T --> PM[Player Monitor<br/>ClickHouse windows + GPU fatigue forecast]
  F --> A[Ask, as text]
  A --> SB[Agent writes SQL and Python<br/>runs in a Modal Sandbox]
  F --> CALL[Call the Gaffer]
  CALL --> EA[ElevenLabs voice agent<br/>webhook tools into our Modal API]
  I --> X[Continue]
  X --> R
```

## What each model does

| Model or service | Used for | Why |
|---|---|---|
| **Modal Model APIs**, DeepSeek V4.1 Flash | The Gaffer's script for each frozen moment: short beats and which marks to draw on which word | Fast (p50 0.7 s), served by Modal, so no extra vendor |
| **Mistral medium** | The Ask agent's tool calls, and the fallback pundit | Good at tool use. Writes the SQL and Python the Sandbox runs |
| **ElevenLabs eleven_v3** ("Nathaniel" voice) | The Gaffer's explanations at a freeze, with emotion tags | Has highs and lows, so it sounds like a pundit |
| **ElevenLabs eleven_flash_v2_5** | Continuous play-by-play commentary | Low latency and cheap for hundreds of lines |
| **ElevenLabs Agents** | "Call the Gaffer", a live voice call | Real conversation. Its tools call our API for real numbers |
| **YOLO11x** on Modal L4 | Finding players in the video (recall 0.97) | Football-specific models only reached 0.73 here |
| **Our GPU Monte Carlo** on Modal L4 | Pitch control, what-if, fatigue forecast, substitution simulation | 10,000 futures in about a second, fanned out over up to 20 containers |
| **Modal Sandboxes** | Running the code the Ask agent writes | Untrusted code never runs in our API process |

## ClickHouse: the live data layer

- **Ingest:** StatsBomb events and 360 freeze-frames, Metrica tracking, and our GPU video tracking, streamed in chunk by chunk. That's 3.96M frame rows and 3.28M raw Metrica rows.
- **Queries:** speed, distance, high-speed running and sprints use window functions (`lagInFrame`) over frames, and come back in 10-90 ms. Pass networks join each pass to the following Ball Receipt.
- **Verifier:** every number the Gaffer says is recomputed with SQL before it is spoken.
- **Observability in ClickHouse:** the ticker reads `system.query_log` live, and Langfuse traces are synced back into `lf_traces`, `lf_observations` and `lf_scores`, so we can query our own agent's latency with SQL.

## Langfuse: the traced agent

We use the Langfuse SDK directly. There's no LangChain in the stack.

- Every frozen moment is one `moment.analyze` trace:
  - a `ch.query` retriever;
  - a `model.pitch_control` tool;
  - an `llm.pundit` generation;
  - a `verifier` guardrail, with the score `verified`.
- Every question is an `ask.player` trace, with `query_clickhouse` and `run_python` (Modal Sandbox) tool spans.
- Sessions are grouped by match id, and every answer on screen links to its trace.

## The agents that built it

Freeze Frame was built in one day by an orchestrator (Claude Code) running a team of Devin coding agents, each with its own brief, inbox and progress log:

| Agent | Built |
|---|---|
| data | Loaded StatsBomb, Metrica and the moment detectors into ClickHouse |
| models | GPU pitch control, what-if, forecast and substitution simulation on Modal, and the Model APIs pundit |
| api | FastAPI backend, the pundit and verifier pipeline, TTS and Langfuse tracing |
| video | GPU player tracking on SoccerTrack video, homography, and streaming into ClickHouse |
| web | The match app: 3D pitch, freeze flow, what-if, monitor and video view |
| ink | The telestrator layer (rough.js marks synced to words) |
| ask | The Ask agent with Modal Sandbox tools |
| landing | The landing page |
| host | Hosting the API on Modal and the backup demo recording |
| qa | Testing every journey at four screen sizes and filing bugs to the owners |
| analytics | Checking the maths against open-source references (LaurieOnTracking) |
