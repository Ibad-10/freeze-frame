# Progress
- 15:55 read rules, brief, features, contract, other agents' progress; app on :5173 (IPv6 only), API :8000 down -> app on mock fallback; setting up Playwright in qa/
- 16:05 wrote lib.mjs + journey.mjs (17-step journey, request counts, fps, layout audit); first pass at 1440x900 real API 16/17; BUGS.md QA-01..10; posted majors to api/web/landing INBOX
- 16:19 robust.mjs (API down/slow/dies, hammer, resize, reduced motion, audio count) + 3 more viewports + probe.mjs; BUGS QA-11..19; QA-07 fixed; posted to api/web INBOX
- 16:29 landing.mjs pass (3 minors), audio count OK (1 req/line), retest: QA-03 fixed, QA-05 api fixed; NEW blocker QA-23 (whatif serving mock: /forecast URL), QA-24 (ask says GK open); posted api+landing

## Handover
- Bugs: `BUGS.md` (summary at top; IDs QA-01..; status column). Screenshots: `shots/`. Raw results: `results/*.json|txt`.
- Scripts (Playwright 1.66, one headless browser, GPU args): `node journey.mjs <1440x900|1280x720|390x844|844x390> [source=mock]` full judge journey; `node robust.mjs [apiDown|apiDiesMidSession|apiSlow|hammer|resize|reducedMotion|audioCount]`; `node landing.mjs [viewport...]`; `node probe.mjs` targeted ring-click / speed / small-drag probes; `node post.mjs <INBOX> <msgfile>` posts a message at the top of an INBOX.
- Notes: the app falls back to mock data when :8000 is down (the API restarts often), so check `syntheticLabel` in the output before trusting a run as "real".
- 16:59 switched to a frozen build snapshot (serve.mjs :4317) since dev HMR reloads break runs; found+retested 2 production-build blockers (QA-25 video crash, QA-26 TDZ crash) now fixed; QA-27; journey updated for kickoff gate/settings popover
- 17:08 full 4-viewport pass on fresh build: desktop 15-16/18; retested+closed QA-23, 13, 11, 08, 12, 01 (downgraded); new majors QA-28 (verified tick w/o numbers), QA-29 (phone drag opens Why); posted web+api
- 17:10 INBOX 16:58 full sweep: hosted vercel URL is behind Vercel SSO -> blocker QA-32 posted to web/landing/api
- 17:29 Vercel now public (QA-32 fixed); hosted sweep 13/14 at 1440; local build sweeps 12/14 at 1440 and 390; phone journey 16/17 (QA-29, QA-30 fixed); new QA-33..40; posted api/web
- 17:32 hosted 390 sweep 11/14: QA-41 (stale lazy chunk after redeploy -> blank app), QA-24 root cause (visible:false filter); posted web+api
