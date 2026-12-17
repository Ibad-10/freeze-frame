# Brief: telestrator ink (owner: ink agent, Fable)
Build the Sunday Night Football telestrator as one self-contained React component that the web agent mounts. You own **only `../web/src/ink/**`** (plus `npm i roughjs @fontsource/caveat` in `../web`). Never edit other files in `../web/src`. When you're ready, write the exact mount snippet into `../web/INBOX.md`.

Read first: the 16:24 telestrator message at the top of `../web/INBOX.md` (the full spec). Then the read-only reference, Ibad's Alfrd app: `D:/Projects/alfrd/apps/mac/Sources/AlfrdOverlays/ScreenInk.swift` (Rough geometry, two seeded passes, label pills, breathing), `Eraser.swift` and `../../AlfrdSensing/NarrationPlayer.swift` (marks fire when their word is audible). Then read `../contracts/CONTRACT.md` (draw objects, ids `#P<n>`, metres 0-105 x 0-68).

## API
```tsx
<InkLayer
  marks={DrawObject[]}               // kinds: ring arrow line gap zone spotlight badge check cross; tone neutral|good|bad|key; at_word
  toScreen={(x_m, y_m) => [px, py]}   // the parent supplies projection (works for 3D pitch, 2D pitch and video px)
  playerPos={(id) => [x_m, y_m] | null}
  words={[{w, start}] | null} audio={HTMLAudioElement | null} playing={bool}
  onMarkClick={(mark) => void}        // opens the Why drawer
  penEnabled={bool}                   // fan freehand pen, eraser and clear, touch included
/>
```
- Marks fire on their `at_word` (from the audio's currentTime vs the word start times; with no audio, about 0.28 s per word). Strokes draw in about 350 ms, key marks breathe, and an animated zig-zag eraser wipes at the end of the beat. Follow moving players (re-project each frame).
- Make a demo page at `?ink=demo` with mock marks over a static pitch, so you can screenshot it. Test 1440x900 and 390x844. Run `npx tsc --noEmit` and keep it at 60 fps.
- Times: first marks by 16:50, sync and eraser by 17:05, pen by 17:15.
