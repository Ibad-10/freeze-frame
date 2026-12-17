# Brief: the fan-facing UI (owner: Astra)

You own `web/`. Build the frontend of the Moment Machine: a live second screen for fans that looks like top-tier broadcast graphics. This is what the judges see for 2 minutes, so it decides the result.

## Step 0: research (15 minutes maximum, then build)
Write `UI_RESEARCH.md` in this folder:
- Use the `mcp__rea__*` tools (`capture_web_screenshot`, `inspect_web_page`) and web fetch to study fan and broadcast match centres:
  - premierleague.com match centre
  - theanalyst.com (Opta) live match pages
  - fotmob.com match pages
  - bbc.co.uk/sport live text
  - sofascore.com
  - mygameplan.ai/blog/mgpt-telestration (the closest competitor)
  - Sky Sports Monday Night Football analysis graphics (images in articles)
- For each, note what is good about its layout, type, colour, motion and density, and what we do better.
- End with 10 concrete design decisions for our UI.
- Take inspiration only: copy no assets or code, and use no logos.

## Then build (Vite + React + TypeScript)
- **Stack:** you choose the libraries, but keep them few. Canvas or SVG for the pitch; Konva is fine.
- **Data:** everything comes through one `api.ts` that reads `VITE_API_URL`. If that is `mock`, it reads the files in `../contracts/mock/` (copy them to `public/mock/`). The contract is in `../contracts/CONTRACT.md`.

Screens and parts, in order:
1. **Live pitch.** A top-down pitch drawn true to scale (105 × 68 m).
   - Players are team-coloured discs with their numbers, and they move smoothly (interpolate the 10 Hz frames to 60 fps). The ball has a short trail. Players with `visible:false` are drawn faded.
   - Top bar: the two teams, the score, a match clock, a "REPLAY · LIVE PIPELINE" pill, and speed buttons 1×/4×/16×.
2. **Moment freeze.** When a `moment` event arrives, the play freezes: a quick flash, the rest of the pitch dims, and the title card slides in.
   - Beats play one at a time. Each beat's caption appears (always on screen), and its drawings grow on as the line is spoken. If a beat has `audio_url`, play the audio and fire each drawing on its `word_times`.
   - Draw types: `ring`, `spotlight`, `link` (with a metres label), `run_arrow`/`pass_arrow` (curved, with an arrowhead), `ghost_run` (dashed), `zone`, `line`, `countdown` (a 5-second ring), `badge`, `what_if`. Show at most 2 new drawings per beat; older ones fade.
   - Below: chips with follow-up questions, plus Continue and Next moment buttons.
3. **What-if (the hero moment).** On a frozen moment, the user drags any player.
   - On release, POST `/api/whatif`. While waiting, show the GPU fan-out: "10,000 futures on 40 Modal GPUs" with a counter or progress.
   - Then cross-fade the pitch-control heat map (cells w×h, home team's control from 0 to 1) from before to after, and count the "chance of conceding" up or down from the before value to the after value. Show the `say` text as a caption.
4. **Why drawer.** Tapping any drawing opens a drawer: the claim, the refs, the SQL (monospace), computed vs claimed, the tolerance, the verifier's tick, and a link to the Langfuse trace.
5. **Load card.** A side panel with one row per player: name, a sparkline of the series, change vs baseline, and a red-zone flag.
   - Wording is "load" only, never "injury".
   - Tapping a player highlights them on the pitch.
6. **Ask the gaffer.** An input box. The answer comes back with a "ran in a Modal Sandbox, N ms" badge, a collapsible view of the code, and its drawings on the pitch.
7. **Video panel.** A tab or split view that plays the clip with a ring under each player (from `px`/`py`) beside a small radar (from `x`/`y`).
   - Show the badge "N frames on M Modal GPUs in S s".
   - If `clip_url` is empty, show a tidy "processing" state.
8. **Live insight ticker.** `insight` events show as one-line pundit notes along the bottom.
9. **Moments timeline.** A strip along the bottom with markers from `moments_index`. Click a marker to jump to it.

## Design bar
- **Look:** Sky Monday Night Football meets a matchday programme.
  - Dark navy pitch, chalk-white lines, bold condensed display type (for example Barlow Condensed or Oswald), and an easy-to-read body font.
  - One hot accent colour, plus red for danger and green for safe.
  - Confident, fast motion: entrances around 200–300 ms, nothing slow or floaty.
- **Never** a generic dashboard look: no grey cards, no default chart styles.

**Lessons from yesterday's build (do not repeat):**
- Controls overlapped each other on phones.
- Touch screens showed keyboard hints.
- Important things were hidden behind decoration.
- Audio was requested 40 times per session. Request each audio file once and cache it.

**Responsive:** check 1440×900, 1280×720, 390×844 (phone portrait) and 844×390 (phone landscape).
- On a phone the pitch fills the width, and the panels become bottom sheets or tabs.
- No overlaps, and every tap target is at least 44 px.

**Other requirements:**
- Keyboard: Space plays/pauses, N jumps to the next moment, Escape closes drawers.
- Respect `prefers-reduced-motion`.
- 60 fps on a laptop.
- Show a clear loading state and an error state for every call.

**Check your work:** take screenshots at all 4 sizes into `shots/`, look at each one critically, and fix whatever looks weak. `npx tsc --noEmit` must pass.

**Deliverable:** `npm run dev` serves the app on port 5173, and `npm run build` succeeds. Note in PROGRESS.md how to point it at the real API.

**Times:** a first full screen (pitch, freeze, drawings, using mocks) by 15:55. What-if and the drawer by 16:30. Polish until 17:15.
