# Progress
- 15:19 read rules, brief, contract, mocks; installed python-dotenv, sse-starlette, otel-anthropic
- 15:45 thin slice up on :8000 (ClickHouse mode, statsbomb feed, 16 moments, template pundit; Anthropic proxy returns 403 'no Anthropic key')
- 15:59 Mistral (mistral-medium-latest, tool call) pundit + verifier working; Langfuse trace tree verified via v2 observations API (agent > retriever/generation/guardrail/tool); what-if + pitch control wired to moment-models; TTS cached
- 16:13 added GET /api/player/{id}?t= (live/series/fatigue/load_risk in ClickHouse SQL, local numpy forecast until Modal /forecast exists), GET /api/report (SQL over lf_* + draw_log, sync every 60 s), prewarm all 16 moments, /warm on startup; fixed events.id + load_5min.t in ClickHouse
- 16:23 QA fixes: /api/ch_stats (system.query_log rows/s), CORS header on 500s, stream clock follows wall clock (16x real), stream never blocks on analysis, load card from the current match only (full windows), distance claims need 2 refs, names instead of raw ids in claims/chips (+chip_refs), draw_log gets why_id columns
- 16:27 player_names joined: pundit/claims/chips use short names (Rodri, Lamine Yamal); /api/match has roster; /api/player name=short_name + country; prompt forbids self-computed distances. Stopped a stale duplicate API process on 127.0.0.1:8000 that shadowed the live one
