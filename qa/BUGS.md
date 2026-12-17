# QA bugs: Moment Machine

## Summary (updated 17:37, final)
**Can a judge do the 2-minute demo?** **Yes on desktop, locally and on the hosted URL (now public)** (1440×900 and 1280×720, real API, production build). Landing → Enter → Kick off → Spain v England plays → N freezes in under 0.1 s → beats with voice (1 audio request per line) → tap a drawing → Why drawer (measured number, tick, SQL, Langfuse link) → drag a defender → real 10,000-rollout what-if on 10 Modal L4s in about 2–3 s → Player load card → Ask → Video tab → keys. The phone (390×844) journey passes 16/17 (QA-29 is fixed). Ask answers are slow and often wrong (QA-24). On the hosted build, a redeploy mid-session can blank the app (QA-41). What-if effects are tiny on most moments, so use the strong demo frame.

**Worst 3 open issues**
1. QA-36 / QA-24: Ask shows the raw error "llm: Unterminated string starting" (also in the Gaffer caption), or wrong answers, after 8–15 s. Avoid Ask in the demo, or use a pre-tested chip.
2. QA-33: live commentary and the Tactics cell are dead (`/api/commentary` and `/api/live_insights` 404), so the live (non-frozen) screen looks empty (QA-39, Ibad's report).
3. QA-28: the Why drawer can show a green "Verified" on a claim with nothing measured.

How to rerun: `node journey.mjs <1440x900|1280x720|390x844|844x390> [source=mock]` (results go to `results/`, screenshots to `shots/`), and `node robust.mjs` for the robustness checks.

| ID | Sev | Title | Owner | Status |
|---|---|---|---|---|
| QA-32 | **blocker** | Hosted URL https://freezeframe-live.vercel.app redirects to the Vercel login (Deployment Protection) | deploy owner (web / orchestrator) | **fixed 17:26** (200; hosted sweep 13/14 at 1440×900) |
| QA-23 | **blocker** | What-if returns the mock (31% → 12%, 40 GPUs) on the real match: model URL has `/forecast` glued on | api | **fixed 16:58** (real: 10 GPUs, about 700 ms server, about 2 s round trip) |
| QA-01 | minor (was major) | What-if shows 0% → 0% | api / models | mostly fixed 16:58: real values now (m_line_gap_14555: Le Normand 2.35% → 2.12%, Carvajal 2.35% → 3.16%). Effects are small on most moments; demo the t=2146 frame (16.1% → 11.3% per models) |
| QA-02 | major | Ask the gaffer returns no answer (~19 s, CORS error in browser) | api | partly fixed: answers now, but 16.8 s and wrong (see QA-24) |
| QA-03 | major | First freeze on a moment takes ~9 s ("Finding moment...") | api | **fixed 16:28** (10157 now 7 ms; N froze in 155 ms) |
| QA-04 | major | 16× plays at about 5× on the real stream | api | open |
| QA-05 | major | Load card is from another match and contradicts the hover card | api / web | **fixed (api) 16:23**: `/api/load` is now statsbomb with real names; UI retest pending |
| QA-06 | major | Video clip is stadium broadcast footage but credited to SoccerTrack v2 | video / api / web | open |
| QA-07 | major | No landing page: `/` renders the app, there is no Enter button | landing | **fixed 16:14** (retested: Enter link goes to /app) |
| QA-08 | minor | Raw ids like "#P4" shown to fans | web / api | **fixed** ("WHAT IF · 14 · AYMERIC LAPORTE", chips use names) |
| QA-09 | minor | Heat-map colours contradict team colours | web | open |
| QA-10 | polish | Moment title differs between timeline and headline | api | open |
| QA-11 | major | Tapping a ring drawing does not open the Why drawer | web | **fixed 16:59** (journey: tap a drawing opens Why at 1440, 1280, 390 and 844) |
| QA-12 | major | Footer says "ClickHouse Unavailable"; `/api/ch_stats` 404 is polled about every 5 s | api / web | **fixed 16:30** ("ClickHouse 22.5k rows/s · 7 ms") |
| QA-13 | major | What-if is sometimes slow and uses few GPUs (4.4–7.5 s, 2–3 containers) | api / models | **fixed 16:58** (10 GPUs, 677–760 ms server, 1.9–3.0 s round trip) |
| QA-14 | minor | Next moment ×8 sends 8 parallel `/api/moment` requests | web | open |
| QA-15 | minor | If the API drops mid-session, the real match turns into the synthetic "Home FC vs Away FC" | web | open |
| QA-16 | minor | The mock what-if claims "40 Modal GPUs", above the 20-container cap | web | open |
| QA-17 | minor | No data credits on phone (390×844, 844×390) | web | open |
| QA-18 | minor | A Why claim names 3 players, but the SQL checks 2; the claim shows raw ids | api | open |
| QA-19 | minor | Moment title says "Home counter-press", but the beat says the away side swarm | api | open |
| QA-24 | major | Ask answer is wrong: "Jordan Pickford was open between the lines" (England GK) | api | open. **Root cause (17:31):** the analyst filters `visible`, but every StatsBomb-360 player is `visible:false`, so answers like "Guehi is not visible" and "No players visible" follow |
| QA-25 | blocker | Video tab after a freeze blanked the whole app (`Cannot read properties of undefined (reading 'map')`) | web | **fixed 16:55** (build retest: freeze → video, and drag → player → ask → video, no errors) |
| QA-26 | blocker | Production build crashed on `/app` load: `ReferenceError: Cannot access 'j' before initialization` (Pitch `useLayoutEffect` deps used `projected` before its declaration) | web | **fixed 16:55** (rebuilt, 22 players, no errors) |
| QA-27 | minor | No error boundary: one panel crash blanks the whole app | web | open |
| QA-28 | major | Why drawer shows "Verified ✓" with Measured "—", Gaffer "—", "Source: none" (claim "…at 8.8 m/s") | api / web | open |
| QA-29 | major | Phone: dragging a player inside a spotlight or ring opens Why instead, and the full-screen drawer then blocks the sheet | web | **fixed 17:24** (390×844 journey 16/17: drag → what-if, tap → Why) |
| QA-30 | minor | Langfuse trace link is hidden inside "For analysts: show the query" | web | **fixed 17:24** ("Open trace · Langfuse" shown in the drawer) |
| QA-31 | minor | `GET /api/moments?source=video` returns 404 on every session (console error) | api / web | open |
| QA-33 | major | Live strip TACTICS stays "Waiting for data" (`/api/live_insights` 404); `/api/commentary` 404, so no live commentary | api / web | open |
| QA-34 | minor | `/api/player/<id>` is fetched for all 22 players on every load | web | open |
| QA-35 | info | Match picker has 3 entries ("Replay as live", "Watch clip", "Watch sample") but only one actual match (Spain v England). This matches Ibad's "only one match" | web / api | open |
| QA-36 | major | Ask shows the raw error "llm: Unterminated string starting" / "Error in a Modal Sandbox · Exit -1" in the panel and the Gaffer caption | api / web | open |
| QA-37 | polish | Moments drawer times wrap ("13:5 / 3") | web | open |
| QA-38 | minor | 390×844 video view: "Back to pitch" overlaps the timeline markers; no Next moment button in video view | web | open |
| QA-39 | major | Ibad's "UI is empty": in live (non-frozen) play at 1440, every disc is drawn faded, the Tactics cell says "Waiting for data", and the right panel collapses to tabs plus "Next moment in 00:04" | web (+ landing nav OK) | open |
| QA-40 | polish | Match picker lists "Replay as live" twice on the hosted build | web | open |
| QA-41 | major | Hosted: after a redeploy, opening Call the Gaffer fetches a deleted lazy chunk (`Call--c6MIBsC.js` 404) and the app goes blank | web / deploy | open |
| QA-20 | minor | Landing hero 3D runs at 30–47 fps at 1440×900 (worst frame 117 ms) | landing | open |
| QA-21 | minor | Landing trace strip says "Claude pundit", but the live pundit is Mistral | landing | open |
| QA-22 | polish | Landing 12–13 px meta text has 3.9:1 contrast | landing | open |

---

### QA-01 · major · What-if shows 0% → 0% · owner: api (and models)
- **Steps:** real API (`/app`), press N (moment `m_counter_press_10157`, 16:55), drag #P4 about 2 disc-widths left.
- **Happened:** "10,000 futures on 9 Modal GPUs · L4 · 1188 ms", then "Chance of conceding 0% → 0%", "95% interval: 0% to 0%", "Ball only: 0%". The caption reads "0.0% before, 0.0% after". The heat map does change.
- **Expected:** a non-zero p_concede that moves with the drag. This is the hero moment.
- **Shot:** `shots/1440x900-08-drag-a-defender-what-if.png`

### QA-02 · major · Ask the gaffer returns no answer · owner: api
- **Steps:** Ask tab, type "Who was open between the lines?", press Enter.
- **Happened:** "No answer available. Try again." The browser console shows `Access to fetch at 'http://localhost:8000/api/ask' ... blocked by CORS policy: No 'Access-Control-Allow-Origin' header`, so the error or timeout response has no CORS header. A direct `curl POST /api/ask` took about 19 s and returned `"answer":"The analysis did not return an answer."`. The server log shows Mistral 400: `reasoning_effort none is not supported for this model`.
- **Expected:** an answer in a few seconds, with sandbox ms and exit code shown.
- **Shot:** `shots/1440x900-11-ask-the-gaffer.png`

### QA-03 · major · First freeze takes ~9 s · owner: api
- **Steps:** load `/app` on the real API and press N.
- **Happened:** `GET /api/moment/m_counter_press_10157` took 8,874 ms, and the pitch showed "Finding moment..." for 9 s. Cached moments return in about 7 ms.
- **Update 16:12:** this moment is **never cached**. The hammer test made 7 back-to-back requests, and each took 8.5–8.9 s (`m_line_gap_13520`: 3.4 s). A 25 s wait in one run ended with "Replay unavailable · Retry".
- **Expected:** under 1 s. Pre-warm every moment in `moments_index` at startup.
- **Shot:** `shots/1440x900-04-freeze-at-a-moment-n-next-moment-.png` (first run)

### QA-04 · major · 16× plays at about 5× · owner: api
- **Steps:** `curl -N "http://127.0.0.1:8000/api/stream?from=1362&speed=16"` for 4 s.
- **Happened:** 1× is correct (4.1 match-s in 4 s), but 16× advances only 20.8 match-s in 4 s (about 5.2×) at about 3.75 frames/s. In the UI, 16× moved the clock by 3 s in 2 s in one run and 21 s in another. 4× is close (7 s in 2 s).
- **Expected:** 32 match-s per 2 s at 16×, at about 10 Hz.

### QA-05 · major · Load card is from another match · owner: api (data) / web (labels)
- **Steps:** Load tab during Spain v England.
- **Happened:** the card says "metrica · high-speed running" and lists "Player 1 … Player 16" from Metrica Game 1, while the pitch shows Spain v England. The hover card for "14 · Aymeric Laporte" shows Load 34.7%, but the card's "Player 14" shows −55.9%. "Player 1" (series ends after 7 windows, now 0.0) is flagged "Red-zone load" at −100%.
- **Expected:** load for the match on screen, or a clear "Metrica sample match, synthetic/other match" label. A player with no data, or one who has been subbed off, must not get a red-zone flag.
- **Shot:** `shots/1440x900-10-load-card.png`

### QA-06 · major · Video credit mismatch, broadcast footage · owner: video / api / web
- **Steps:** Video tab.
- **Happened:** the clip (`2e57b9_0_web.mp4`, label "research sample clip") is a broadcast-style stadium shot with visible sponsor boards and a "SCOUTING FEED" watermark. The footer credits "Video: SoccerTrack v2 (Scott et al.), CC BY 4.0".
- **Expected:** the SoccerTrack v2 clip, or a correct credit for this clip. The rules forbid broadcast footage beyond the listed clips.
- **Shot:** `shots/1440x900-12-video-view.png`

### QA-07 · major · No landing page · owner: landing
- **Steps:** open `http://localhost:5173/`.
- **Happened:** `/` renders the app directly. There is no hero and no "Enter the live match" button. `../landing/PROGRESS.md` is empty.
- **Expected:** a landing page at `/` with one click into `/app`.

### QA-08 · minor · Raw ids shown to fans · owner: web / api
- "WHAT IF · #P4" and the chip "What if #P4 stepped across?" show contract ids. Show "#4 Laporte" or the shirt number and name instead.

### QA-09 · minor · Heat-map colours contradict team colours · owner: web
- The legend says "Control: **Home** (blue) / **Away** (red)", but Spain (home) discs are red and England (away) discs are white. Red on the heat map therefore means England, not Spain. Use the team colours, or a neutral pair that matches the discs.
- **Shot:** `shots/1440x900-08-drag-a-defender-what-if.png`

### QA-10 · polish · Moment title mismatch · owner: api
- The timeline tooltip, from `moments_index`, says "25.1 m gap in the back line, runner level", while the headline from `/api/moment` says "25-metre gap in the back line, runner level". Use one wording.

### QA-11 · major · Tapping a ring drawing does not open the Why drawer · owner: web
- **Steps:** real API, 1440×900 or 1280×720, 3D view. Press N (counter-press moment, rings only), then click a ring on its centre or its rim.
- **Happened:** no dialog. At the ring's centre, the top element is the player disc (`circle`), so the tap goes to the player. Rim clicks do nothing either. Labelled drawings ("11.4 m") work, and the caption's "Why?" works.
- **Expected:** every drawing is tappable and opens Why ("tap a drawing" is in the demo). Give rings a hit area above the discs, or a small "?" chip on each ring.
- **Shot:** `shots/probe-04-click-ring-rim-not-centre-.png`, `shots/1280x720-06-tap-a-drawing-why-drawer.png`

### QA-12 · major · "ClickHouse Unavailable" in the footer · owner: api (endpoint) / web (fallback text)
- **Happened:** the web polls `GET /api/ch_stats` (7 requests in about 40 s, 14 per session), every request returns 404, and the footer shows "ClickHouse · Unavailable" to judges. This hurts the ClickHouse bonus prize. Each request also logs a red console error.
- **Expected:** api serves `/api/ch_stats`, or web hides the widget when it is missing. Never show "Unavailable" for the sponsor we're pitching.
- **Shot:** `shots/probe-04-click-ring-rim-not-centre-.png` (bottom right)

### QA-13 · major · What-if is sometimes slow and uses few GPUs · owner: api / models
- **Happened:** across runs, `POST /api/whatif` took 2.1 s ("9 Modal GPUs · 1188 ms"), then 6.7 s ("2 Modal GPUs · 4905 ms"), then 4.4 s ("3 Modal GPUs · 3468 ms"). The hero beat is meant to land in about 2 s on about 7–9 containers.
- **Expected:** keep containers warm (`/warm` before the demo, or `min_containers` only during the demo window if allowed) so the fan-out stays at about 2 s.

### QA-14 · minor · Repeated Next moment clicks · owner: web
- Clicking Next moment 8 times quickly sends 8 parallel `/api/moment` requests for the same id, each taking about 8.7 s on the server. The final state is correct (stale replies are ignored). Disable the button while loading, or dedupe requests by id.

### QA-15 · minor · API drop swaps in the synthetic match · owner: web
- **Steps:** real session, block `localhost:8000`, press N.
- **Happened:** the app reloads the mocks, and the clock jumps from 13:5x to 10:24 on "Home FC vs Away FC". It is labelled "Synthetic · Offline · Retry". When the API comes back, it returns to the real match.
- **Expected:** keep the last real frame and show "Reconnecting…" with auto-retry. Use the synthetic match only when the API was never reachable.
- **Shot:** `shots/robust-dies-02-n-with-api-dead.png`

### QA-16 · minor · Mock what-if claims 40 GPUs · owner: web (`public/mock/whatif.json`)
- The fallback shows "10,000 futures on 40 Modal GPUs · Synthetic". Our cap is 20 containers, so a judge who knows the rule would catch it. Use a value at or below 20.

### QA-17 · minor · No data credits on phone · owner: web
- At 390×844 and 844×390, the page text has no "StatsBomb" or "SoccerTrack/research clip" credit. The desktop footer has them.

### QA-18 · minor · Why claim names 3 players but the SQL checks 2 · owner: api
- The claim reads "DISTANCE #P21-#P24-#P26 = 5.0 M", but the SQL only measures #P21 to #P24 (computed 4.76). The claim also shows raw ids instead of names.

### QA-19 · minor · Moment title contradicts the beat · owner: api
- `m_counter_press_10157` has the title "Home counter-press swarms the ball", but beat 1 says "Laporte wins it and immediately three away players swarm him". Laporte plays for Spain (home), so this is England's counter-press.
- **Shot:** `shots/probe-04-click-ring-rim-not-centre-.png`

### QA-20 · minor · Landing hero below 50 fps · owner: landing
- Headless Chromium with the GPU on (the shared laptop): hero 31.8 fps (worst frame 116.7 ms) at 1440×900 and 40–47 fps at the other sizes. Scrolling recovers to 53–60 fps. The first chapter, at the hero's end, dips to 35 fps.

### QA-21 · minor · "Claude pundit" claim · owner: landing
- The landing trace strip lists "Claude pundit", but the Why drawer on the real API says `mistral-medium-latest` (the Anthropic proxy returns 403). Use the model actually in use, or a neutral "LLM pundit".

### QA-22 · polish · Low-contrast meta text on landing · owner: landing
- The chapter counter "04", "PLAYERS", "METRES", "GAP BETWEEN THE CENTRE-BACKS" (12 px) and the footer note (13 px) measure 3.93:1. The target is 4.5:1 for text under 18 px.

### Checked and OK (16:22)
- **TTS/API spam:** 3 moments played through give 3 `/api/audio/*.mp3` requests, with no repeats and no `/speak`. That is at most 1 per line. Fixed compared with yesterday.
- **Reduced motion:** no long or infinite CSS animations on the app freeze. The landing also checks this.
- **Resize** 1440 → 390 → 844 → 1280 while frozen: no horizontal overflow and no overlapping controls.
- **API down at load:** the synthetic fallback shows "Synthetic" plus "Offline · Retry". A 6 s moment delay shows "Finding moment...", and a stale moment reply is ignored after a second N.
- **Landing:** no "injury" wording; credits cover SoccerTrack, StatsBomb and Metrica; every number is tagged "EXAMPLE" or "synthetic"; 3 CTA links go to `/app`.

### QA-23 · blocker · What-if serves the mock on the real match · owner: api
- **Steps:** `POST /api/whatif {"moment_id":"m_line_gap_13520","moves":[{"id":"#P18","x":60,"y":20}]}` at 16:28.
- **Happened:** it returns `mock/whatif.json` (`containers: 40, ms: 1840, 0.31 → 0.12`, "Four steps across, the lane shuts…", `_synthetic: true`) for every moment and every move. `server.log` shows `whatif call failed: 404 ... moment-models-api.us-east.modal.run/forecast/whatif` (and `/forecast/warm`). The model base URL has `/forecast` appended.
- **Expected:** the real Modal what-if. The models agent reports t=2146 gives 16.1% → 11.3%.

### QA-24 · major · Ask answer is wrong · owner: api
- **Steps:** `POST /api/ask {"question":"Who was open between the lines?","t":1015}`.
- **Happened:** after 16.8 s (sandbox 3,960 ms, exit 0, 10 rows, 1 drawing) it answers "Jordan Pickford was open between the lines." Pickford is England's goalkeeper.
- **Expected:** an outfield player between the opposition's lines, in under about 8 s. Exclude goalkeepers in the prompt or the code template.

### QA-25 · blocker (fixed) · Video tab crashed the app after a freeze · owner: web
- **Steps (16:37 production build):** `/app`, Kick off, N, then the Video tab (also after drag, Player or Ask).
- **Happened:** `Cannot read properties of undefined (reading 'map')`. React unmounted and the page went fully blank (`shots/1440x900-13-video-view.png`). Reproduced 4 of 4 times in `probe-seq.mjs`.
- **Retest 16:55:** fixed in the current code.

### QA-26 · blocker (fixed) · Production build crashed on load · owner: web
- **Steps (16:50 build, `vite build`, served statically):** open `/app`.
- **Happened:** `ReferenceError: Cannot access 'j' before initialization at CM (Pitch)`. The `useLayoutEffect` deps `[target, hint, projected]` came before `const projected = three && ready`. The dev server hid it while it hot-reloaded. **Before you deploy, always smoke-test the built bundle, not only `npm run dev`.**
- **Retest 16:55:** fixed.

### QA-27 · minor · No error boundary · owner: web
- Any render error in a side panel blanks the whole screen (QA-25). Wrap the tabs panel and the video panel in an error boundary that shows "This panel failed · Retry", so the pitch stays up during the demo.

### QA-28 · major · "Verified" tick with nothing measured · owner: api (verifier) / web (display)
- **Steps:** 390×844 (and any size), freeze `m_line_gap_14555`, tap the spotlight on Mainoo.
- **Happened:** the claim "Spotlight on Kobbie Mainoo: Kobbie Mainoo is level with the line and surging through it at 8.8 m/s." shows **Verified ✓**, but Measured "—", Gaffer "—", Tolerance "—", "Source: none". The 8.8 m/s inside the claim was never checked.
- **Expected:** the verifier extracts and checks the speed (it does for the separate "SPEED KOBBIE MAINOO = 8.8 M/S" claim: 8.83 measured). Otherwise show "Not checked", never a green tick.
- **Shot:** `shots/390x844-09-drag-a-defender-what-if.png`

### QA-29 · major · Phone: drag lands on a drawing and opens Why · owner: web
- **Steps:** 390×844 (touch), freeze, drag #P4.
- **Happened:** the press hits a drawing's hit area, so the Why drawer opens full-screen instead of starting the what-if. Every later tap on the sheet then times out until the drawer is closed with X. At 844×390 the same drag doesn't start a what-if either.
- **Expected:** player discs win over drawing hit areas while dragging. Open Why only on a tap that doesn't move, or on the drawing's label.

### QA-30 · minor · Langfuse link hidden · owner: web
- The Why drawer now keeps the SQL and the Langfuse trace link inside a collapsed "For analysts: show the query". The hero step says the judge sees the SQL, the tick and the trace. Consider showing "Open trace · Langfuse" outside the disclosure (it matters for the Langfuse bonus).

### QA-31 · minor · `/api/moments?source=video` 404 · owner: api / web
- Every session logs `404 GET /api/moments?source=video`. Add the endpoint, or stop calling it.

### QA-32 · blocker · Hosted URL needs a Vercel login · owner: whoever deploys (web / orchestrator)
- **Steps:** open `https://freezeframe-live.vercel.app/` or `/app` in a fresh browser (17:10).
- **Happened:** `302 → https://vercel.com/sso-api?...`, which shows "Log in to Vercel" with Continue with Email/Google/GitHub. A judge can't see the app.
- **Expected:** the public app. Turn off Vercel Authentication (Deployment Protection) for production.
- **Shot:** `shots/vercel-app.png`

### Sweep 17:20 (orchestrator checklist, production build of web at 17:18, real API, 1440×900)
| Feature | Result |
|---|---|
| Landing → app | works |
| Nav bar | works: "Live match / Video / How it works", Matches picker, Call the Gaffer, settings. Ibad's "no nav bar" is fixed on localhost |
| Kick-off audio | works: 3 audio requests in 8 s after "Kick off, with commentary"; "GAFFER · Loading audio" |
| Live commentary | **broken**: `/api/commentary` returns 404 (QA-33) |
| Live strip | Fatigue ("Lamine Yamal vs first 15 −57.5%") and Load risk ("John Stones · elevated") work; **Tactics shows "Waiting for data"** (`/api/live_insights` 404, QA-33) |
| Match picker | **partial**: 3 entries (Replay as live / Watch clip / Watch sample), one real match; `/api/matches` returns 404 (QA-35) |
| Moments of every kind | 11 markers: counter-press ×5, line gap ×2, rest defence ×1. A Moments drawer with All/Attack/Defence/Goals filters works. Times wrap (QA-37) |
| Freeze + Gaffer voice + ink | works: ink on the pitch, caption "There's a 25.1-metre hole between Stones and Guehi." |
| Tap a drawing → Why | works at 1440 in the 17:00 run; in this run the click timed out (covered by the open Moments drawer, a test artifact) |
| What-if drag | works: 10,000 futures on 9 L4s, 1,212 ms. Defensive-third control "2,023.23 → 2,023.23 m²" for a far-away defender (honest zero) |
| Tap a player → monitor | partial: photo and load present; no fatigue or forecast text found on #P10 |
| Ask (chips, follow-ups) | **broken**: a raw LLM error is shown (QA-36). Follow-up chips and the box are present |
| Call the Gaffer | works: ElevenLabs dialog "Start a voice call using your microphone" (call not started in headless) |
| Video view | works: plays (t 4.9 → 7.0 s), pauses, 40 track rings |
| ClickHouse ticker | works ("64.7K rows/s · 119 ms") |
| Langfuse links | present in the Ask answer and the what-if ("Open trace · Langfuse"); the Why drawer link sits inside "For analysts" (QA-30) |
| Hosted Vercel URL | **blocker**: Vercel login wall (QA-32) |

### Hosted sweep 17:27 (https://freezeframe-live.vercel.app, API on Modal, 1440×900): 13/14
Works: landing → app, nav, kick-off audio (3 requests / 8 s), match picker (4 entries, one match), 10 moment markers, freeze + ink + caption, **tap drawing → Why with numbers (25.13 m measured), verified, SQL and Langfuse link**, what-if (10,000 futures on 9 L4s, 1,279 ms), Ask (sandbox 1,622 ms, exit 0, "View code", Langfuse link), Call the Gaffer dialog, video (plays, pauses, 42 track rings), ClickHouse ticker.
Still wrong: Ask answer to the chip "What if Guehi steps inside?" is **"Guehi is not on"** (15 s), though Guehi is in the moment's caption (QA-24). `/api/live_insights` and `/api/moments?source=video` return 404 on the hosted API too (QA-33, QA-31). The player monitor shows no fatigue or forecast text for #P10. Shots: `shots/sweep-vercel-1440x900-*.png`.

### QA-41 · major · Redeploy mid-session blanks the app · owner: web (deploy)
- **Steps:** hosted site, 390×844, open `/app`, use it for about 1 min while a new deploy lands, then tap **Gaffer**.
- **Happened:** `Failed to fetch dynamically imported module: .../assets/Call--c6MIBsC.js` (now 404), and the whole page goes blank.
- **Expected:** no redeploys after the freeze. Add `vite:preloadError` → reload, plus an error boundary (QA-27).
- **Shot:** `shots/sweep-vercel-390x844-13-video-view-play-pause-ink-track-tap.png`

### Hosted sweep 17:30, 390×844: 11/14
Same passes as desktop (landing, nav, kick-off audio, moments, freeze, Why with Langfuse, what-if, Ask runs in the sandbox). Fails: the monitor has no fatigue or forecast text; Ask answers "Guehi is not visible" (QA-24); Gaffer → blank app (QA-41), which blocked the video and ticker checks.

### Final hosted retest 17:38 (1440×900): 12/14
It matches the 17:27 run. The open items are QA-24 (Ask "Guehi is not on…", wrong), the monitor without fatigue or forecast text, and the ClickHouse ticker text not found after the video view. No page errors in this run.
