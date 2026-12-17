# Progress

- 15:19 London - Read the brief and contracts. The synthetic replay spans 10:00 to 10:59.9, with a freeze at 10:30.
- 15:41 London - Recorded seven references and ten UI decisions. Video now takes priority when a clip is available.
- 15:44 London - First screen ready. `npm test` passed synthetic replay, freeze, drawing, continue and jump. `npm run build` passed.
- 15:48 London - Drag any player on a freeze. The synthetic GPU fan-out, before/after map, count, reset and evidence drawer pass `npm test`; `npx tsc --noEmit` passes. REA inspected the Sky still.
- 15:55 London - Restarted Vite. Three.js field, freeze fly-in, orbit, player drag and T toggle ready. Browser checks and typecheck pass. Port 8000 was offline at last check.
- 15:59 London - Backend reachable. Added load, Ask, clip/radar, timed narration, swipe tabs and responsive glass layout. `npm test` passes all three mock journeys; production build passes.
- 16:04 London - Checked live Spain v England SSE and the separate tracking clip. Captured four sizes including touch drag, Why, Load, Ask and Video. Grouped nearby timeline stops and moved the phone comparison numbers above the fold. Starting v1.1 Player Monitor.
- 16:06 London - QA-05/06/08/09: disconnected other-match load rows from player cards, withheld the unlisted clip and mismatched credit, switched to team heat colours and readable player references. Backend metrics and Ask errors still need upstream fixes.
- 16:08 London - Player Monitor wired to v1.1. Tap a disc for live speed, totals, history, risk, forecast and evidence; pin a snapshot to compare. Mock browser test and typecheck pass. Awaiting the live player endpoint and SoccerTrack clip.
- 16:13 London - Added query drawer, live stats polling, trace links, GPU tiles and query tests. Replaced per-puck SVG blur with baked gradients; QA measured 59-60 fps during replay.
- 16:17 London - Freeze Frame title and wordmark, Watch the tracking, approved static clip and API preference ready. Hung-match test passed: 2.5-second deadline, synthetic label, automatic recovery.
- 16:22 London - Inspected all seven sizes plus 1918x1000. QA-11/12/14/15/16/17: added ring question targets, stop on missing stats route, deduplicate jumps, retain last real frame on retry, distinguish simulated fan-out and show source credits. Live player response confirmed.

## Plan

Fans need to see the play, hear or read one explanation and try a different run without losing the score. Keep the pitch in view and put secondary tools in tabs. Use one browser test seam across synthetic files and intercepted API responses.

1. Compare match centres, then test that the clock advances, a moment stops playback and its drawings land on the right players.
2. Route mock files and real SSE through one adapter. Interpolate between successive frames on the animation clock. A freeze or seek cancels the old stream and narration.
3. Drag in pitch metres, compare control and conceding chance, and inspect the evidence for a drawing. Ignore late replies after leaving a moment.
4. Check load, questions, video, ticker and timeline at all four screen sizes. Exercise slow or unavailable responses and repeat narration.
5. Review the rendered UI, run typecheck and build, then monitor integration. No backend edits or deployments.

- 16:29 London - Plan: kick-off gesture -> replay -> freeze frame -> one audio clock for words and marks. Check silent, spoken, delayed and offline paths in the existing Playwright journeys. Saved pre-theme screenshots.
- 16:46 London - New match shell, names, player photos, AskPlayer, Connections, ink, Radix settings, Motion, NumberFlow and Tailwind without preflight are in place. The sample video pauses at 9.5 s, draws measured marks, and resumes. The pitch returned HTTP 200 for narration. Video narration still needs the video moments API.

- 16:56 London - Plan and test path: selected match -> replay or clip clock -> 60 s commentary window -> shared speaker -> freeze analysis -> resume. Test missing endpoints, silent captions, one request per audio URL, and source changes. Use measured event and camera facts when the new endpoints return 404.

- 17:05 London - Added match navigation, insight strip, commentary windows, video speeds, and panel recovery. The HTTP journey checks match switching and silent commentary. Removed live-play ink per the latest request. Drawings are for stopped play.

- 17:11 London - QA fixes: drags can start on ink, missing measurements say Not checked, and trace links are visible without opening SQL. What-if uses the model headline or the integrated defensive-third control map. Added a separate SoccerTrack sample and the call deep link. QA reports the hosted link redirects to Vercel sign-in. Deployment belongs to the host owner.

- 17:19 London - Multi-player Before, After and Reset passed. The responsive sweep passed at eight sizes. QA-33 plan: test unavailable insights and commentary with no observed positions, cap profile requests, and use only match events or labelled estimates. Keep a dismissed call closed after reconnect. Check the built bundle without starting a real call.

- 17:22 London - QA-33 and reconnect checks passed. When the insights service is missing, the strip samples up to three outfield profiles and labels estimated positions. A dismissed call stays closed after reconnect.
- 17:26 London - Added the first continuous 57 seconds of Metrica Game 1 from the 10 Hz exports (570 frames, 22 players, 15 passes). The excerpt stops before the first gap in ball tracking. Failed sandbox answers no longer reach the chat or speaker. Moment times stay on one line.
- 17:28 London - The production bundle passed live.mjs, integration.mjs and check.mjs. Tested the separate build output to avoid overwriting the shared deployment build. The 1440 px video view uses the full 1053 px stage and a 340 px panel.
- 17:31 London - Checked the inbox through 17:30. All four video markers paused and resumed at 9.5, 13.7, 20 and 24.9 seconds. Each Why drawer showed clip evidence. TypeScript and the production build passed. Vite warns about chunks over 500 kB.

## Handover

`npm run dev` serves `/app` on port 5173 and tries localhost:8000 in dev. Set `VITE_API_URL` to the backend origin (no `/api`) before starting Vite or building for real data. Use `mock` or `/app?source=mock` for synthetic fixtures. Press N for a moment, T for top-down, tap a disc for Player Monitor or drag it for a simulation. Escape closes details, Space continues. Mock responses include one sample profile, one simulation and one claim. Real GPU counts come from the result. Video uses a separate clock if the main feed is StatsBomb. Unlinked tracks are not assigned to unrelated match players.

The running API did not advertise commentary, live insights, matches, video moments or live start at the last check. The browser uses event or tracking captions, available profiles and bundled clips when those services are missing. Continuous spoken commentary and the spoken handoff are not verified on the real feed. The tests used fixture audio and did not start a paid call. The Metrica excerpt has no linked player history, Ask or simulations. Rebuild from source for deployment. QA reported a hosted sign-in redirect; the deployment owner needs to verify public access.
