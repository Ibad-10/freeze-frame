# Freeze Frame

Live pundit desk for fans. Built for Cottage Clásico '26, Track 2 (Modal: "The Moment Machine").

Match insight usually arrives after the moment has passed. Freeze Frame watches a match as it plays, freezes the moments that matter (a gap opening between the centre-backs, a counter-press, a line break), draws the explanation on the pitch, and lets you drag a defender to see what would have happened. Every number on screen comes from a query you can open, and every line the pundit says is checked against the data before it is shown.

## How it works

| Layer | What it does |
|---|---|
| **Modal GPUs** | Video tracking fans the clip out across L4 containers with `.map()` (YOLO players and ball, team colours from SigLIP embeddings, pitch homography to metres). Pitch control for 600 frames runs in about 200 ms. The what-if runs 10,000 rollouts across about 7 L4 containers in about 2 s warm. |
| **Modal Sandboxes** | "Ask the gaffer": a question becomes code that runs in a locked-down Sandbox against a read-only ClickHouse user. |
| **ClickHouse Cloud** | Holds tracking frames (about 4M rows), events, 360 freeze frames, 5-minute load and detected moments. Metrics such as line gaps, counter-press counts and load are SQL. The verifier re-runs each claim's query before a line is shown. |
| **Langfuse** | One trace per moment: `agent` root, `retriever` ClickHouse queries, `generation` pundit calls, `tool` Modal GPU calls and a `guardrail` verifier, with a `verified` score per beat. `scripts/langfuse_to_clickhouse.py` copies the traces into ClickHouse (`lf_traces`, `lf_observations`, `lf_scores`) for the agent report card. |
| **ElevenLabs** | Pundit voice, cached per line. |

## Run it

```bash
uv venv && uv pip install -r requirements.txt   # or use the existing .venv
cp .env.example .env                            # fill in the keys
uvicorn api.main:app --port 8000                # backend
cd web && npm install && VITE_API_URL=http://localhost:8000 npm run dev
.venv/Scripts/python scripts/langfuse_to_clickhouse.py   # agent report card
```

Modal apps: `moment-models` (pitch control, what-if, pundit) and `moment-video` (tracking). Deploy with `modal deploy models/modal_models.py` and `modal deploy video/modal_video.py`.

## Honesty rules

- "Load" means physical load from tracking (distance, high-speed running). It is never a medical injury prediction.
- Mock data is always labelled "synthetic".
- No club logos or broadcast footage.

## Data credits

- Video and tracking: SoccerTrack v2 (Scott et al.), CC BY 4.0.
- Events and 360 freeze frames: StatsBomb open data (Euro 2024 final, Spain 2–1 England).
- Tracking: Metrica Sports sample data.
