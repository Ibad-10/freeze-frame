# Progress
- 16:03 London - Read rules, brief, contract and mocks. Research pass done: 8 launch pages loaded headless, h1 styles measured, 10 moves written to RESEARCH.md. Reference shots in shots/ref/.
- 16:14 London - Thin slice delivered: router at / and /app (one-line change in web/src/main.tsx, app agent told in web/INBOX.md), 3D hero from /mock/frames.json with depth of field, four pinned scroll chapters, stack strip, finale, footer. tsc clean, no console errors, 61 fps at 1440x900 headless.
- 16:23 London - Renamed to Freeze Frame (INBOX 16:20). Added hero still image (captured from the 3D scene) for weak GPUs and reduced motion, adaptive resolution, fit-to-height chapters. landing/check.mjs passes 7 checks: live hero, CTA to /app, Watch a moment autoplay, drag changes the chance, verifier tick and credits, reduced motion, phone layout.
- 16:57 London - Fulham theme applied (INBOX 16:43): near-black #0B0B0C, white text, red #CC0000 on the primary button, live dot, wordmark and one word per headline; amber for danger, green for safe; away discs crimson #B3122E. Body font switched to Geist to match the app. Before shots: shots/sheet0-4.jpg, after: shots/tsheet0-2.jpg and shots/tmsheet.jpg.
- 16:57 London - Added the manifesto block with scroll-lit words, in-page navigation to /app (no reload, back button returns), per-chapter state so only the visible chapter re-renders, heat map on a canvas. Production build of the landing compiles (vite build into landing/.build-check).
- 17:08 London - Nav rebuilt to match the app (INBOX 16:58): fixed glass bar, wordmark, Live match (/app?view=live), Video (/app?view=video), How it works (red underline), Call the Gaffer. CTAs go to /app?view=live. Web agent told in web/INBOX.md, with an ask to honour ?call=1. check.mjs passes all 8 checks; final shots in shots/final-*.jpg.
- 17:08 London - Hero scroll in headless Chromium measures 21-30 fps at 1440x900 with the WebGL canvas visible and 50-60 with it hidden; chapters measure 56-60. Shader cost was ruled out (flat render is as slow), so this looks like headless compositing of a large canvas. Mitigations kept: quality ladder (full, light, flat, still image) and frame skipping while the hero scrolls. Not verified in a headed browser.
- 17:08 London - Sign-in (optional) not built: there is no VITE_CLERK_PUBLISHABLE_KEY in the web env, so the button would be hidden, and adding a dependency to the shared package.json this close to the freeze was not worth the risk.
- 17:13 London - Feature freeze. Built bundle smoke-tested (vite build + preview on a spare port): all checks pass there too. Added: `/#story` deep link now lands on the first chapter (the app's "How it works" link), drag handler no longer depends on render timing. check.mjs now has 9 checks. Of the last four runs on the dev server, three passed and one failed at the drag step; the cause was not confirmed (the dev server reloads whenever another agent saves a file), and the next two runs passed.
- 17:16 London - Final screenshots at 1440x900 and 390x844 for every section: shots/final-*.jpg, contact sheets shots/final-sheet-1440.jpg and shots/final-sheet-390.jpg. Idle frame rate headless at 1440x900: 61 fps on every chapter, the stack strip, finale and footer; 32 fps on the hero while the WebGL scene is on screen. One screenshot run caught a blank page at the bottom of the page during a dev-server reload; the re-shoot was fine.
- 17:19 London - QA fixes (from ../qa/BUGS.md): QA-21 the trace strip now says "LLM pundit" instead of naming a model; QA-22 dim meta text raised from #6f7174 to #87898d on #0B0B0C (about 5.5:1 by my calculation, not re-measured by a tool). QA-20 (hero frame rate headless) stays open, see the 17:0x line. check.mjs: 9 of 9 pass after the change.
- 17:24 London - Checked the nav routes end to end (call.mjs): "Call the Gaffer" on the landing opens the app with the call dialog showing (the web agent added `call=1`), and "Video" opens the app on the video tab; no page errors. Shots: shots/call-from-landing.jpg, shots/video-from-landing.jpg.
- 17:29 London - Last pass before 17:30: no new INBOX messages since 17:10 (QA-32, the Vercel login wall, is a deploy setting and not something this lane can change). check.mjs 9 of 9 at 17:27. The router line in web/src/main.tsx is still in place. No headless browser or preview server left running from this lane.

## Handover

**What exists**
- `/` is the landing page, `/app` is the app. `web/src/router.tsx` switches between them (also `/app/...` and `#/app`) and exports `go(path)` for no-reload navigation. `web/src/main.tsx` has one changed line (the last one): `import('./router').then(({Router})=>createRoot(document.getElementById('root')!).render(<Router app={<App/>}/>))`.
- `web/src/landing/`: `Landing.tsx` (nav, hero, manifesto, stack strip, finale, footer), `HeroScene.ts` (three.js pitch from `/mock/frames.json`, depth of field, camera drift, live gap label), `Story.tsx` (four pinned chapters), `scroll.ts` (scroll progress engine, autoplay for "Watch a moment"), `data.ts` (mock loaders, team colours), `landing.css` (everything scoped under `.lp` / `html.lp-page`), `hero-still.jpg` (captured from the 3D scene; used as the poster, for reduced motion and for weak GPUs).
- No new dependencies. Uses `three`, `@fontsource/barlow-condensed` and `@fontsource-variable/geist`, which the app already has.

**How to check it** (dev server on 5173 must be running)
- `cd web && npx tsc --noEmit`
- `cd landing && node check.mjs` runs 9 browser checks (set `BASE=http://host:port` to test a built bundle).
- `node shoot.mjs <name> "<scrolls>" "1440x900,390x844"` takes screenshots into `shots/`; a scroll can be pixels or `#chapter@0.5`.
- `node capture.mjs` re-captures `hero-still.jpg` after any change to the 3D scene or colours.
- `node perf.mjs 1440x900` reports fps per section while scrolling.

**Honesty labels**
- Everything drawn on the page comes from `/mock/*.json`, which is synthetic. The hero says "synthetic tracking data"; the chapters tag their figures "example" or "example · synthetic match". The 31% → 12% and the in-between values while dragging are an interpolation of the two mock numbers, tagged "example". The Langfuse trace bars carry "timings not to scale". The mock's `containers: 40` is not shown.
- Footer credits: SoccerTrack v2 (CC BY 4.0), StatsBomb open data, Metrica sample data; "Built at Craven Cottage · Cottage Clásico ’26 · Built for The Moment Machine challenge (Modal)".

**Open items**
- Deploy: a static host needs an SPA rewrite so `/app` serves `index.html`. `#/app` works without one.
- A shared `web/src/Nav.tsx` did not exist at 17:05, so the landing has its own nav with the same items. Swap it in if the web agent extracts one.
- Sign-in is not built (see above). To add it: `npm i @clerk/clerk-react` in `web`, one lazy component in `src/landing/`, shown only when `VITE_CLERK_PUBLISHABLE_KEY` is set.
- Hero frame rate while scrolling has only been measured headless (see the 17:0x line above). Worth one look in a real browser on the demo laptop; `window.__lpTier()` in the console returns the quality tier in use (0 full, 1 light, 2 flat, 3 still).
- The app's global `style.css` still loads on `/`. The landing overrides what it needs, but a new global rule on `body`, `a`, `button`, `h1`, `h2`, `header` or `footer` could leak in.
