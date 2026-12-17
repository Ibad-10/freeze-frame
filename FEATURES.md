# Moment Machine: feature list and priorities

Table 2 (Modal), "The Moment Machine". Hacking runs 14:45–17:45, the link is due by 17:45, then a 2-minute live demo with no slides.
Judges ask: does it work, is it matchday, is the tech used well, is it creative? The tiebreak is the best use of Modal's serverless GPUs and Sandboxes. There are also bonus prizes for Langfuse (best traced agent) and ClickHouse (best use).

Source plan: `HANDOVER_MODAL_TABLE2.md`. Research notes: `research/`. Nothing is cut. Everything is ranked, and the builders work from the top down.
**Waiting on:** the organisers' Notion page, which says what data we get. It may change the data rows (see the Data branch below).

---

## What the product is (one line)
A live second screen for fans. A real match plays through the pipeline. The Moment Machine spots each key moment, freezes it, draws it on the pitch in real metres, and explains the tactics and fatigue in a pundit's voice, with numbers you can tap to check. Then you take over as manager, and Modal GPUs play out thousands of futures to show what your change would do.

## Hero moment (build the demo around this)
1. A judge drags a defender back 3 m, or makes a substitution.
2. The Modal GPU fans out 10,000 rollouts in about 2 seconds, and the dashboard shows the containers running.
3. The pitch-control map changes colour, and the pundit says "that closes the gap; chance of conceding in the next 10 seconds drops from X% to Y%".
4. The judge taps "Why?" and sees the SQL, the numbers, the verifier's tick and the Langfuse trace.

---

## Roast fixes (each answers a weakness a judge would attack)
| Weakness | Fix built into the features below |
|---|---|
| Too big for a solo 3-hour build | A ranked list, an end-to-end thin slice by 16:00, and hard cuts at 16:30 and 17:15 |
| "Live" is only a replay | The judge acts as manager (simulator mode), and the clock runs at real speed. Say it's a replay, honestly |
| The GPU does nothing on pre-tracked data | Pitch control for every frame and Monte Carlo what-ifs run on the GPU, fanned out with `.map()`. Optional live CV on a clip |
| The danger % has no model | Use established models (pitch control, xT). Show them against a ball-only baseline, or don't show a % at all |
| The fatigue claim is thin | Load measured against the player's own first 15 minutes, with a confidence band. Never use the word "injury" |
| A 2D board looks like every dashboard | Broadcast and matchday-programme design, an auto-freeze cinematic, a voice, and drawings that land on the spoken word |
| The demo depends on luck | Curated moment list plus "Next moment" and "Jump to" controls |
| Sponsors glued together | Each sponsor has one visible job (table at the bottom) |
| ClickHouse used only as storage | The metrics are computed in SQL (window functions, materialized views, refreshable views). The verifier queries it live |
| Demo failure risk | Warm Modal containers, a cached replay, captions always on, a backup recording by 17:15 |

---

## MUST HAVE (in build order; done by 16:30)
| # | Feature | Owner | Done when |
|---|---|---|---|
| M1 | **Data into ClickHouse.** Metrica Game 1 (or the organisers' data) loaded into `frames` and `events`, converted to metres (105 × 68) | Claude | Row counts match, and positions fall inside 0–105 and 0–68 |
| M2 | **Metrics computed in SQL.** Speed, high-speed running (> 5.5 m/s, shown on screen) per player per minute, line height, biggest back-line gap, rest-defence count | Claude | One query returns live team shape for any frame in under 100 ms |
| M3 | **Replay feed.** The match clock advances at real speed (1×, 4× and 16×, plus scrub). The API serves `/state?t=` | Claude | The frontend polls or streams it and the players move smoothly |
| M4 | **Broadcast-quality 2D pitch.** Players as team-coloured discs with numbers, ball trail, smooth 25 fps interpolation | Astra | Looks like TV graphics, not a chart |
| M5 | **Moment detector and auto-freeze.** At least 2 insights: (1) rest defence when possession is lost, (4) a back-line gap plus a run in behind. Curated moment list plus a "Next moment" button | Claude + Astra | The match freezes itself on a real moment and the drawings appear |
| M6 | **On-pitch drawings.** Rings, gap links labelled in metres, run arrows, the offside line, zones, "3 v 2" badges | Astra | Every drawing is placed by player ID, from the draw-script |
| M7 | **Claude pundit with verifier.** A numbered scene list goes in, a JSON draw-script comes out. The verifier checks that every ID exists and recomputes every number from ClickHouse. Template fallback if it fails | Claude | A test rejects an unknown ID and a wrong number |
| M8 | **Modal GPU model.** Pitch control for each frame, vectorised in torch on an L4, plus Monte Carlo what-if rollouts fanned out with `.map()` | Opus agent | A what-if returns in under 3 s with a mean and a range. Containers are visible on the dashboard |
| M9 | **Drag-a-player what-if** (the hero moment) | Astra + Opus | Drag a player, then the pitch-control map and the "chance of conceding" update |
| M10 | **Langfuse trace for every moment** (feed, SQL query, model, Claude, verifier) and a **"Why this arrow?" drawer**. The drawer reads our own copy in `draw_log` and links to the Langfuse trace | Claude + Astra | Tapping a drawing shows the SQL, the numbers, the verifier's tick and the trace link |
| M11 | **Captions always on.** The pundit's text appears as it would be spoken | Astra | The demo works with the sound off |

## SHOULD HAVE (16:30–17:15, in order)
| # | Feature | Owner |
|---|---|---|
| S1 | **ElevenLabs pundit voice** with timestamps. Drawings fire on the word they belong to, and the audio sets the clock | Claude + Astra |
| S2 | **Modal Sandbox analyst.** Claude writes Python, it runs in a Sandbox with a read-only ClickHouse user, a network allowlist and a timeout, and the answer is drawn. Ask box: "Who was open between the lines?" | Claude |
| S3 | **Fatigue/load card.** High-speed running and sprint count per 5 minutes against the player's own first 15 minutes, a sparkline and a red-zone flag. Full-match data only | Claude + Astra |
| S4 | **Manager mode, substitution.** Swap a tired player for a fresh one, and rest-of-match Monte Carlo on the GPU shows the change in load and pressing | Opus + Astra |
| S5 | **Counter-press 5-second clock** (insight 2) | Claude + Astra |
| S6 | **Live tactics board beside the pitch** that builds as the pundit talks ("ball lost, 2 v 3, gap, shot") | Astra |
| S7 | **Match momentum strip.** A rolling xT and pitch-control timeline, with moments as markers you can click | Astra |
| S8 | **Ghost runs.** A dashed line showing where a defender should have been | Opus |
| S9 | **Deployed live URL** (frontend on Vercel, API on Modal `asgi_app`) and a README | Claude |

## NICE TO HAVE (only once S1–S9 work)
| # | Feature |
|---|---|
| N1 | Live CV on one clip on a Modal GPU (YOLO + ByteTrack + homography) to show the "any camera" path |
| N2 | Line-breaking pass missed (insight 3, packing) and turnover-to-shot transition (insight 5) |
| N3 | Coach scenario search in ClickHouse: "find every moment like this one" (similar shape, ranked by SQL) |
| N4 | Danger % model with an honest ball-only baseline comparison shown |
| N5 | Pundit avatar: a generic badger in 2D, mouth driven by the audio level |
| N6 | Quiz gates: "Tap who should have tracked the runner", plus follow-up chips |
| N7 | Mistral multilingual commentary (English, Spanish, French) |
| N8 | Parallel API enrichment: real public context such as fixture congestion, with sources cited in the drawer |
| N9 | FC 27 Showdown screen capture as a truly live feed (20-minute experiment; EA terms unchecked) |
| N10 | Training or 5-a-side mode: 4-corner tap to calibrate, plus a bib colour |
| N11 | Shareable moment card (PNG plus link) |

---

## UI direction (Astra owns this; it has to look great)
- **Audience is fans, not coaches.** Matchday-programme meets Sky Monday Night Football. Dark navy pitch, chalk-white lines, bold condensed type, one accent colour (Fulham white and black with a single hot accent), confident motion.
- **Screen:** big pitch in the centre, top bar with clock, score and live dot, pundit caption strip below, cards on the right (moment, fatigue, what-if result), and the "Why?" drawer sliding in from the right.
- **Motion:** freeze-frame flash and vignette, drawings that grow on as they're spoken, numbers that count up.
- **Quality bar:** 60 fps on a laptop; works at 1440×900, 1280×720 and on a phone; keyboard shortcuts (Space for play/pause, N for next moment, W for what-if); respects reduced motion.
- **Reference research with the REA MCP** (Devin agents may use `mcp__rea__*`): `capture_web_screenshot` and `inspect_web_page` on fan and broadcast match centres, for example the Premier League match centre, Opta Analyst live, FotMob and BBC Sport live text. Study their layout, type, colour and motion. Take inspiration only; copy no assets or code, and use no club or league branding or logos.
- **Never use** PL broadcast footage, club logos or the Billy and Bella mascots.

## Sponsors: one visible job each
| Sponsor | Its job in the demo |
|---|---|
| **Modal GPU** | Pitch control and 10,000 what-if rollouts, fanned out with `.map()` |
| **Modal Sandbox** | Runs Claude-written analysis code safely |
| **ClickHouse** | Every player-frame, metrics in SQL, verifier queries, moment search |
| **Langfuse** | One trace per moment; powers the "Why?" drawer |
| **Claude** | The pundit: draw-script and analysis code |
| **ElevenLabs** | The pundit's voice |

## Data branch (confirm against the Notion page)
- **No organiser data:** Metrica Game 1, with SkillCorner as the fallback (see `research/DATA_SOURCES.md`).
- **Organisers provide x/y tables in ClickHouse:** use theirs. The rest is the same.
- **Organisers provide events only:** no fake coordinates. A zone board plus Monte Carlo over events, with fatigue from minutes played.
- **Organisers provide video:** add N1 to Must have.

## Agent lanes (Devin)
| Lane | Agent | Folder | Starts from |
|---|---|---|---|
| UI | `gpt-6-3-astra-high` | `web/` | Mock `state.json` and `moment.json` contracts written by Claude first |
| GPU models | `claude-opus-5-5-high` | `gpu/` | `frames` schema plus sample parquet |
| Data, pundit, verifier, Langfuse, integration | Claude Code (here) | `api/`, `agent/` | — |

## Clock
| Time | Milestone |
|---|---|
| 15:00 | Data in ClickHouse; contracts and briefs written; agents launched |
| 16:00 | Thin slice works end to end: replay, pitch, freeze, drawings, Claude |
| 16:30 | **Hard cut 1:** all Must haves work, otherwise stop the extras |
| 17:15 | **Hard cut 2:** feature freeze; record the backup demo |
| 17:30 | Rehearsed twice; README; push |
| 17:45 | Submit the link |
