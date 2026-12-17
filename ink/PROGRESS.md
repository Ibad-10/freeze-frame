# Progress
- 16:25 Read rules, brief, the 16:24 spec, the contract and the Alfrd reference (ScreenInk, Eraser, NarrationPlayer, Rough). Installed @fontsource/caveat (roughjs was already there). Building in web/src/ink/.
- 16:32 First version written: rough.ts, geometry.ts, InkLayer.tsx (all nine kinds, word clock, eraser, pen), demo page. tsc clean for src/ink.
- 16:40 Screenshots at 1440x900 look right (all kinds, eraser, tilt, pen; 60 fps, no console errors). Added Fulham tones, videoInk() projection for the video (homography fit: mean 1 px error on the sample clip). Mount snippet posted to web/INBOX.md.
- 16:56 Added ringMetres (1.2 m rings for footage), a video demo mode (marks computed from frame 238 of the sample clip), phone-sized labels, brackets and line labels that open away from the other marks, spotlight dim moved to its own HTML layer. Told web about ringMetres.
- 17:02 Real touch input checked at 390x844 (two finger strokes, rub one out, clear the rest; page does not scroll). Eraser masks now cover only each mark's box and start one by one.
- 17:17 17:00 INBOX rule done: `frozen` prop (nothing drawn during live play, one fade on Continue), `beatKey`, no replay on a remount, mark identity no longer includes label or points (the cause of the erase and redraw loop). guard.mjs passes. Web told in its INBOX. Final regression run: shot.mjs, touch.mjs, shot-video.mjs all pass with no console errors; `npx tsc --noEmit` reports nothing under src/ink.
- 17:18 Looked at the layer inside the real app (`/app?source=mock`, 3D pitch, 1440x900, app-check.mjs): marks draw on the tilted pitch and change between beats (gap, then arrow and line, then badge and ring), no page errors. Screenshot: shots/app-1440x900-moment.png.
- 17:30 No new INBOX messages since the 17:00 one. Last typecheck: 0 errors under src/ink. Stopping at 17:30 as briefed; nothing is half-edited.

## Handover

**What exists** (all in `web/src/ink/`):
- `InkLayer.tsx`: the component. `types.ts`: props and the draw object type. `geometry.ts` and `rough.ts`: the hand-drawn shapes (port of the Alfrd Rough geometry, two seeded passes per mark). `homography.ts` and `video.ts`: `videoInk()` builds `toScreen` and `playerPos` for the video from one tracked frame. `ink.css`: all styles, scoped under `.ink-root`. `index.ts`: exports.
- `demo.tsx`, `demo.html`, `demo-main.tsx`, `demo.css`: the demo. In dev: `/src/ink/demo.html?ink=demo` (pitch, synthetic players) and `&video=1` (marks computed from frame 238 of the sample clip). Keys: N next beat, T tilt, P pen, M remount.

**Props beyond the brief:** `onWord` (word index on the ink's clock, for captions), `frozen`, `beatKey`, `ringMetres`, `className`. CSS variables: `--ink-key`, `--ink-bad`, `--ink-good`, `--ink-neutral`, `--ink-z`, `--ink-tools-top|bottom|left`.

**State in the app:** web mounts the layer in `Pitch.tsx` and `Panels.tsx` (video). Open requests to web, all in `web/INBOX.md`: pass `frozen` and `beatKey` on both mounts; pass the whole `beat.draw` with `words`/`audio` so marks fire on their word (main.tsx still strips `at_word`); the optional `?ink=demo` route line. Until web passes `frozen`, the layer behaves as always-on and relies on web's own conditional mount.

**Checks** (scripts in this folder, they use the shared dev server on 5173 and one headless browser each):
- `node shot.mjs`: screenshots at 1440x900 and 390x844, tap a ring, draw and clear with the pen.
- `node shot-video.mjs`: ink over the clip at both sizes. `node touch.mjs`: real touch on the pen. `node guard.mjs`: frozen, fade on Continue, no replay on remount.
- `node perf.mjs`, `node erase-perf.mjs`: frame rate. `node --experimental-strip-types fit-check.mjs`: projection error on the clip.
- Screenshots are in `shots/`.

**Measured:** the layer's own work is under 0.5 ms a frame with every player moving. Frame rate in the demo was 60 fps in most runs at both sizes; some runs on the shared laptop read lower (39 to 58) with other agents' browsers and reloads running, so 60 fps is not proven under load. The projection fitted 749 of 750 frames of the sample clip, mean error 1 px, worst 13 px at 1920x1080.

**Known limits:**
- `frozen` defaults to on when the prop is left out (so Ask answers and the current mounts keep working). The 17:00 note asked for "nothing unless frozen === true"; that needs web to pass the prop.
- With no audio the clock is 0.28 s per word and ignores `word_times`; with audio it follows `audio.currentTime`. If an audio element is passed but never starts, the silent clock takes over after 1.5 s.
- Fan strokes stick to the grass only when `toScreen` is a plane projection (checked each frame); otherwise they stay fixed on screen.
- Not tested: Safari and Firefox, reduced motion (CSS only), the real app on a phone, and the real app's video view with a paused moment (seen only in my video demo). The real app's 3D pitch was checked once in mock mode.
- A dev-server reload caused by another agent's edit can interrupt a test run; rerun it.
