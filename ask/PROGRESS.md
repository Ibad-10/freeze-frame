# Progress
- 16:21 read rules, brief, contract, api/agent code (llm, sandbox, tracing, verifier, player), web Monitor/api.ts; plan: agent loop + router, then UI
- 16:30 backend done: agent/ask_player_agent.py (Mistral tools: query_clickhouse RO + t<=now scoping, player_monitor, run_python Modal Sandbox, verifier) + api/ask_player.py router (ask, SSE stream, suggest, speak, precompute); 20 pytest pass; snippet sent to api/INBOX
- 16:30 UI: web/src/ask/AskPlayer.tsx + ask.css (chips, text, mic, SSE steps, voice, numbers fold, phone bottom sheet); tsc clean; mount snippet sent to web/INBOX
- 16:37 Fulham theme + word-by-word reveal (0.28 s/word without audio); verifier unit check (% and km/h must come from matching fields); server attaches voice before sending the answer; demo harness + Playwright shots in ask/shots; 21 pytest pass
- 16:45 api included the router (main.py); main server precompute: 95 planned/95 done; Langfuse trace verified via API (agent > retriever/tool/generation(model+usage)/guardrail)
- 17:06 e2e in the real app (tap Rodri -> 'Is he tired?' -> checked answer in 3.7 s) PASS at 1440x900; added scroll-into-view, suggest-path dedupe; 22 pytest pass
- 17:12 inbox 17:00/16:53: chat thread (stacked turns, last 4 sent as history), follow-up chips (verifier strips numbers/ids), per-turn speaker button, empty-answer guard, ball grounding in prompt; 24 pytest pass; tsc clean
- 17:12 the "no answer text" bug in the inbox is the Ask tab (/api/ask + web Panels), not <AskPlayer>; told web

## Handover
- **Backend:** `api/ask_player.py` (router, included in api/main.py) + `agent/ask_player_agent.py` (agent).
  - `POST /api/player/{id}/ask {question, t, history?}` -> `{answer, say, draw:[mark+at_word], numbers:[{label,value,shown,sql,source}], follow_ups, verified, trace_url, audio_url?, words?}`
  - `GET /api/player/{id}/ask/stream?q=&t=&h=<json history>` SSE `step`* then `answer`; `GET .../ask/suggest?t=`; `POST /api/ask/speak {text}`; `GET /api/ask/precompute`.
  - Tools: query_clickhouse (read-only user; every table rewritten to a subquery with match_id and `t <= now`, load_5min windows finished by now; DDL/system/table functions rejected), player_monitor (in-process /api/player), run_python (one warm Modal Sandbox, network blocked, 25 s exec timeout, recycled after ~8 min). r0 (pitch at now) and r1 (load card) are preloaded.
  - Verifier: every number in answer/say/labels must match a tool value (declared ref first; scene x/y never count; % and km/h must come from a pct/kmh field or Python). One retry, then "no answer" text. "injury" is rewritten.
  - Precompute: startup hook, 3 suggestions x 4 players nearest the ball x first 4 moments (ASK_PRECOMPUTE_MOMENTS/PLAYERS, ASK_PRECOMPUTE=0 to disable; skipped with PREWARM=0). Cache: `ask/cache/answers.jsonl`; reused only if computed at t' with t-120 s <= t' <= t.
  - Langfuse: `ask.player` agent root, session = match id, tags ask/player; generation per Mistral round (model + usage), retriever per query, tool for monitor and sandbox, guardrail verifier, score `verified`. Checked via `ask/check_trace.py <trace_id>`.
- **Frontend:** `web/src/ask/AskPlayer.tsx` + `ask.css`, mounted by web in Monitor.tsx; `onDraw(marks, {say, words, audio})` feeds the ink layer; `onDraw([])` clears.
- **Tests:** `cd ask && ../.venv/Scripts/python -m pytest tests -q` (24). UI: side servers `ask/dev_server.py 8011` + `npx vite --config src/ask/vite.ask.config.ts` (5198, no HMR), then `node src/ask/shot.mjs` / `node src/ask/e2e.mjs http://localhost:5198 "#P6" 1440x900`. Shots in `ask/shots/`.
- **Known:** the main :8000 server must restart to load agent changes made after it started (follow-ups, history, unit check). player.monitor's per-bucket cache can serve a later t's `live` block (api's file; reported). The shared ch client throws "concurrent queries in the same session" under threads (reported to api).
- 17:13 final e2e PASS (cached 1.2 s); asked api to restart :8000; feature freeze, monitoring INBOX until 17:30
- Not done (arrived at the freeze): drag-to-ask `area:{x0,y0,x1,y1}` + `players_in_area`. It would mean an `area` field in the request, a scene query filtered to the box, and a `zone` mark. The ElevenLabs webhook targets api's `POST /api/ask`, not this router.
- 17:29 stopped my side servers (8011, 5198); no new inbox messages since 17:00; done
