# Brief: the backend API, with ClickHouse and Langfuse (owner: backend agent)

You own `api/` and `agent/`. You build the FastAPI backend that serves `../contracts/CONTRACT.md`, plus the ClickHouse layer, the Claude analyst with its verifier, the Modal Sandbox runner and Langfuse tracing. This is where both bonus prizes are won: "best use of ClickHouse" and "best traced agent" (Langfuse).

## Keys
- They are in `../.env`. **Never read, print or copy that file.** Load it in code with `python-dotenv` (`load_dotenv("../.env")`).
- Variables:
  - Anthropic: `ANTHROPIC_API_KEY` and `ANTHROPIC_BASE_URL` (a proxy; pass both to the client).
  - ElevenLabs: `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`.
  - ClickHouse: `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_DATABASE`, and `CLICKHOUSE_READONLY_USER` / `CLICKHOUSE_READONLY_PASSWORD`.
  - Langfuse: `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`.
- ClickHouse and Langfuse values may still be blank when you start. Code must run in **degraded mode**: serve from local Parquet with pandas, and make tracing a no-op. It switches on automatically as soon as the values exist. Log one line saying which mode it is in.

## Build (Python, FastAPI, in `api/`)
1. **`ch.py`: ClickHouse.** `clickhouse-connect`, port 8443, `secure=True`.
   - `init()` runs `../data/ddl.sql` and loads `../data/out/*.parquet`. Also show off a load straight from the web with `url()`.
   - `q(sql, params)` returns a DataFrame. **Every query is logged** with its SQL text, row count and time taken, so the "Why?" drawer and Langfuse can show it.
2. **`replay.py`: the live feed.** A match clock that steps through the frames at 1×, 4× or 16×.
   - Primary source: the video rows from `../video/out/*_rows.parquet`.
   - Backup: `sb_frames`, then `metrica_frames`. Pick the source with `SOURCE=video|statsbomb|metrica`.
   - `GET /api/stream` is SSE, sending `frame` events at 10 Hz plus `moment` and `insight` events.
3. **`moments.py`: the detector.** At least 3 detectors:
   - rest defence when possession is lost (count our players behind the ball against their attackers ahead of it);
   - back-line gap (largest gap between adjacent defenders over 10 m) with a runner level with or beyond the line;
   - counter-press (number of players within 5 m of the new ball carrier within 5 s).
   - Rank moments by score and pre-compute them into a `moments` table. `GET /api/match` returns `moments_index`.
4. **`agent/analyst.py`: the Claude pundit.**
   - Build a numbered scene list (`#P4 home CB x= y= speed=`, `#G1 gap ...`) from ClickHouse rows.
   - Call Claude (`claude-sonnet-5-5`) with a strict tool `draw_script` (`tool_choice` auto, `strict: true`) to get beats with `say` and `draw` in the contract shape.
   - Notes: on 5.5 models, temperature and `budget_tokens` return 400; forced tool choice returns 400; check `stop_reason == "refusal"`. See `../research/API_SNIPPETS.md`.
5. **`agent/verifier.py`.**
   - Every id in `refs` must exist in the scene.
   - Every `claim.value` is recomputed from ClickHouse, to within 0.3 m or 0.2 s.
   - If it fails, re-prompt once, then fall back to a template line built from the computed numbers.
   - Rewrite "injury" to "load".
   - Write each drawing to the `draw_log` table, with claimed, computed, verified, SQL and trace_id. `GET /api/why/{id}` reads it from there, so there is no Langfuse lag.
6. **`agent/sandbox.py`: "Ask the gaffer".**
   - Claude writes pandas or SQL code for the question.
   - It runs in a **Modal Sandbox** (`modal.Sandbox.create(app=modal.App.lookup("moment-sandbox", create_if_missing=True), image=debian_slim + pandas, clickhouse-connect, timeout=60)`), using the **read-only** ClickHouse user passed in as Sandbox env or secrets, with the network limited to the ClickHouse host via `outbound_policy` (or `block_network` plus data passed in as Parquet if that is simpler).
   - Return the answer, code, ms, rows and drawings (`POST /api/ask`).
7. **What-if and pitch control:** call the `moment-models` Modal app (see `../models/PROGRESS.md` for its URLs as they appear). Until it exists, return the mock from `../contracts/mock/whatif.json` with `_synthetic: true`.
8. **Voice (`tts.py`):** ElevenLabs Flash with timestamps. Return `audio_url` and `word_times` per beat. **Cache by text hash on disk and never request the same line twice**: yesterday's build called TTS 40 times per session. Rate-limit to 1 request every 3 s.
9. **Langfuse v3 (`agent/tracing.py`):** one trace per moment, `moment.analyze`, with spans `feed.replay`, `ch.query` (SQL as input, rows as output), `model.detect`, `model.pitch_control`, `model.whatif`, `llm.pundit`, `claude.plan`, `sandbox.run`, `verifier` and `tts`.
   - Tags: match_id, kind. Return the `trace_url`.
   - Add a Langfuse score `verified` (0/1) per beat.
   - Instrument Anthropic with `opentelemetry-instrumentation-anthropic`.
10. **Agent report card (bonus prize combo):** `scripts/langfuse_to_clickhouse.py` exports our Langfuse traces and observations via the public API into ClickHouse tables `lf_traces` and `lf_observations`. `GET /api/report` runs SQL over them: verifier pass rate, p50 and p95 latency per span, Sandbox runs, tokens.

## Rules
- Use `../.venv/Scripts/python` (fastapi, uvicorn, clickhouse-connect, langfuse, anthropic, modal and pandas are installed; `pip install python-dotenv sse-starlette opentelemetry-instrumentation-anthropic` if missing). Run on port 8000 with CORS open for 5173.
- **You may** run `modal` only for the Sandbox app and to look up `moment-models`. Do not deploy GPU functions; another agent owns them.
- Tests (`api/tests/`, pytest):
  - the verifier rejects an unknown id;
  - the verifier corrects a number that is off by 2 m;
  - injury wording gets rewritten;
  - `/api/match` and `/api/moment/{id}` match the contract keys;
  - degraded mode works with no ClickHouse.
- **Times:**
  - `/api/match`, `/api/stream` and `/api/moment` serving real data (degraded is fine) by 16:00;
  - verifier plus Claude by 16:20;
  - Langfuse and `/api/why` by 16:40;
  - Sandbox and TTS by 17:00.
