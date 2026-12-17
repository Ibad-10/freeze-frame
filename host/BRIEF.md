# Brief: host the backend on Modal plus a backup demo (owner: host agent, Opus)
The Vercel frontend (https://web-six-xi-69.vercel.app) needs a public backend. Host the FastAPI app in `../api` on Modal. That counts toward Modal's wish, because the whole product runs on Modal.

You own `../deploy/**` only. Never edit `../api` code. If it needs changes to run on Modal (paths, env), write the exact patch to `../api/INBOX.md`.

1. **By 16:55:** write `../deploy/modal_api.py`.
   - Modal app `freeze-frame-api`, `@modal.asgi_app()` serving `api.main:app`.
   - Image: debian_slim plus `../api/requirements` (or a pip list taken from the imports), with `add_local_dir` for `../api`, `../agent`, `../contracts` and `../scripts`.
   - Secrets: **`freeze-frame-api-env`** (already created: ClickHouse, Langfuse, Mistral, ElevenLabs, LLM_PROVIDER) and `moment-pundit-api`.
   - `min_containers=1` from 17:30 to 18:20 only (write the command for that; leave it at 0 until then), `@modal.concurrent(max_inputs=50)`, CORS for `*.vercel.app` and localhost.
   - Deploy with `modal deploy`, then curl `/api/match`, `/api/stream` (first 3 events), `/api/moment/{id}`, `/api/whatif` and `/api/player/{id}`. Post the URL and the results in PROGRESS.md.
2. Tell the orchestrator the URL in PROGRESS.md (line starting `API_URL=`). The orchestrator sets `VITE_API_URL` on Vercel and redeploys. You don't run vercel.
3. **By 17:20: backup demo video.** Write a Playwright script, `../deploy/record_demo.mjs`, that records the 2-minute judge journey against localhost with `recordVideo` at 1440x900: landing → enter → moment freeze with drawings → Why drawer → drag a defender → what-if → tap a player → Player Monitor and forecast → ask a question → video view. Save it to `../deploy/demo.webm`. Run one headless browser and close it.
