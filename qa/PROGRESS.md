# Progress
- 15:55 read rules, brief, features, contract, other agents' progress; app on :5173 (IPv6 only), API :8000 down -> app on mock fallback; setting up Playwright in qa/
- 16:05 wrote lib.mjs + journey.mjs (17-step journey, request counts, fps, layout audit); first pass at 1440x900 real API 16/17; BUGS.md QA-01..10; posted majors to api/web/landing INBOX
- 16:19 robust.mjs (API down/slow/dies, hammer, resize, reduced motion, audio count) + 3 more viewports + probe.mjs; BUGS QA-11..19; QA-07 fixed; posted to api/web INBOX
- 16:29 landing.mjs pass (3 minors), audio count OK (1 req/line), retest: QA-03 fixed, QA-05 api fixed; NEW blocker QA-23 (whatif serving mock: /forecast URL), QA-24 (ask says GK open); posted api+landing

- 17:37 final hosted sweep 1440 12/14, no page errors; stopped the qa snapshot server; BUGS.md summary final

## Handover
- **State at 17:37:** the 2-minute demo works on desktop, both locally and at https://freezeframe-live.vercel.app (public since 17:26). Open majors: QA-24/36 (Ask is wrong or shows raw errors; root cause is the `visible:false` filter on StatsBomb 360), QA-33 (`/api/live_insights` and `/api/commentary` 404 locally), QA-28 (Verified tick with nothing measured), QA-41 (stale lazy chunk after a redeploy blanks the app), QA-04 (16× plays at about 4–5×). Full list with status: `BUGS.md`.
- Scripts (Playwright 1.66, one headless browser, GPU args from the rules): `node journey.mjs <1440x900|1280x720|390x844|844x390> [source=mock]` runs the 18-step judge journey; `node sweep.mjs <viewport>` runs the 14-feature checklist from the 16:58 orchestrator message; `node robust.mjs [apiDown|apiDiesMidSession|apiSlow|hammer|resize|reducedMotion|audioCount]`; `node landing.mjs [viewport...]`; `node probe*.mjs` are targeted repros; `node post.mjs <INBOX> <msgfile>` prepends to an INBOX. Set `APP_URL` to test another origin (default http://localhost:5173).
- Stable testing: the dev server hot-reloads mid-run. Build a snapshot into `qa/build` with `(cd ../web && VITE_API_URL=http://localhost:8000 npx vite build --outDir ../qa/build --emptyOutDir)`, run `node serve.mjs` (:4317), then `APP_URL=http://localhost:4317 node journey.mjs ...`. This also catches production-only crashes (QA-26).
- Results go to `results/*.json|txt`, screenshots to `shots/`. When :8000 is down the app falls back to mocks, so check `syntheticLabel` before trusting a run as real.
