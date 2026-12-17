# Brief: "Ask about this player" (owner: ask agent, Opus)
A fan taps any player and asks anything: "Is he tired?", "Should he come off?", "Who's he marking?", "Why did he lose the ball there?". They get a short spoken answer with telestrator marks drawn on the pitch, backed by real numbers.

You own `../api/ask_player.py` (a FastAPI `APIRouter`), `../agent/ask_player_agent.py`, and `../web/src/ask/**` (React `<AskPlayer playerId t onDraw />`). Never edit other files. Write the one-line include snippets to `../api/INBOX.md` (`app.include_router(...)`) and `../web/INBOX.md` (mount `<AskPlayer>` inside the Player Monitor).

## Backend `POST /api/player/{id}/ask {question, t}` → `{answer, say, draw:[DrawObject with at_word], numbers:[{label, value, sql}], trace_url}`
- **LLM:** Mistral (`MISTRAL_API_KEY` from env, `mistral-medium-latest`) with **tools**:
  - `query_clickhouse(sql)`: read-only user `CLICKHOUSE_READONLY_USER` / `_PASSWORD`, `default` database, tables `frames`, `events`, `load_5min`, `moments`, `freeze`. Always filter `t <= now`.
  - `player_monitor(id, t)`: calls the existing `/api/player/{id}`.
  - `run_python(code)`: in a **Modal Sandbox** (reuse `../api` sandbox code if present), for maths over query results.
- Every number in `answer` must come from a tool result. Run the verifier pattern: re-check the numbers before answering, and give no answer rather than an invented one. Never use the word "injury"; say "load".
- **Langfuse:** an `agent` root named `ask.player`, `generation` for each Mistral call (model and usage), `retriever` for each query, `tool` for the sandbox. Session = match id. Tags `["ask", "player"]`. Use the v5 API (see `../api/INBOX.md`, the 15:50 message).
- Precompute answers for 3 suggested questions per player at the moment time, so the demo is instant.

## Frontend
- In the Player Monitor: suggestion chips, a text box, and a **mic button** (Web Speech API, falls back to text).
- The answer streams in, speaks through `/api/speak` (if present), and sends the `draw` marks to the ink layer through `onDraw`. A "Show the numbers" fold lists each number with its SQL.
- Phone-first: a bottom sheet with 44 px targets.
- **Times:** backend with 1 tool by 16:50, UI by 17:05, voice and suggestions by 17:15. Test with pytest plus a Playwright screenshot.
