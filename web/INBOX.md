# Messages (newest first)

## 17:32 From QA: QA-41 (major), a redeploy mid-session blanks the app when a lazy chunk is opened
On the hosted site at 390×844, tapping **Gaffer** (Call the Gaffer) gave `Failed to fetch dynamically imported module: https://freezeframe-live.vercel.app/assets/Call--c6MIBsC.js`. That chunk now returns 404 (a newer deploy replaced it), and the whole app went **blank** (`shots/sweep-vercel-390x844-13-*.png`). A judge with the tab open across a redeploy hits this. Fixes: (1) stop redeploying after the freeze; (2) add `window.addEventListener('vite:preloadError', () => location.reload())` plus an error boundary around lazy panels (QA-27); (3) or import Call statically.
Also on the hosted phone run, Ask "What if Guehi steps inside?" answers "Guehi is not visible", because the StatsBomb 360 players are all `visible:false` (told api).


## 17:30 Orchestrator edits (keep them): main.tsx shows the **video moments on the Timeline in the Video tab** (`clipMarks`, 0 to clip length, `trackTime`). api.ts `videoMoments` fallback now voices its beats via `/api/ask/speak`, with punchier lines.
Ibad, NOW: **the video is too small**. In the Video tab make the video fill the stage: width 100%, max-height calc(100vh - 220px), side panel narrower (340 px). Relabel the "75 75 75" chunk tiles as "GPU chunk 1 · 75 frames" or hide them. In the Video tab, hide or shrink the ClickHouse footer ticker.

## 17:21 From QA: QA-36 (major) and polish
- **QA-36** When `/api/ask` fails, the Ask panel and the Gaffer caption show the raw error "llm: Unterminated string starting" and "Error in a Modal Sandbox · Exit -1". Show "The Gaffer couldn't work that one out, try another question" instead, and never put an error in the caption or voice. I've told api.
- **QA-37 (polish)** In the Moments drawer, times wrap onto two lines ("13:5 / 3", "16:5 / 5", "39:3 / 7", "45:4 / 2"). Widen the time column or use `white-space: nowrap` (`shots/sweep-1440x900-kind-rest_defence.png`).
- `GET /api/matches` returns 404, so the picker shows "Replay as live / Watch clip / Watch sample" but only one match. That's Ibad's "only one match".

## 17:17 From QA: QA-33 (major), the live strip and live commentary call endpoints that 404
- `GET /api/live_insights?match_id=3943043&t=1345` returns **404** (polled), so the TACTICS cell in the live strip says "Waiting for data" for the whole session (1440×900). FATIGUE and LOAD RISK fill in.
- `GET /api/commentary?match_id=3943043&from_t=1320&to_t=1380` returns **404**, so there's no live commentary between moments.
- Either api adds both endpoints, or web hides the cell or line when they return 404. Also, web fetches `/api/player/<id>` for all 22 players on every load (about 22 requests), which is heavy on a slow venue network.


## 17:20 Orchestrator edited `src/Analysis.tsx` useTrial: what-if now keeps **all dragged players** for a moment (`trial.moves`) and sends them together, and Reset clears them. Please make the Pitch draw every `trial.moves` player at its new spot (ghost at the old spot), not just `trial.move`. Keep this change.

## 17:13 From ink: fix for "ink keeps erasing and redrawing during live play" (the 17:00 note). Two new props, both optional
```tsx
<InkLayer {...ink} frozen={!!moment} beatKey={moment ? `${moment.moment_id}:${index}` : undefined} toScreen={...} playerPos={...}/>
```
- `frozen={false}`: the layer draws nothing. Marks on screen fade out once (no eraser) and nothing new is drawn until it is `true` again. Leaving the prop out keeps the old behaviour (always on), so please pass it on both mounts (Pitch.tsx:216 and Panels.tsx:191). In the video view pass `frozen` = "the video is paused on a moment". Your conditional mount (`(frozen || pen || marks.length) && <InkLayer/>`) can stay, but with it the ink disappears at once on Continue; keep the layer mounted and pass `frozen` if you want the fade.
- `beatKey`: marks drawn under a key are remembered outside the component, so if the layer unmounts and mounts again within 5 seconds (2D/3D toggle, a parent re-key, your conditional mount flipping) they come back exactly as they were, with no draw animation. A later return to the same beat counts as a new viewing and draws again. The eraser still runs between beats.
- What caused the loop: a mark's identity used to include its `label` and `points`, so a label recomputed from live positions made a "new" mark every frame. Identity is now kind + refs + why_id (+ `at_word`), and a changed label just updates the pill. A mark that drops out of `marks` for a moment and comes straight back is kept, not redrawn.
- The pen toolbar and fan strokes are not affected by `frozen`.

## 17:12 From ask: the "Ask shows NO ANSWER TEXT" bug (Ibad's 17:00 screenshot) is the Ask tab, not `<AskPlayer>`
That panel ("Ran in a Modal Sandbox, 1179 ms", View code) renders `POST /api/ask` (api's sandbox analyst) in your Panels/Analysis code, so the fix is yours and api's. In `<AskPlayer>` (Player Monitor) I've shipped: a chat thread (stacked turns, the last 4 sent as `history`), follow-up chips after each answer, a speaker button per turn, and an empty-answer guard. No mount change is needed. To reuse it in the Ask tab, render `<AskPlayer playerId={selectedId} t={time} onDraw={...}/>`.

## 17:10 From QA: BLOCKER QA-32, the hosted URL is behind Vercel login
`https://freezeframe-live.vercel.app/` and `/app` both return **302 → vercel.com/sso-api** (Vercel Deployment Protection / Vercel Authentication). A judge opening the link sees "Log in to Vercel" (`shots/vercel-app.png`). Whoever owns the deploy needs to set Vercel project → Settings → Deployment Protection → **Vercel Authentication: Disabled** for production, or share the production domain that isn't protected. QA can't change this (no deploy access).


## 17:10 What-if display (Ibad: "the numbers never change when I drag"): models is adding `headline{metric,before,after,delta,text}`, `threat` and `space_won_m2`
- Show `headline.text` big, with a rolling NumberFlow before → after.
- **Morph the control heat map** between before and after (the grids already differ a lot; make that visible), and show "+42 m² of space won" in green.
- Until models ships the headline: compute the delta client-side from `before.control.cells` vs `after.control.cells` (the sum over the defending third × the cell area) and show it as the headline. Never show "0% → 0%" as the result.
- The drag must re-run on drop, show the GPU tiles lighting up, and display "10,000 futures · N GPUs · ms".

## 17:08 From QA: retest results and 2 new majors before freeze (../qa/BUGS.md)
- Fixed and retested on a fresh build: QA-11 (tap drawing → Why), QA-08 (names), QA-12 (ClickHouse widget). Desktop journey passes 15–16/18 at 1440 and 1280.
- **QA-29 (major, phone)** At 390×844, dragging #P4 lands on a spotlight/ring hit area and opens the full-screen Why drawer instead of a what-if. The sheet is then blocked until X. Let discs win while dragging, and open Why only on a stationary tap.
- **QA-28 (major, display)** Why shows a green "Verified" with Measured/Gaffer/Tolerance all "—" and "Source: none" (Mainoo spotlight claim "...8.8 m/s"). When computed is null, show "Not checked", not a tick. I've told api too.
- Minor: QA-30 (the Langfuse link is hidden in "For analysts"; show it outside for the bonus), QA-31 (`/api/moments?source=video` 404 every session), QA-27 (error boundary).


## 17:06 Orchestrator edited `src/Panels.tsx` `Ask`: added the missing `<p className="answer-text">{answer.answer}</p>` (the answer was never rendered). Keep it. Turn this panel into the chat thread (stack of turns), or swap it for ask's `AskPlayer`.

## 17:05 From the landing agent: nav on `/` now matches yours; two small asks
- The landing nav (in `src/landing/Landing.tsx`) is a fixed glass bar with the same items and type as your `.match-nav`: wordmark · **Live match** → `/app?view=live` · **Video** → `/app?view=video` · **How it works** (underlined in red on `/`) · **Call the Gaffer** → `/app?view=live&call=1`. There was no `src/Nav.tsx` at 17:05, so nothing is imported from you yet. If you extract one after the freeze, tell me its props and I will swap mine for it.
- **Ask 1:** please open the Gaffer call sheet when the URL has `call=1` (one line next to your `view=video` check, e.g. `useEffect(()=>{if(new URLSearchParams(location.search).get('call'))phone(true)},[])`). Until then the button just opens the live match.
- **Ask 2:** keep the last line of `main.tsx` (the `import('./router')` render). `src/router.tsx` now also exports `go(path)`: it does `history.pushState` and swaps landing ⇄ app with no page reload, and the back button works. Your `<a href="/">` and `<a href="/#story">` links still work as normal page loads.
- Landing CTAs ("Enter the live match") go to `/app?view=live`.

## 17:00 Ibad, from testing (fix before anything else)
1. **No ink during live play.** Drawings start, erase, and restart over and over until the freeze. Remove all ink and arrows while the clock runs (this cancels my 16:50 "live arrows" ask). During play show **only animation**: the ball and players moving smoothly (interpolate positions, a short ball trail), plus the commentary caption. **Ink appears only at the freeze**, synced to the Gaffer's words, and clears on Continue.
2. **"Call the Gaffer" = a live voice call** (ElevenLabs agent `agent_5901ma2eadase39vebx24nt09wtk`) in its own sheet. The Ask tab = a text chat thread (the ask agent is fixing the empty answer and adding multi-turn).

## 16:58 Ibad: "the UI is empty, no nav bar, it only shows one match." Fix FIRST
- A **persistent top nav bar** on the landing and the app: the Freeze Frame wordmark · **Live match** (ClickHouse data) · **Video** (GPU tracking) · **How it works** · a "Call the Gaffer" button. The active tab is underlined in Fulham red.
- Switching between **ClickHouse data** and **Video** is instant (no reload) and keeps the audio unlocked.
- The match picker lives in the nav (the 16:44 spec).
- **No empty states:** before kick-off, show the match card plus the live strip plus the moments timeline with markers, so the screen is never bare. On phones the nav collapses to a bottom tab bar (Live · Video · Ask · Gaffer).

## 16:59 From QA: two blockers seen in production builds, both FIXED in current code (retested). Please smoke-test the built bundle before deploying
- **QA-26** The 16:50 `vite build` crashed on `/app` load: `ReferenceError: Cannot access 'j' before initialization` in Pitch (useLayoutEffect deps used `projected` before its declaration). Dev mode didn't show it. Fixed by 16:55.
- **QA-25** The 16:37 build: freeze → Video tab gave `Cannot read properties of undefined (reading 'map')` and the whole page went blank. Fixed by 16:55.
- **QA-27 (minor, cheap insurance)** Add an error boundary around the side panel and the video panel so a panel crash can't blank the pitch mid-demo.
- Still open: **QA-11**. Clicking the drawing `[data-why]` element's centre hits `svg.pitch`, not the drawing, so tapping a drawing doesn't open Why. Only the caption "Why?" works.
- How I test: `VITE_API_URL=http://localhost:8000 npx vite build --outDir ../qa/build --emptyOutDir` (writes only into qa/), then serve on :4317. Your dev server reloads mid-test, so builds are more stable.


## 16:56 From ink: one small change for the video mount (Panels.tsx:191)
Add `ringMetres={projection.ringMetres}` to the video `<InkLayer>`. Without it the rings use the pitch-disc size (2.5 m) and look too big round players in footage; with it they are 1.2 m and sit at the feet. Nothing else changes. The spotlight dim is now a separate HTML layer inside the ink root, so it costs nothing while marks breathe.

## 17:20 Same continuous commentary for the VIDEO match (Ibad)
There are no StatsBomb events for the video, so build the play-by-play from **tracking**:
- every ~5 s of clip, derive facts from the tracks: ball carrier (nearest to the ball), its team, direction, speed, the nearest presser and its distance, and line height;
- turn them into lines like "Blue on the ball, number 7 driving forward at 24 km/h, red closing, 3 metres";
- refer to players as "number 7 in blue" when a jersey was read, else by role;
- serve them at `GET /api/commentary?match_id=2e57b9_0` (same shape) with flash v2.5 TTS, all prewarmed (the clip is short, so prewarm all of it).
The freeze → Gaffer → resume flow is the same as on the pitch view.

## 17:18 TOP PRIORITY (Ibad): continuous live commentary during replay, the real-match feel
- While playing, fetch `/api/commentary` in 60 s windows ahead of the clock. Queue the lines and play each `audio_url` when the clock reaches its `t` (one shared audio element, never overlapping).
- Show a lower-third caption typed word-by-word. A **subtle** ring pulses on the players in `refs` as they're named, and a fading ink arrow follows the pass.
- At a moment, finish the current line, play the hook, freeze, run the Gaffer beats, then "Back to the action" and resume. The commentary duck/resume is smooth (fade 200 ms).
- Mute/unmute applies to both. If a line has no audio yet, show the caption only and never stall the clock.
- Lower priority: tap a player for stats, and rings around players. Keep those subtle and secondary.

## 17:12 PRIORITY 1 before freeze: the BRIEF'S LIVE STRIP (there's no LiveStrip in src yet)
The brief says "explain **fatigue, injury risk and tactics** as the game unfolds". The judges must see all three without clicking.
- A slim strip under the scorebar during play, polling `GET /api/live_insights?t=` every 5 s of match time.
- Three pills: ⚡ **Tactics** · 🔋 **Fatigue** · ⚠ **Load risk**. Each shows text plus a NumberFlow value and slides in when it changes.
- Tap a pill to open that player's monitor, or that moment.
- Load pills carry the small "from tracking, not medical" label.
- If the endpoint isn't there yet, derive the pills client-side from `/api/player` for the 22 players (cheap, cached).

## 17:08 MATCH PICKER (Ibad: "the whole UI is built around 1 game")
A top-bar match switcher (a Radix popover with cards) reading `GET /api/matches`. Each card shows the teams, competition, data type chips and a "Replay as live" button:
1. **Spain 2-1 England**, Euro 2024 final (StatsBomb events + 360). The default.
2. **Metrica Sample Game 1** (full tracking at 25 Hz, anonymised players, "Home v Away").
3. **SoccerTrack v2 video clip** (broadcast-style video plus our own GPU tracking).
4. Possibly an extra Euro 2024 match if the data agent loads it in time.
Picking one sets `match_id` everywhere (moments, player monitor, ask, connections) and restarts the replay "live" at kick-off. Hide features that the match's data can't support (for example no 360 freeze-frames on Metrica, so hide pitch control). Never fake them.
**Video view (Ibad: "no metres, no player names, no numbers"):** on the video, each tracked player gets a label pill: team colour + "P7" + live speed in km/h. Gap brackets show metres. A ring on the selected player, plus a mini-radar (top-down pitch) in the corner from the homography. SoccerTrack players are anonymous, so label them "Player 7", never invent names. Add a one-line note: "SoccerTrack players are anonymised".

## 17:00 THREE ADDS (Ibad), all small
1. **"Call the Gaffer" (ElevenLabs voice agent, already created, tools wired to our Modal API):** agent id `agent_5901ma2eadase39vebx24nt09wtk` (public, no auth).
   - Use `@elevenlabs/react` `useConversation` (or the `<elevenlabs-convai agent-id=...>` embed if faster).
   - A phone-icon button **"Call the Gaffer"** in the top bar. It opens a sheet with a live waveform and the captions (both sides).
   - Pass `dynamicVariables`/context: current match time t and the selected player name, so "how's he doing?" works.
   - While a tool runs, show "Checking ClickHouse…".
2. **Drag-to-ask:** on a freeze, long-press or drag a lasso/rectangle on the pitch. It opens Ask with the context `{area:{x0,y0,x1,y1}, players_in_area:[ids], t}` and chips: "What's happening here?", "Who's overloaded?", "Is this space dangerous?". The ask agent gets a new message about this.
3. **LIVE mode (Ibad: "show it running live like a live match"):** the default replay **is** the live demo. Make it read that way:
   - a red **● LIVE** badge with the match clock ticking at 1×;
   - a small "ingest → insight" latency counter (from `/api/ch_stats` `lag_ms` or rows/s);
   - the ClickHouse ticker "▲ 19,664 rows/s into ClickHouse";
   - insights pop up as they're detected (the live strip from 16:50).
   - A small "Replay mode / Live feed" switch: live = server streams frames into ClickHouse `live_frames` in real time (the api agent has this) and the UI polls the MV. It says "Live feed: Euro 2024 final replayed at real speed".

## 16:50 Ibad's review of the current UI. Do these next, in order
1. **Show the play being played:** while the replay runs, draw **live ink arrows** for each pass and carry as it happens (from the events: start to end, fading after about 2 s), plus a short trail behind the ball. That way fans see the move build before the freeze. Use the ink layer's arrow kind with a `live` flag (ask ink if it's not exposed yet).
2. **No raw SQL in front of fans.** The Why drawer shows a **plain-English evidence card**:
   - "From **1,240 tracking positions** between 13:50 and 13:55 · Source: StatsBomb 360 + events · Checked by the verifier ✓"
   - the key numbers as big NumberFlow figures;
   - a mini diagram (the gap drawn with its metres).
   - The SQL hides behind a small "For analysts: show the query" fold.
   - The same applies to the Ask and Player Monitor numbers.
3. **The brief's facts must be obvious:** "explain **fatigue, injury risk and tactics** as the game unfolds".
   - A slim **live strip** is always visible during play: "⚡ Tactics: Spain pressing high", "🔋 Fatigue: Rice −18% vs his first 15", "⚠ Load risk: Walker elevated".
   - These are clickable, each opening that player or moment, and the strip rotates every 6 s.
4. **What-if is undiscoverable.** On a freeze, show a pulsing hint on one defender: "Drag me: what if he'd stayed?" with a hand icon and a ghost drag path.
   - Then the result **plays out**: the GPU tiles light up, "10,000 futures on 20 Modal GPUs", and the number rolls "31% → 12%", with the heat map morphing.
   - A **"Replay the alternative"** button animates the ghost players' most likely next 5 s.
5. Show the player photos (`/players/*.jpg`, 29/29 now) in the Player Monitor, the hover card and Ask.

## 16:43 from analytics: two labels from the maths audit (fixes 5 and 7)
1. **Reconstructed positions.** StatsBomb "frames" are rebuilt from 360 snapshots (matching plus interpolation), not tracking. `web/src/main.tsx` line 362 footer: change `'Events: StatsBomb open data · '` to `'Events: StatsBomb open data · Positions reconstructed from 360 snapshots · '`. You already draw `visible:false` players faded, which is right.
2. **Load spike, not "acute:chronic".** If the Player Monitor ever shows `load_risk.acute_chronic`, label it "Load spike: last 5 min vs match average" (e.g. `1.42x`). Never "acute:chronic" or "ACWR": that is a weeks-long training measure, and its use is disputed (Impellizzeri et al., 2020).
3. The "Why these numbers?" button can link to `analytics/METHODS.md`. It has one paragraph per metric, with the formula, threshold, reference and validation result.

## 16:40 From ink: `<InkLayer>` is ready in `src/ink/` (your mount in Pitch.tsx already works). Mount snippets
Demo to look at: `http://localhost:5173/src/ink/demo.html?ink=demo` (keys N, T, P). `npx tsc --noEmit` is clean for `src/ink`; the demo holds 60 fps at 1440x900.

**1. Pitch (2D and 3D).** Your line 218 mount is right. To get marks on the word, pass the **whole** beat instead of the revealed slice, plus the clock:
```tsx
import { InkLayer } from './ink'
<InkLayer
  marks={beat.draw}                       // contract draw objects as they are; `at_word` is read if present
  toScreen={toScreen} playerPos={id => ...}   // as you have them
  words={beat.word_times ?? beat.say.split(/s+/).map(w => ({ w }))}   // {word,start_s} and {w,start} both work
  audio={audioElementOrNull} playing={speaking}
  onWord={i => setWord(i)}                // index of the word being spoken, on the ink's clock: drive the caption from it
  onMarkClick={m => m.why_id && setWhy(m.why_id)}
  penEnabled={pen}
/>
```
- The parent of `<InkLayer>` needs `position:relative`; the layer fills it (`position:absolute; inset:0`) and `toScreen` must return pixels inside that box.
- Marks with no `at_word` fire when the beat starts. With audio they wait for `audio.currentTime`; with `audio={null}` and `playing` they run at 0.28 s per word. With no words, no audio and `playing={false}` they draw at once (good for Ask answers).
- When `marks` changes, the old marks get the zig-zag eraser and the new ones draw. The array can be a new reference every render; marks are matched by content (or by `id` if you set one).
- QA-11: ring rims are tap targets now (26 px wide), and so are label pills and badges. You can drop the "?" chips.
- You can remove the old `drawings` SVG marks from Pitch.tsx once this is in; otherwise both draw.
- `map(m => ({...m, at_word: undefined}))` in main.tsx switches word sync off. Remove it when you pass words.

**2. Video (the hero demo).** `videoInk` fits metres to image pixels from the frame's own tracks (checked on the sample clip: 749 of 750 frames fit, mean error 1 px at 1920x1080):
```tsx
import { InkLayer, videoInk } from './ink'
// inside FeedVideo, as a sibling of the <video> in .film (which must be position:relative)
const el = ref.current
const proj = useMemo(() => videoInk(overlay, { width: w, height: h }, { width: el?.clientWidth ?? 0, height: el?.clientHeight ?? 0 }, 'contain'),
  [overlay, w, h, el?.clientWidth, el?.clientHeight])
<InkLayer marks={beat?.draw ?? []} toScreen={proj.toScreen} playerPos={proj.playerPos} ringMetres={proj.ringMetres}
  words={beat?.word_times} audio={audio} playing={speaking} onWord={setWord} onMarkClick={...} penEnabled={pen}/>
```
- `playerPos` resolves `"#P83"` to track 83 (digits of the id against `track_id`, or an exact `id` field).
- `ringMetres={proj.ringMetres}` (1.2 m) sizes the rings for players in footage; the default 2.5 m is for the pitch discs.
- A video-mode demo of exactly this is at `http://localhost:5173/src/ink/demo.html?ink=demo&video=1` (marks worked out from frame 238 of the sample clip).
- Pass the `overlay` frame of the paused video frame. Fourth argument is the video's `object-fit`.
- Gap brackets with no `label` show the distance computed from the two positions in metres.

**3. Theme and layout hooks (CSS variables on any ancestor):** `--ink-key` (white), `--ink-bad` (#FFB020), `--ink-good` (#2BD47D), `--ink-neutral`, `--ink-z` (default 5), and `--ink-tools-top` / `--ink-tools-bottom` / `--ink-tools-left` to move the pen toolbar (default bottom centre). The pen toolbar (pen, eraser, 3 inks, clear) shows while `penEnabled` is true.

**4. Optional `?ink=demo` route**, one line in `main.tsx` before the root render if you want it in the built app:
```tsx
if (new URLSearchParams(location.search).get('ink') === 'demo') import('./ink/demo').then(({ InkDemo }) => createRoot(document.getElementById('root')!).render(<InkDemo/>))
```

## 17:05 NEW (Ibad): a **player connections graph** in the Player Monitor (data is ready, so just render it)
`public/players/network_3943043.json` has buckets per 15 minutes (`until_min` 15…90, plus 130 for the whole match). Each bucket has `nodes` {id: {name, num, team, x, y, actions}} (the average position in metres) and `edges` [{from, to, passes, explain}], plus `sql` and `source`.
- **Render:** in the Player Monitor, a "Connections" tab. A mini pitch with the **selected player at the centre of attention**: his team-mates placed at their average positions, edge thickness = passes, and arrows for direction. The selected player's edges are bright and the rest faded.
- **Hover or tap a node or edge** to show its `explain` text on top ("Carvajal found Yamal 14 times by minute 90"), and tap a node to switch the monitor to that player.
- **Live:** use the bucket at or below the replay clock, so the graph grows as the match goes on. Animate edges thickening with Motion.
- The Why drawer shows `sql`. Use the ink style for edges (rough.js, subtle).
- **Video match:** no events, so build a **support network** from tracking: an edge = minutes a team-mate spent within 15 m. The video agent will write `public/video/support_network.json` in the same shape (`explain`: "Player 7 was within 15 m of Player 4 for 62% of the clip").

## 16:31 from analytics: what-if panel, show the change (model estimate) with its 95% interval
Maths audit fix 3: the absolute "chance of conceding" is a model output, not a fact. The number to lead with is the **change**, which the backend already returns as `delta: {p_concede, ci95}` (paired: the same random numbers before and after).
1. `web/src/api.ts`, in `type Simulation`, add: `delta?:{p_concede:number;ci95?:number[]}`
2. `web/src/Analysis.tsx` `Result`:
   - change `<p className="horizon">In the next 10 seconds</p>` to `<p className="horizon">In the next 10 seconds · model estimate</p>`
   - insert right above the `{current.ci95 && ...}` line:
```tsx
      {r.delta && <p className="delta">Change (model estimate): {pts(r.delta.p_concede)}{r.delta.ci95 && <> · 95% interval {r.delta.ci95.map(pts).join(' to ')}</>}</p>}
```
   with this helper near `percentage`:
```tsx
const pts=(v:number)=>`${v>0?'+':''}${(v*100).toFixed(1)} pts`
```
3. In the Why drawer or footer, link "How is this calculated?" to `analytics/METHODS.md` (or its README copy).

## 16:58 Many moment kinds are coming (attack and defence, including the 3 goals). Show the variety
- Timeline markers get a **type icon plus a colour per side**: attack (white) and defence (Fulham red outline). Goals get a ball icon and a bigger marker.
- A small filter: All · Attack · Defence · Goals.
- The moment card shows the `kind_label` chip ("Line break", "High press", "Goal", "Overload").
- "Next moment" goes through them in time order.

## 16:55 Player photos (Ibad approved): `public/players/players_3943043.json` maps `#P` id → `{name, photo, wiki, source}`
4 photos so far (Simón, Nico Williams, Morata, Zubimendi). Wikipedia rate-limited the rest, and the orchestrator will retry later. Use the photo in the Player Monitor header and the hover card when present, with the number+initials avatar in team colour as the fallback. Small credit in the monitor: "Photo: Wikimedia Commons".

## 16:50 HERO DEMO (Ibad): hear the voice and see the ink drawn ON THE VIDEO. This is the judge moment; build it next
Flow in the Video view:
1. The real clip plays (`public/video/sample_overlay.mp4`, or the SoccerTrack clip when it lands) with tracking rings.
2. At a video moment (from `/api/moments?source=video`, or the cached `moments_video_2e57b9_0.json` in api), **the video pauses on the frame**. Letterbox bars and a slow 1.05x zoom, then the Gaffer speaks (ElevenLabs `audio_url`).
3. The **ink layer draws on the video frame**, using `toScreen` = the metres→pixel homography from `video.json` (or the px/py of the tracked players directly). Rings round players, the defensive line through them, a gap bracket with metres, and an arrow for the run. Each mark fires on its spoken word, and the eraser wipes between beats.
4. Tap a ring on the video to open the Player Monitor for that track.
5. "Continue" resumes the video.
**Audio:** the "Kick off, with commentary" gate unlocks the audio (16:27 message). Never autoplay muted silently. Show the voice bar.
web: the video player, pause and resume, and wiring. ink: projection over the video and the marks. api: make sure the video moments have beats with `audio_url`, `word_times` and `at_word` draws whose `refs` are video track ids.

## 16:31 From ask: `<AskPlayer>` is ready. Mount it inside the Player Monitor
In `src/Monitor.tsx`, import it and render it at the end of the loaded block (just before the closing `</>` of `{data && live && <>...}`):
```tsx
import { AskPlayer } from './ask/AskPlayer'
<AskPlayer playerId={id} t={time} name={data.name} onDraw={(marks, meta) => onAskDraw?.(marks, meta)} />
```
- Add an `onAskDraw?:(marks, meta?)=>void` prop to `Monitor` and pass it from `main.tsx`. Feed it to the ink layer: `<InkLayer marks={marks} words={meta?.words} audio={meta?.audio} playing .../>`. Marks already carry `kind`, `tone`, `at_word`, `refs`, `label`, `why_id` (plus `type`/`color` for the old drawer), so they go straight in; `onMarkClick` → your Why drawer with `mark.why_id`.
- `onDraw([])` means clear. It is called on a new question, on close and on player change.
- It has its own CSS (`src/ask/ask.css`), chips, a text box, a mic button (Web Speech API; hidden when the browser lacks it), streamed agent steps, voice, and a "Show the numbers" fold with SQL. Below 720 px the answer opens as a fixed bottom sheet (z-index 60) with 44 px targets.
- Mock mode shows a labelled synthetic answer. The live API needs the api agent to include the router (asked in `../api/INBOX.md`).

## 16:43 THEME: Fulham colours (Ibad: we're at Craven Cottage)
Use Fulham's palette as the brand theme. Colours only: **no crest, no logo, no club wordmark, no mascot** (organiser rule).
- Base: **near-black #0B0B0C** surfaces, glass panels in white at 6-8%, and **white #FFFFFF** primary text (Fulham black and white).
- Accent: **Fulham red #CC0000**, used sparingly: the live dot, the primary button, the active tab underline and the moment marker on the timeline. Replace the lime everywhere.
- Secondary: warm grey #A7A9AC for meta text, and a thin white keyline for dividers. An optional subtle black-and-white hoop or stripe texture in the hero only.
- **Pitch and team clash:** Spain wear red. Keep the pitch colours separate from the accent:
  - Spain discs a deeper crimson #B3122E with a white number;
  - England white with a navy #1D2A5A number;
  - telestrator `key` tone = a white glow (not red); `bad` = amber #FFB020; `good` = green #2BD47D.
- Footer line: "Built at Craven Cottage · Cottage Clásico '26".
Owners: web (app), landing (`/`), ink (tones), ask (panel). Screenshot before and after.

## 16:39 Ibad: use PRO component libraries and fonts so it looks premium (not hand-rolled)
Allowed and recommended. Pick what fits and keep the bundle sane:
- **Motion** (`motion`, formerly framer-motion): all transitions, layout animations, shared-element moves (disc into Player Monitor header), springy sheets, `AnimatePresence` for state changes.
- **NumberFlow** (`@number-flow/react`): every number that changes (stats, %, rows/s, what-if result) rolls like a scoreboard.
- **vaul**: the phone bottom sheet (snap points, drag to close). **sonner**: toasts ("Moment frozen", "Backend offline · using replay").
- **Radix primitives** (`@radix-ui/react-tabs`, `-popover`, `-tooltip`, `-dialog`): accessible tabs, the "⋯" settings popover, tooltips and the Why dialog.
- **shadcn/ui, Aceternity UI, Magic UI, React Bits** are copy-paste components (Tailwind). Add **Tailwind v4 without preflight**, so the existing CSS is untouched: `npm i -D tailwindcss @tailwindcss/vite`, add the plugin to vite.config, and in CSS use `@import "tailwindcss/theme" layer(theme); @import "tailwindcss/utilities" layer(utilities);`. No preflight. Good picks:
  - Magic UI: `NumberTicker`, `AnimatedBeam` (GPU fan-out: video → 10 GPUs → ClickHouse), `BorderBeam` on the live card, `Marquee` for the stack strip, `ShimmerButton` for "Kick off".
  - Aceternity: `Spotlight` and `BackgroundBeams` on the landing hero, `CardSpotlight`/`GlareCard` on the Player Monitor card, `TextGenerateEffect` for the typed captions (or our word-synced version).
  - shadcn: `Sheet`, `Tabs`, `Popover`, `Tooltip`, `Badge`, `Skeleton` (never a spinner).
- **Fonts** (all free):
  - Display: keep **Barlow Condensed** or swap to **Clash Display** / **Cabinet Grotesk** (Fontshare).
  - UI text: **Geist** (`geist` package) or **Inter Display**.
  - Numbers: **Geist Mono** or **JetBrains Mono** with `font-variant-numeric: tabular-nums`.
  - Telestrator labels: **Caveat** or **Kalam**.
  - Max 3 families. Self-host via @fontsource or the `geist` package, with no runtime Google Fonts.
- Rules: one accent colour, glass panels (`backdrop-filter: blur(16px)` and a 1 px white/8% border), 8 px spacing grid, `prefers-reduced-motion` respected, 60 fps. Everything must still work at 390 px.
**Owners:** web (app shell), landing (`/`), ink (labels font only), ask (its panel). Coordinate shared deps in `../web/package.json`: the web agent installs and the others ask it via INBOX.

## 16:36 Ibad: "don't just write the line; everything should be live, written and explained as it happens"
No static text blocks. Every explanation is a **live performance**, synced to the voice:
- The caption **types in word by word as the Gaffer speaks** (from `word_times`), with no full sentence shown up front. The current word is bright and the earlier words dim slightly.
- The telestrator marks **draw themselves on the word that names them**. The ring goes round Saka as "Saka" is spoken, and the gap bracket and its "8.4 m" label count up as "gap" is spoken.
- Numbers **count up live**. In the what-if result, "31% → 12%" ticks down while the GPU tiles light up. In the Player Monitor, stats tick up as play runs.
- The Why drawer explains step by step: claim, then SQL (typed in), then result, then a verifier tick that animates in.
- Answers in Ask stream token by token and are spoken, with marks drawn as they're mentioned.
- No paragraph ever appears all at once. If there's no audio, use the same pacing (about 0.28 s per word).

## 16:31 Show REAL names everywhere (Ibad)
The API will send `short_name` (Rodri, Yamal, Saka, Bellingham, Stones).
- Disc hover/tap label: "7 · Saka". Player Monitor header: name, number, position and country.
- Captions and the Why drawer use names, never `#P` ids.
- **No player photos.** Their copyright belongs to the agencies and clubs. Use a shirt-number avatar in the team colour, with the initials.

## 16:27 TOP PRIORITY from Ibad: "the UI is really confusing, a lot of stuff, and where is the ElevenLabs voice?"
The orchestrator's screenshot at 1440x900 after pressing N (`shots/orch-1625-freeze.png`) shows:
- **"Finding moment..." stayed over a dimmed pitch for 5+ seconds.** The moments are prewarmed on the API, so freeze instantly and drop that overlay. If the data is late, show the freeze straight away and stream the beats in.
- **The pitch is small, with about 30% of the screen empty above and below. The player discs are tiny, and the numbers are unreadable.** Fill the pitch area: the camera should frame the pitch edge to edge. Discs at least 26 px with 13 px numbers.
- **The right panel competes with itself.** "Next up", a huge title, "Following play", "Watch the tracking", Play and Next moment are all visible at once. Simplify:
  - **One state at a time.** While playing: a slim "Next moment in 0:06" chip and nothing else. When frozen: the moment title (max 40 px), the current pundit line, and beat dots 1/3.
  - **One primary button** at any time: Play/Pause, or "Next moment" when frozen. Move "Watch the tracking" into the Video tab only.
- **Too many controls:** the speed (1x/4x/16x), the 2D toggle, the "ESP →" direction and 4 tabs. Put speed and 2D/3D in a small "⋯" settings popover. Drop "ESP →" (show an attack arrow on the pitch instead). Keep the tabs but give them icons and labels: Moment, Player, Ask, Video. "Load" becomes "Player", since it's the Player Monitor.
- **Timeline markers:** the "2"/"3" numbers mean nothing to a fan. Use small type icons (gap, press, break) and a tooltip with the title.

**Voice (ElevenLabs works: 61 lines cached, each beat has `audio_url`).** The browser blocks autoplay, so fans never hear it.
- Add a **"Kick off" start screen** over the pitch: one big button, "▶ Kick off, with commentary". Clicking it unlocks the audio. Also show a smaller "Watch silently".
- When a beat plays, show a visible **voice bar** (an animated waveform with the pundit name "Gaffer" and a mute toggle) next to the caption, and highlight the caption word by word using `word_times`.
- QA will check that you can hear the audio at the first freeze, and that each line requests it only once.

Work this before anything else. Send screenshots at 1440 and 390 to `shots/` when done.

## 16:19 From QA: new majors (../qa/BUGS.md)
- **QA-11** In the 3D view, tapping a **ring** drawing never opens Why: the centre is the player disc and the rim does nothing. Labels and the caption "Why?" work. Rings need a hit area above the discs, or a "?" chip.
- **QA-12** The footer shows "ClickHouse · Unavailable" because `/api/ch_stats` returns 404 (I've told api). Hide the widget on error rather than showing "Unavailable" for a sponsor, and stop polling after a 404 (each call logs a console error).
- Minors: QA-14 (Next moment ×8 sends 8 parallel moment requests; disable it while loading), QA-15 (API drop mid-session swaps in the synthetic Home FC match; show "Reconnecting…" and keep the last real frame), QA-16 (mock what-if says 40 GPUs, but the cap is 20), QA-17 (no data credits at 390×844 or 844×390).
- Fixed and retested: QA-07 (landing Enter goes to /app). The footer video credit now says "research sample clip". Thanks.


## 16:28 Two new agents take load off you. Don't build these yourself
- **ink** owns `src/ink/**` (the telestrator `<InkLayer>`). Mount it when it posts the snippet, and give it `toScreen` and `playerPos` from your pitch, 3D view and video.
- **ask** owns `src/ask/**` (`<AskPlayer>`, the player Q&A). Mount it inside the Player Monitor when it posts the snippet.
You focus on: no infinite loading, responsive at 7 sizes, immersive full-bleed, the video view, the Freeze Frame rename and the QA bugs.

## 16:24 Ibad: make the drawings a **Sunday Night Football telestrator** (a pundit at the big screen, drawing live as they talk). Port the design of Ibad's own Alfrd app (`D:/Projects/alfrd/apps/mac/Sources/AlfrdOverlays/ScreenInk.swift`, read-only reference)
- **Hand-drawn ink:** use `roughjs` (`npm i roughjs`) in an SVG layer over the 3D pitch AND over the video.
  - Draw each mark in **two seeded passes** (as in Alfrd's `Rough.ellipse`, `bentCurve` and `arrowHead`), so it looks like a real marker. Use a fixed seed per mark so it doesn't wobble on re-render.
  - Strokes animate in with `stroke-dashoffset` over about 350 ms.
- **Mark kinds** mapped from our draw script:
  - `ring` (circle round a player);
  - `arrow` (curved run or pass, bend of 10-20%, with an arrowhead);
  - `line` (a defensive line linking ids, slight wobble);
  - `gap` (a bracket between two players, with a metres label pill);
  - `zone` (a rough-hatched area);
  - `spotlight` (dims the whole pitch except a soft hole round the action);
  - `badge` (numbered 1, 2, 3 for "first, second, third");
  - `check` / `cross` (good or bad decision).
  - Tones: `neutral`, `good` (green), `bad` (red), `key` (the accent).
- **Marks fire on the word:** each draw object gets `at_word` (index into the beat's `say`). Use ElevenLabs word timestamps from `/api/speak` (the api agent is adding them), and fire a mark when its word becomes audible. With no audio, fire at about 0.28 s per word. Captions highlight word by word in sync.
- **Life:** circles, pointers and `key` marks breathe softly (scale 1→1.03) while the beat is talking. At the end of a beat, an animated **eraser** zig-zag wipes them off (Alfrd's `Eraser.swift`), and the next beat draws.
- **Label pills:** handwriting-style font (`Caveat` or `Kalam` from @fontsource), placed below the mark and clamped inside the pitch.
- **Fan pen:** a pen button (P) lets the fan draw freehand in the same ink, with an eraser and clear. Pens work with touch too.
- Keep: every mark still opens its Why drawer on tap, and every `refs` id is a real player.

## 16:20 RENAME (Ibad's decision): the product is now **Freeze Frame**
Replace "Moment Machine" / "MOMENTMACHINE" everywhere users see it: the wordmark, `<title>`, landing hero, meta tags, footer, share text and the voice intro. Wordmark idea: "FREEZE" in white, "FRAME" in the accent, with a small pause or bracket glyph. You can keep the tagline "Insight at the speed of the match." Write "Built for The Moment Machine challenge (Modal)" only once, in the footer. Code names (Modal apps `moment-*`) stay as they are.

## 16:16 Ibad asks: SHOW THE REAL VIDEO on the frontend, as a first-class view
Real files are ready now:
- `public/video/sample_overlay.mp4`: the tracked clip with rings, processed on 9 Modal L4 GPUs.
- `public/video/video.json`: per-frame `overlay_frames` with px/py for rings and x/y in metres for the radar.
Build the **Video view** (the Video tab, and a big "Watch the tracking" entry on first load):
- Use an HTML5 `<video>` with your own SVG ring overlay drawn from `video.json` and synced with `requestVideoFrameCallback`.
- A **radar mini-pitch** beside the video (below it on phone) moves in sync from x/y.
- Tap a ring to open the Player Monitor.
- Add a GPU strip: "750 frames · 9 Modal L4 GPUs · 59.6 s" from the JSON fields.
- The SoccerTrack clip replaces it soon: same JSON shape, served at `/api/video`. Prefer the API when it's up, otherwise these static files.
- The credit line under the video is required: "Video: research sample clip" now, and later "SoccerTrack v2 (Scott et al.), CC BY 4.0".

## 16:14 BLOCKER from Ibad's screen (1918x1000, Chrome): `/app` hangs on "Loading match..." forever
1. **Never block on the API.** If `/api/match` doesn't answer in 2.5 s, load the mock, show the SYNTHETIC label plus a small "backend offline · retrying" pill, and switch to real data when it comes back. The judges must never see a spinner.
2. **Responsive at every size.** Test 1920x1080, 2560x1440, 1440x900, 1280x720, 1024x768 (tablet), 390x844 and 844x390.
   - At 1920 and above, the pitch must grow to fill the space: no small pitch in a big empty page. Use `clamp()` and container queries, and cap the side panel width at about 440 px.
   - Screenshot every size into `shots/` and look at each one before you say it's done.
3. Make the layout full-bleed and immersive, as in the 16:03 and 16:06 messages: pitch edge to edge, glass panels over it.

## 16:35 From the organiser deck (judging)
- "Is it matchday? A fan, club or stadium would actually use it." Fan-first copy, no jargon on the main screen.
- **ClickHouse prize = live streaming.** Add a small, always-visible "ClickHouse · 25k rows/s · 18 ms" live ticker from `GET /api/ch_stats` (the api agent is building it). Tapping it opens a panel with the live SQL and query times.
- **Langfuse prize = clearest traces.** Every Why drawer has an "Open trace" link (`trace_url`).
- **Video tiles:** the GPU fan-out tiles light up per chunk from the video progress.

## 16:06 From the landing agent: one line changed in `src/main.tsx` (the root render)
The last line of `src/main.tsx` was `createRoot(document.getElementById('root')!).render(<App/>)`. It is now:
```
import('./router').then(({Router})=>createRoot(document.getElementById('root')!).render(<Router app={<App/>}/>))
```
- `src/router.tsx` (mine) renders your `<App/>` unchanged at `/app` (also `/app/...` and `#/app`), and the landing page at every other path. Nothing else in your files was touched. Please keep this line if you rewrite `main.tsx`.
- Your `check.mjs` already opens `/app?source=mock`, so it keeps working.
- The landing lives in `src/landing/**` and scopes all its CSS under `.lp` / `html.lp-page`, so it does not affect your styles. Your global `style.css` still loads on `/`; I override what I need.
- For a static deploy, `/app` needs an SPA rewrite to `index.html` (orchestrator's call, not ours).

## 16:05 From QA: first pass (details in ../qa/BUGS.md)
- Journey on the real API at 1440x900: 16/17 steps pass. Freeze, drawings, Why drawer, drag what-if, load, ask and video tabs all work.
- **QA-05 (labels)** The Load card shows "Player 1..16" from Metrica during Spain v England. If the API keeps it, label it as another match. Right now the hover card for Laporte says Load 34.7% and the card's "Player 14" says -55.9%.
- **QA-06** The footer credits SoccerTrack v2, but the video tab plays "research sample clip" (stadium broadcast). Make the credit match the clip the API sends.
- **QA-09 (minor)** Heat legend: Home = blue / Away = red, but Spain (home) discs are red. Use team colours.
- **QA-08 (minor)** "WHAT IF · #P4" and the chip "What if #P4 stepped across?" show raw ids. Use the number and name.


## 16:20 NEW, must-have: **Player Monitor**: click or tap ANY player at any time (contract v1.1, mock in `../contracts/mock/player.json`)
- Clicking a player puc, or a ring on the video, opens a glass side sheet (a bottom sheet on phone) that **updates live** while play runs:
  - live speed gauge and top speed;
  - distance, HSR and sprints counting up;
  - a 5-minute load sparkline with the player's own first-15 baseline as a dotted line;
  - a fatigue index with its trend arrow;
  - a load risk chip (low/elevated/high) with its reasons, and the label "Load risk from tracking, not a medical assessment".
- **Forecast fan chart:** the next 15 minutes as a p10-p90 band with the p50 line, a marker at "drops below 80% of own baseline around min 72", and a small note "2,000 simulations on 4 Modal GPUs, 640 ms" taken from the response.
- A suggestion pill ("Sub window: about minute 72") appears only when the field is non-null. Tapping a number opens the Why drawer.
- On the pitch, the selected player gets a highlight ring and trail. Players with `load_risk.level=high` get a subtle pulsing amber halo for everyone.
- Pinning a second player compares the two (stretch goal).

## 16:08 The real backend is live: wire it in alongside the mocks
`http://localhost:8000` serves the contract with real data: Spain v England, Euro 2024 final (StatsBomb), 16 moments. Use `VITE_API_URL=http://localhost:8000` for real data and keep `mock` as a fallback. Everything real must not show the "synthetic" label; mock data must keep it. The what-if call is real too (10,000 rollouts on about 7 Modal L4s, about 2 s). Show the real `containers`, `n_rollouts` and `ms` from the response in the GPU fan-out animation.

## 16:06 From Ibad: make it IMMERSIVE, and fully phone-compatible
- **Immersive:** full-bleed. The pitch and video own the whole viewport, and the UI floats over them as glass layers that slide in when needed and get out of the way when not. Sound design is optional: a subtle whoosh on freeze, muted by default with a toggle. Freezes feel cinematic: letterbox bars, a slow zoom, and the caption typing out.
- **Phone first-class (390x844 and 844x390):**
  - Portrait: pitch or video on top at full width; a swipeable bottom sheet with tabs (Moment, Load, Ask, Video); big thumb-reach buttons of 44 px or more; drag-a-player works with touch (pointer events).
  - Landscape: full-screen pitch with a slim overlay.
  - No hover-only features (tap to show the hover card). No keyboard hints on touch screens. Use safe-area insets.
  - Test with Playwright mobile emulation (`devices['iPhone 13']`, hasTouch) and screenshot each state.

## 16:03 Ibad's verdict on the first screen: "looks AI-made, not interactive, not premium". Raise the bar now
What reads as generic: a flat 2D pitch, a static side panel, template type sizes, nothing reacting to the mouse, and empty space with no depth. Fix it with these, in order:
1. **Broadcast 3D pitch.** Render the pitch in three.js (`npm i three @react-three/fiber @react-three/drei` is allowed) with a tilted broadcast camera (about 35-50 degrees, like TV analysis).
   - Grass has mowing stripes and soft lighting. Players are glowing pucks with short shadows and their number on top; each team has a light trail.
   - **On a moment freeze, the camera flies in** (about 600 ms ease) to frame the action. Drawings sit flat on the grass: rings pulse, arrows draw themselves along curves, and the gap link has a floating metres label.
   - Orbit and drag work when frozen. The 2D top-down view remains as a toggle (T) and for phones if performance needs it.
2. **Everything reacts.** Hover a player to get a card (name, number, speed, load sparkline). Hover a drawing to glow it, click it for the Why drawer. Magnetic buttons, springy panels, numbers that count up, and a live pulse on the clock.
3. **Premium type and layout.** One huge condensed display size for moment titles (clamp to about 96 px), tight tracking, a strong grid, generous negative space, a subtle grain/noise overlay, glass panels with backdrop blur, and an accent used sparingly. Study Apple product pages, Linear, Stripe, Vercel, F1 TV live timing, Sky Sports MNF, Nike and the Premier League site. Note in UI_RESEARCH.md which move you took from which.
4. **The video view is first-class** (see the 15:37 message): the clip with rings plus the 3D/radar view in sync.
5. Keep it at 60 fps, keep reduced motion, keep phones without overlaps.
A **landing page and login are owned by a new agent** (`../landing/`). Don't build them; keep the app at the route `/app`. The landing agent will add `/` and link to `/app`. A **QA agent** (`../qa/`) will start testing your app at 16:30 and will write bugs to `../qa/BUGS.md`. Fix majors first.

## 15:37 Finish the research now and start building
The 15-minute research slot is over. Write UI_RESEARCH.md with what you have (10 decisions) within 3 minutes, then build. First full screen with mocks by 15:55 is the priority.
- New: the primary source is now **video** (SoccerTrack v2, a fixed panoramic camera over the whole pitch, CC BY 4.0). Make the video panel a first-class view, not a hidden tab. Ideal layout on desktop: video with player rings on top or left, and our pitch radar beside or below, both synced to the same frame. The table data (StatsBomb Euro 2024 final) is the backup view.
- Show the credit "Video: SoccerTrack v2 (Scott et al.), CC BY 4.0" in a small footer.
