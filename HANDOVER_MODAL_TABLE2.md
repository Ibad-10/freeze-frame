# HANDOVER — Table 2, Modal: THE MOMENT MACHINE
**Event:** kickoff(): hack, demo, play FC27 · Fulham's Craven Cottage · Thu 17 Dec 2026 · https://luma.com/clickh-gqb5
**Builder:** Ibad Ullah Zuberi (solo) · **Compiled:** 14:21–14:35 GMT, from today's research files in this folder.
**Audience:** Claude Code / Devin / any coding AI, or Ibad himself. Read top to bottom, then build from §6.

> **Build name used in this doc: "Moment Machine: Live Telestrator"** (merge of the *AI Telestrator* and *GHOST*). No final product name was decided today. Pick one at 14:45 or keep this working name.

---

## 0. Rules for the AI Builder (read first, non-negotiable)

1. **Build everything fresh.** Zero reused code, components or files from Ibad's old repos or projects (including `Sahid-m/alfrd` / Quicky, Red Room, Poka, Trail, Canary, Quicky etc.). Old work and open-source repos are **inspiration and reference only**. You may use **third-party open-source libraries as installed dependencies** (e.g. supervision, konva), respecting their licences, but don't paste code from past projects.
2. **Git commit authorship.** Before the first commit, in the new repo:
   ```bash
   git config user.name "Ibad Ullah Zuberi"
   git config user.email "99681549+Ibad-10@users.noreply.github.com"
   ```
   Never commit as "Cursor Agent" or any tool identity. **No `Co-Authored-By:` trailers** in commit messages. Check with `git log --format='%an <%ae> | %cn <%ce>'`.
3. **Never invent numbers or claims.** Every metre, second, percentage or count shown or spoken in the demo must be computed from real data in ClickHouse (or a real model output) and be re-checkable. If something is estimated, show "±" or say "approximate". Never claim medical injury prediction; say "fatigue / load / red-zone risk".
4. **Never leak secrets or promo codes.** Keys live only in `.env` (git-ignored) or Modal Secrets. Never print them, never commit them, never put the Table 2 Modal promo code anywhere in the repo, README, screenshots or demo. `.env.example` has variable names only, values blank.
5. **Always verify against real data.** Test against SoccerTrack v2 ground truth (positions, IDs) where possible. Don't demo on synthetic data unless labelled "synthetic" on screen.
6. **Live demo beats slides.** No slides are allowed at judging. Keep a recorded backup of the working demo from 17:15.
7. **Respect the cut points in §6.** At 16:30 and 17:15 drop anything not working. Feature freeze at 17:15.
8. **Say it's a replay.** Fulham play away at Leeds on Sat 19 Dec, so no real Fulham game is live today. The "live feed" is a real match replayed in real time through the pipeline. Say so honestly.

---

## 0.5 Data-Source Decision Gate (OPEN — confirm at 14:45 before coding!)

**Do NOT hardcode assumptions about the input data format until Ibad confirms what the organisers provide at 14:20–14:45.** Inspect whatever dataset/credentials ClickHouse or Modal hand out first, then pick the matching branch below:

| What is provided at 14:45 | Branch to build | What changes vs. §4 | What stays 100% identical |
|---|---|---|---|
| **Branch A: Video clips** (provided by organisers, OR nothing provided → use [SoccerTrack v2](https://huggingface.co/datasets/atomscott/soccertrack-v2)) | **Full Video Telestrator + GHOST** | Build §4 as written: `<video>` + pitch-flat HTML5 Canvas overlay + Modal GPU CV on 1 clip + SoccerTrack v2 tracking streamed into ClickHouse. | Modal GPUs + Sandboxes, ClickHouse, Langfuse "Why?" drawer, Claude draw-by-ID + verifier, voiced Ibad/badger pundit, drag what-if. |
| **Branch B: ClickHouse SQL tables or JSON with `(x, y)` player/ball tracking (NO video)** | **2D Broadcast Tactics Board + GHOST** | **Skip video/CV entirely.** Read directly from the provided ClickHouse tables (replayed live by timestamp) and render a sleek broadcast-style **2D pitch canvas** (Konva) instead of `<video>`. | Auto-freeze at peak danger, ghost runs, drag-a-defender what-if on canvas, Modal GPU parallel sims + Modal Sandbox code runner, voiced pundit, Langfuse trace. |
| **Branch C: ClickHouse SQL tables with match events/stats ONLY (NO `x/y` player coordinates — e.g. shots, passes, sprints, subs)** | **Live Moment Simulator + Zone Board (Bench Oracle / Red Line)** | **Never fake player coordinates.** Render a 2D zone/pitch board + live player fatigue/load cards. Use **Modal GPUs** for 10,000-future Monte Carlo / rest-of-match simulations per sub/tactical tweak, and **Modal Sandboxes** for Claude-generated Python analysis over the ClickHouse tables. | Live replay feed, auto-freeze on swing moments, voiced Ibad/badger pundit explaining why, interactive "what-if sub/tactic" simulator, ClickHouse + Langfuse "Why?" drawer. |
| **Branch D: Hybrid or custom live feed / API** | **Inspect schema first (5 min)** | Map the available fields to the closest branch above (A, B, or C) and tell Ibad in 3 bullets before writing app code. | Keep the 5 winning pillars: **Modal GPUs + Modal Sandboxes + ClickHouse + Langfuse + voiced interactive demo**. |

> **Rule for the AI builder:** If the organisers provide an official ClickHouse database or match dataset, **prefer using their real tables/data over external open data** (judges love seeing their own dataset used well), while keeping SoccerTrack v2 / SkillCorner / Metrica as clean backups if no data is provided.

### Verified Open-Source Datasets & Parallel API Web Enrichment (Ready Immediately)
If the organisers do **not** provide match video/tracking data (or if you want extra real-world context on top of their tables), Ibad has **Parallel API** (`PARALLEL_API_KEY`) plus these verified open-source datasets:
- **[SoccerTrack v2](https://huggingface.co/datasets/atomscott/soccertrack-v2) (CC BY 4.0):** 10 real matches (934 min) of fixed wide-angle club-style video + per-frame player `(x, y)` pitch positions, shirt numbers, ball events, and camera calibration. **Best primary fallback for Branch A (video + tracking).**
- **[SkillCorner Open Data](https://github.com/SkillCorner/opendata):** 10 A-League matches with high-frequency player tracking, season physical/fitness stats, and 3D body poses for 2 matches. **Best fallback for full-match fatigue/sprint load.**
- **[Metrica Sports Sample Data](https://github.com/metrica-sports/sample-data):** 3 real anonymised matches with synced tracking + events (shots, passes).
- **[StatsBomb Open Data](https://github.com/hudl/open-data):** Rich event-level data (passes, shots, pressures, freeze frames) — great fallback for Branch C.
- **Parallel API (`PARALLEL_API_KEY`, Ibad has access):** Use Parallel for live web search & structured extraction to enrich any player, club, or match moment with **real-time public context** — e.g., recent fixture congestion (minutes played in last 14 days for fatigue/injury-risk context), published injury history, recent tactical news, manager quotes, or public team stats. *(Note: use Parallel for public stats/news/context enrichment — do NOT scrape copyrighted broadcast video streams, and always cite source URLs in the Langfuse trace / "Why?" drawer.)*

---

## 1. TL;DR & One-Line Pitch

**One-line pitch:**
> "Monday Night Football, live and automatic: as the match unfolds, our pundit freezes the key moment, draws it on the grass in real metres, explains the tactics and fatigue with numbers you can click to verify, and lets you drag a player to see the what-if, all on Modal GPUs and Sandboxes."

**TL;DR**
- **Table:** Table 2, Modal, *The Moment Machine*: "Build live models on Modal that explain fatigue, injury risk and tactics as the game unfolds, as a simulator or a live feed."
- **What we build:** a **live replay feed** of real club-camera match video (SoccerTrack v2, CC BY 4.0). Modal GPUs detect, track and map players to pitch metres. Everything streams into **ClickHouse**. Models compute **danger %, ghost runs, tactical insights (rest defence, counter-press, gaps…) and fatigue/load** as the match plays. **Claude** turns the moment into a **grounded drawing script** (draw-by-ID only), verified by code, and executed in a **Modal Sandbox** when it writes its own analysis code. A **voiced presenter (Ibad or a generic badger)** speaks, drawings land on the exact word, and any drawing can be tapped for **"Why this arrow?"** from its **Langfuse** trace.
- **Why it can win:** it's visibly "live" and "matchday", it runs real models on Modal GPUs (not just an LLM wrapper), Sandboxes hit Modal's tiebreaker wish, ClickHouse and Langfuse are core (both bonus prizes), and every claim is checkable.
- **MVP (must ship by 17:15):** replay feed + video with pitch-flat rings/links/arrows + auto-freeze at the key moment + 2–3 coach insights drawn + Claude draw-script + verifier + pundit voice + "Why?" drawer + Langfuse traces + ClickHouse queries visible.
- **Stretch:** drag what-if, Modal Sandbox code execution, GHOST ghost-runs and danger model, fatigue panel, side tactics board, quiz gates, multilingual.

---

## 2. Table 2 Challenge Brief, Rules, Tiebreaker & Bonus Prizes

**Table 2 — Challenge 2 of 6 (Modal): THE MOMENT MACHINE**
- **Brief (verbatim):** *"Match insight usually arrives after the moment has passed. Build live models on Modal that explain fatigue, injury risk and tactics as the game unfolds, as a simulator or a live feed."*
- **Build on:** Modal, for live models on serverless GPUs.
- **Judging (verbatim):** *"does it work, is it matchday, is the tech used well, is it creative? Modal's wish breaks a tie."*
  - General criteria from Luma: *"Does it work (a live demo beats slides)? Is it matchday? Is the tech used well? Is it creative?"*
- **Modal's Wish (tiebreaker, verbatim):** *"The best use of Modal's serverless GPUs and Sandboxes."*
- **Prize:** PS5 for the winner + $300 Modal credits per builder. Ibad has his **$300 Modal credit card at Table 2**, plus **$100 Modal credits in workspace `ibad-10`** (email from Modal, 16 Dec 11:15 GMT: "An additional $100 credits have been added to your workspace ibad-10"). Some of the $100 may already be used; check the dashboard.
- **Mentors at Table 2:** **Filip** and **Imane**. Ask them early about Sandboxes, GPU choice and any provided data.
- **Rules:** **solo builds only**. Seated by 1st/2nd choice at check-in.

**Schedule (GMT)**
| Time | What |
|---|---|
| 14:00 | Arrivals |
| 14:20 | Welcome and partner intros |
| **14:45–17:45** | **Hacking (3 hours)**, solo |
| **17:45** | Submit **one link** (repo or live URL) via the Luma email form. Judges come to your table |
| 17:45 → | Judging: **2-minute live demo at your table, no slides** |
| 18:30 | Hack winners |
| 18:45 | Showdown draw |
| 19:00 | Food & FC 27 Showdown |

**Bonus prizes judged at every table:** **Best traced agent (Langfuse)** and **Best use of ClickHouse**.

**Logistics (13 Dec research):** entry via Riverside reception at Fulham Pier, towards the Constance Restaurant; nearest Tube Putney Bridge; photo ID matching the registered name.

---

## 3. Every Decision Made Today (D1–D16)

Legend: **[IBAD]** = Ibad said or chose it · **[PROPOSED]** = recommended in research, not confirmed by Ibad in what I can see · **[EVENT]** = fixed by the organisers · **[STANDING]** = Ibad's standing rule from earlier.
*Note: I could not read the chat after ~13:30, so decisions relayed by the parent at 14:21 are marked **[RELAYED]**. If any relayed item is wrong, Ibad's latest word wins.*

| # | Decision | Status |
|---|---|---|
| D1 | **Table 2, Modal: The Moment Machine** is the table. (Earlier plan: 1st Modal, 2nd Anthropic, backup Mistral.) | [IBAD]/[RELAYED] seated |
| D2 | **Solo build.** | [EVENT] |
| D3 | **Live-feed / simulator framing**, NOT a post-match upload tool. The demo replays a real match in real time as a "live feed". | [RELAYED] (matches the brief) |
| D4 | **Core concept = merged AI Telestrator + GHOST.** Face: live video + pitch-flat drawings + voiced presenter (Ibad or a generic badger). Brain: GHOST danger %, ghost runs, what-if, fatigue maths. | [IBAD] pitched the telestrator with himself/mascot as pundit; merge was [PROPOSED] in the blueprint ("better as the FACE of GHOST") and [RELAYED] as decided |
| D5 | **Club tactical footage only. Exclude fan-uploaded phone clips.** Removes copyright and shaky-camera problems; always Tier 1 (measured, metres). | [RELAYED] |
| D6 | **Training / 5-a-side handling:** auto-detect 11v11 vs small-sided; 5-second 4-corner tap + optional 3rd bib colour for non-standard pitches. | [RELAYED] (stretch feature) |
| D7 | **Modal Serverless GPUs** for live CV tracking + parallel simulations, **and Modal Sandboxes** running Claude-generated Python tactical/what-if code safely against ClickHouse. Hits Modal's Wish tiebreaker. | [RELAYED]; Sandbox idea is new vs the research files |
| D8 | **Fatigue / injury-risk framing:** acute workload / red-zone fatigue risk, **from full-match tracking only**; never from a single 10-second clip; **never claim medical injury prediction**. | [PROPOSED] in research; [RELAYED] as decided |
| D9 | **ClickHouse + Langfuse wired in** for both bonus prizes. AI steps traced; user-facing "why the AI did that". | [IBAD] asked for both awards |
| D10 | **Grounding / anti-hallucination:** draw-by-ID only (`#P7`, `#G3`); code re-checks every metre/second from ClickHouse before speaking; Langfuse logs every span and powers the "Why this arrow?" drawer. | [PROPOSED]; [RELAYED] as decided |
| D11 | **Inspiration only from `Sahid-m/alfrd` (Quicky).** Build everything fresh, zero reused code. | [STANDING] + Ibad asked about borrowing from it |
| D12 | **Commit authorship:** `"Ibad Ullah Zuberi" <99681549+Ibad-10@users.noreply.github.com>`, never Cursor Agent, no co-author trailers. | [STANDING] |
| D13 | **Available keys/credits:** Modal ($300 card + $100 workspace `ibad-10`), Anthropic API, Mistral API, ElevenLabs (`ELEVENLABS_API_KEY`). | [IBAD] |
| D14 | **Footage rights:** no Premier League broadcast footage without a licence. Demo on SoccerTrack v2 (CC BY 4.0; credit the authors) or footage we film ourselves. | [PROPOSED] in blueprint |
| D15 | **Danger model must beat a ball-only baseline** (SoccerMap found player positions added no gain over ball-only for its shot model). Show the comparison honestly or don't show a danger %. | [PROPOSED] |
| D16 | **Pick the winning idea first; build must-haves first, extras if time allows.** Don't let 3 hours shrink the idea, but keep an MVP cut. | [STANDING] |

**Other earlier positions that still apply:**
- Software-first; hardware only if genuinely great.
- Ibad wants wild, broad ideas, but for THIS build the concept is already chosen (D4).
- Ideas may borrow from existing products only with a clear twist (see §7 differentiators).
- Mistral is optional: useful for multilingual narration (stretch).

---

## 4. Full Architecture & Verified Stack

### 4.1 Pipeline
```
SoccerTrack v2 video (club panoramic, CC BY 4.0)
   │  replayed at real-time speed = "live feed"   (or dataset ground-truth tracking streamed per frame)
   ▼
[Modal GPU function]  detect players/ball/GK/ref (YOLO via roboflow/sports weights)
   → track IDs (supervision ByteTrack) → team split (SigLIP + UMAP + KMeans)
   → pitch keypoints → homography → (x, y) metres, speed per player per frame
   │  (FAST PATH: stream SoccerTrack v2's ground-truth pitch coordinates as the live feed,
   │   and run the GPU vision on a clip to prove the CV pipeline works)
   ▼
[ClickHouse]  frames · homography · tactics   (+ events, moments, draw_log)
   → materialised views: per-player speed/HSR per minute, line height, max gap, rest-defence counts
   ▼
[Models on Modal]  tactical insight detectors (top 6, §5) · danger % · ghost runs · fatigue/load (full match)
   ▼
[Claude analyst]  gets a numbered scene list (#P7, #G3, #L1…) → returns JSON draw-script
   │  optional: Claude writes Python analysis code → runs in [Modal Sandbox] → result rows
   ▼
[Verifier]  every #id exists? every number recomputed from ClickHouse within tolerance? schema valid?
   → on fail: re-prompt once, else drop the claim
   ▼
[Frontend]  <video> + canvas/Konva overlay, pitch-flat drawings · side 2D tactics board (fallback if no video)
   → ElevenLabs Flash with timestamps → voiced presenter (Ibad / generic badger), mouth by audio level
   → "Why this arrow?" drawer reads the Langfuse trace
[Langfuse]  one trace per moment: cv.* → ch.* → model.* → claude.* → sandbox.* → verifier → tts
```

### 4.2 Stack (verified repos/docs with licences; from OPEN_SOURCE_AND_ANGLES.md)
| Layer | Choice | Notes |
|---|---|---|
| GPU compute | **Modal** serverless GPUs | https://modal.com/docs/examples · WebRTC YOLO example https://modal.com/docs/examples/webrtc_yolo |
| Safe code exec | **Modal Sandboxes** | Tiebreaker target. Claude-written Python runs isolated, read-only ClickHouse user, timeout |
| Detection | roboflow/sports (MIT repo; YOLO weights AGPL, fine for hackathon) | https://github.com/roboflow/sports · RF-DETR (Apache-2.0) later: https://github.com/roboflow/rf-detr |
| Tracking / glue | supervision (MIT) ByteTrack | https://github.com/roboflow/supervision |
| Calibration | PnLCalib (GPL-style) or 4-corner tap + OpenCV homography | https://github.com/mguti97/PnLCalib · guide https://blog.roboflow.com/camera-calibration-sports-computer-vision/ |
| Data loader | kloppy (BSD-3) | https://github.com/PySport/kloppy |
| Analytics libs | databallpy (MIT), floodlight (MIT, metabolic power), unravelsports (MPL-2.0, pressing intensity) | https://github.com/Alek050/databallpy · https://github.com/floodlight-sports/floodlight · https://github.com/UnravelSports/unravelsports |
| Store | **ClickHouse** (Cloud or local `clickhouse` binary) | SQL over every frame |
| Analyst | **Claude** (Anthropic API), JSON via tool use | Grounded draw-script |
| Voice | **ElevenLabs Flash** + with-timestamps | https://elevenlabs.io/docs/eleven-api/best-practices/latency-optimization · https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps |
| Frontend | HTML5 `<canvas>` / Konva (MIT) over `<video>`, `requestVideoFrameCallback` | https://github.com/konvajs/konva · PixiJS optional https://github.com/pixijs/pixijs |
| Avatar | 2D SVG/sprite, mouth by Web Audio level; Rive optional | https://github.com/rive-app/rive-wasm |
| Tracing | **Langfuse** | span tree in §4.7 |
| Optional TTS translation | Mistral | https://docs.mistral.ai/capabilities/audio/ |

**Demo data**
- **Primary: SoccerTrack v2.** 10 university matches, fixed panoramic cameras, frame-level pitch coordinates, shirt numbers, persistent IDs, ball action events, per-match calibration. CC BY 4.0. https://huggingface.co/datasets/atomscott/soccertrack-v2 · https://github.com/AtomScott/SoccerTrack-v2
- **Full-match tracking without video (fatigue):** SkillCorner open data (MIT, 10 matches) https://github.com/SkillCorner/opendata · Metrica sample (3 games, no licence file) https://github.com/metrica-sports/sample-data
- StatsBomb/Hudl open events: research use only https://github.com/hudl/open-data
- **Presenter:** Fulham's mascots Billy and Bella are club IP (https://www.fulhamfc.com/news/2025/october/06/introducing-bella-the-badger/), so use **Ibad's own voice** or a **generic badger-style** character.

### 4.3 Proposed repo layout
```
moment-machine/
├── README.md                  # what it is, how to run, data credits (SoccerTrack v2 CC BY 4.0), "replay as live feed" note
├── .env.example               # variable NAMES only, values blank
├── .gitignore                 # .env, data/, *.mp4, __pycache__, node_modules
├── docker-compose.yml         # optional local ClickHouse
├── data/                      # (git-ignored) raw SoccerTrack v2 / SkillCorner files
├── scripts/
│   ├── download_data.py       # fetch SoccerTrack v2 sample half + calibration
│   ├── init_clickhouse.sql    # DDL (§4.4)
│   └── load_tracking.py       # load ground-truth tracking/events into ClickHouse
├── modal_app/
│   ├── app.py                 # modal.App, images, secrets
│   ├── vision.py              # GPU: detect → track → teams → homography → rows (live/clip mode)
│   ├── replay.py              # streams frames into ClickHouse at real-time speed (the "live feed")
│   ├── models.py              # danger %, ghost runs, fatigue/load, parallel sims (.map)
│   ├── sandbox_runner.py      # Modal Sandbox: executes Claude-written Python safely
│   └── api.py                 # web endpoints: /state, /moment, /ask, /whatif, /why/{trace_id}
├── analysis/
│   ├── geometry.py            # distances, lines, gaps, offside line, lanes, hull
│   ├── insights.py            # top-6 coach insights (§5) → moment objects with #ids
│   ├── scene.py               # builds the numbered scene list for Claude
│   └── fatigue.py             # HSR / sprint decline vs own baseline, red-zone flag
├── agent/
│   ├── claude_analyst.py      # prompts + tool use → draw-script JSON
│   ├── schema.py              # draw-script schema (§4.5)
│   ├── verifier.py            # draw-by-ID + number re-check rules (§4.6)
│   ├── fallback_marker.py     # if a sentence names a player/role without a tag, match it (fresh code)
│   └── tracing.py             # Langfuse spans (§4.7)
├── tts/
│   └── voice.py               # ElevenLabs with-timestamps → audio + char timings → beat schedule
├── web/
│   ├── index.html             # video + overlay + side board + presenter + Why drawer
│   ├── src/overlay.ts         # pitch-flat rings/links/arrows/zones, projected with H⁻¹
│   ├── src/board.ts           # 2D top-down tactics board (also fallback when no video)
│   ├── src/presenter.ts       # avatar + audio clock → fire drawings on words
│   ├── src/whatif.ts          # drag a ring on frozen frame → /whatif → redraw
│   └── src/why.ts             # "Why this arrow?" drawer
└── tests/
    ├── test_verifier.py       # rejects unknown ids and wrong numbers
    └── test_insights.py       # insights on known frames vs ground truth
```

### 4.4 ClickHouse DDL (copy-paste; extend freely)
```sql
CREATE TABLE IF NOT EXISTS frames (
  match_id String, half UInt8, frame UInt32, t Float32,          -- t = seconds from half start
  track_id UInt16, shirt UInt8, team LowCardinality(String),     -- team: home | away | ref | ball
  role LowCardinality(String),                                   -- GK, CB, LB, CM, ST... if known
  x Float32, y Float32,                                          -- pitch metres
  px Float32, py Float32,                                        -- image pixels
  vx Float32, vy Float32, speed Float32,                         -- m/s
  conf Float32, source LowCardinality(String)                    -- gt | cv
) ENGINE = MergeTree ORDER BY (match_id, half, frame, track_id);

CREATE TABLE IF NOT EXISTS homography (
  match_id String, half UInt8, frame UInt32,
  H Array(Float32),                                              -- 9 values, pitch metres → pixels
  keypoints_used UInt8, reproj_err Float32
) ENGINE = MergeTree ORDER BY (match_id, half, frame);

CREATE TABLE IF NOT EXISTS tactics (
  match_id String, half UInt8, frame UInt32, team LowCardinality(String),
  line_height Float32, line_gap_max Float32, compactness Float32, width Float32, depth Float32,
  ball_x Float32, ball_y Float32, possession LowCardinality(String),
  rest_defenders UInt8, rest_attackers UInt8, danger Float32
) ENGINE = MergeTree ORDER BY (match_id, half, frame, team);

CREATE TABLE IF NOT EXISTS events (
  match_id String, half UInt8, frame UInt32, t Float32,
  type LowCardinality(String), team LowCardinality(String), track_id UInt16, x Float32, y Float32
) ENGINE = MergeTree ORDER BY (match_id, half, frame);

-- moments the live detector flags (auto-freeze points)
CREATE TABLE IF NOT EXISTS moments (
  moment_id String, match_id String, half UInt8, frame UInt32,
  kind LowCardinality(String),        -- rest_defence | counterpress | line_break | gap_run | transition | fatigue
  score Float32, summary String, refs Array(String), created_at DateTime DEFAULT now()
) ENGINE = MergeTree ORDER BY (match_id, frame);

-- every drawing shown, with its trace, for the "Why?" drawer
CREATE TABLE IF NOT EXISTS draw_log (
  moment_id String, beat UInt16, draw_type LowCardinality(String), refs Array(String),
  claimed_value Nullable(Float32), checked_value Nullable(Float32), verified UInt8, trace_id String
) ENGINE = MergeTree ORDER BY (moment_id, beat);

-- per-player per-minute load (fatigue panel, full match only)
CREATE MATERIALIZED VIEW IF NOT EXISTS player_minute_load
ENGINE = SummingMergeTree ORDER BY (match_id, track_id, minute) AS
SELECT match_id, track_id, toUInt16(floor(t / 60)) AS minute,
       sum(speed) AS speed_sum, count() AS n,
       sumIf(speed, speed > 5.5) AS hsr_speed_sum     -- 5.5 m/s ≈ 19.8 km/h; threshold is a choice, show it
FROM frames WHERE team IN ('home','away') GROUP BY match_id, track_id, minute;
```
*Speed thresholds for HSR/sprints vary between providers; pick one, state it in the UI. Don't present it as "the" standard.*

### 4.5 Claude draw-script contract
**Input to Claude:** the moment + a **numbered scene list** built from ClickHouse, e.g.
```
#P4  home CB  x=34.1 y=22.0 speed=3.1
#P5  home LB  x=35.0 y=33.4 speed=4.0
#G3  gap #P4–#P5 = 11.4 m
#L1  home back line height = 34.6 m
#B   ball x=61.2 y=30.1
#P9  away ST x=36.2 y=27.7 speed=7.4
```
Prompt rule: "Refer to objects only by #id from the scene list. Never invent ids or numbers."

**Output (JSON, via tool use / structured output):**
```json
{
  "moment_id": "m_0212",
  "freeze_at_frame": 212,
  "beats": [
    { "beat": 1, "say": "Watch the gap between four and five.",
      "draw": [ { "type": "link", "refs": ["#P4", "#P5"], "label": "11.4 m",
                  "claim": { "metric": "distance", "refs": ["#P4", "#P5"], "value": 11.4, "unit": "m" } } ] },
    { "beat": 2, "say": "Their nine attacks it.",
      "draw": [ { "type": "run_arrow", "refs": ["#P9"], "from_frame": 212, "to_frame": 240, "dashed": true } ] },
    { "beat": 3, "say": "If five steps across three metres, the lane shuts.",
      "draw": [ { "type": "what_if", "refs": ["#P5"], "move_m": { "dx": 0, "dy": -3 }, "result_ref": "whatif_1" } ] }
  ],
  "chips": ["What if he'd stayed?", "Show the counter-press"]
}
```
**Draw types:** `ring`, `spotlight`, `link` (distance between two players), `run_arrow`, `pass_arrow`, `ghost_run` (dashed predicted run), `zone`, `line` (offside/back line), `countdown` (5-second counter-press clock), `badge` (`3 v 2`, `+4`), `what_if`.

### 4.6 Draw-by-ID verifier rules (code, before anything is spoken)
1. **Schema valid** (fail loudly, log to Langfuse; never silently drop).
2. **Every `refs` entry exists** in the scene list / ClickHouse for that frame. Unknown id → reject the beat.
3. **Every `claim.value` is recomputed** from ClickHouse. Accept if |claimed − computed| ≤ tolerance (suggest 0.3 m or 0.2 s; state it). Else replace with computed value or drop the sentence.
4. **Fatigue/load claims** only if the match has full-match tracking up to that minute; else the verifier removes them.
5. **No injury language** ("injury", "will get hurt") → rewrite to "load / fatigue risk".
6. **Max 2 drawings per beat**, old drawings fade.
7. After one failed re-prompt, fall back to a **template sentence** built only from computed numbers.

### 4.7 Langfuse span tree (one trace per moment)
```
moment.analyze  (trace, tags: match_id, frame, kind)
├── feed.replay            rows streamed, fps
├── cv.detect              (GPU) detections, ms
├── cv.track               ids, id-switches
├── cv.homography          keypoints_used, reproj_err
├── ch.insert / ch.query   SQL text, rows, ms
├── model.insights         which insight fired, score
├── model.danger           prob, baseline comparison
├── model.fatigue          player, decline %, window
├── claude.plan            prompt, tool calls, tokens
│   └── sandbox.run        (optional) code hash, exit code, output rows, ms
├── verifier               pass/fail per beat, reason, corrected values
├── tts                    voice, chars, ms
└── ui.why_opened          user tapped "Why this arrow?" (feedback score optional)
```
The **"Why this arrow?"** drawer shows, for that beat: the refs, the SQL, the computed numbers, model score, verifier result and Claude's short reason.

### 4.8 Modal contracts (signatures to implement)
```python
import modal
app = modal.App("moment-machine")

@app.function(gpu="L4", timeout=600, secrets=[modal.Secret.from_name("moment-machine")])
def process_clip(video_path: str, start_s: float, end_s: float) -> list[dict]:
    """GPU: detect → track → teams → homography.
    Returns rows: {match_id, half, frame, t, track_id, team, x, y, px, py, speed, conf, source:'cv'}
    plus per-frame H. Use .map() over chunks for parallel processing."""

@app.function(timeout=120)
def replay_feed(match_id: str, half: int, speed: float = 1.0) -> None:
    """Streams frames (ground truth or CV) into ClickHouse at real-time speed = the 'live feed'."""

@app.function(timeout=60)
def detect_moments(match_id: str, upto_frame: int) -> list[dict]:
    """Runs the top-6 insight detectors on frames so far; writes to moments."""

@app.function(timeout=60)
def simulate_whatif(match_id: str, frame: int, moves: list[dict], n: int = 2000) -> dict:
    """Parallel simulations (.map or vectorised) of the consequence of moving players:
    lane open/closed, offside line shift, gap, danger %. Returns means + ranges."""

@app.function(timeout=60)
def run_in_sandbox(code: str, match_id: str, frame: int) -> dict:
    """Creates a Modal Sandbox, runs Claude-written Python with a READ-ONLY ClickHouse user,
    CPU/memory limits, network restricted, hard timeout (e.g. 20 s). Returns stdout/JSON + logs.
    Only allow code that reads data; verifier checks outputs before display."""
```
*Check the current Modal Sandbox API in the docs with the Table 2 mentors; exact method names may differ from this sketch.*

### 4.9 `.env.example` (names only)
```bash
ANTHROPIC_API_KEY=
MISTRAL_API_KEY=
ELEVENLABS_API_KEY=
PARALLEL_API_KEY=
ELEVENLABS_VOICE_ID=
MODAL_TOKEN_ID=
MODAL_TOKEN_SECRET=
CLICKHOUSE_HOST=
CLICKHOUSE_PORT=
CLICKHOUSE_USER=
CLICKHOUSE_PASSWORD=
CLICKHOUSE_DATABASE=
CLICKHOUSE_READONLY_USER=
CLICKHOUSE_READONLY_PASSWORD=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=
HF_TOKEN=
```

### 4.10 Frontend behaviour
- Overlay syncs to video frames via `requestVideoFrameCallback`.
- Draw in **pitch metres**, project with that frame's H⁻¹ so shapes lie flat on the grass and follow pans.
- Visuals: perspective ellipse rings at feet, dashed run arrows, links labelled in metres, shaded zones, spotlight dimmer, freeze via `video.pause()`.
- **Audio is the clock:** drawings fire on the word, using ElevenLabs character timestamps; gate on audio start.
- **2D board fallback:** if video or homography fails, show the top-down board built from the same ClickHouse rows.
- What-if: on a frozen frame, drag a ring; convert to metres; call `/whatif`; redraw lane, offside line, danger %. Never re-render pixels of players.

---


## 5. Top 6 Coach-Grade Insights + Full-Pitch Role Metrics + alfrd UX Patterns

### 5.1 Why these (sources)
- Half-time analysts bring "tactical video clips linked to the game strategy, statistics showing success or weakness, individual clips for specific players" in ~15 minutes: https://www.hudl.com/blog/use-video-to-boost-halftime-adjustments-and-maximize-intermission
- Opta: fast breaks per game (2.4), fast-break shots (2.1) and goals (0.3) at their highest this season; only 8 of 22 teams with 60%+ possession won: https://theanalyst.com/articles/premier-league-2026-27-five-trends
- Opta via TFA: 27.5% of PL goals in 2025/26 came from set pieces: https://totalfootballanalysis.com/set-piece-analysis/premier-league-set-pieces

**Glossary:** *Rest defence* = players left behind the ball while attacking, to stop counters. *Counter-press* = hunting the ball right after losing it. *Packing* = opponents a pass bypasses. *Overload* = more of your players than theirs in an area (3v2). *HSR* = high-speed running. *Homography* = mapping camera pixels to pitch metres. *Half-space* = channel between wing and centre.

### 5.2 TOP 6 to bake in
| # | Insight | Why a coach cares | From (x, y) + ball? | Telestrator visual |
|---|---|---|---|---|
| 1 | **Rest defence at ball loss** | Stops counters. Bundesliga study (Forcher et al. 2023): avg **3.70 rest defenders vs 2.01 attackers** at ball loss; winning the ball back quickly mattered most. https://thefalse9.com/2026/11/rest-defence-explained.html | ✓ count own players behind the ball vs opposing attackers ahead of it at the loss frame | Freeze at loss; rest defenders blue, free attackers red; "3 v 2" badge |
| 2 | **Counter-press 5-second clock** | "Five seconds is often used as a cut-off" (StatsBomb). https://statsbomb.com/articles/soccer/how-statsbomb-data-helps-measure-counter-pressing/ | ✓ players within ~5 m of the new ball carrier within 5 s; regained? | Countdown ring 5→0; converging arrows |
| 3 | **Line-breaking option missed (packing)** | Breaking lines = progression. https://the-footballanalyst.com/packing-rate-football-statistics-explained/ | ✓ opponents between start/end x of the pass; receivers between opponent lines with open lane | Band between lines; open player glows; dashed "should have played" arrow; "+4" badge |
| 4 | **Back-line gap + run-in-behind timing** | Where through-balls go | ✓ adjacent defender distances; offside line = second-last defender x | Links in metres (red over threshold); offside line; "onside by X m" |
| 5 | **Turnover-to-shot transition** | Fast breaks at a high (Opta) | ✓ loss and shot frames (events or ball state); overload counts; recovery speeds | Timeline "won 0:00 → shot 0:08"; "3 v 2" bubble; slowest recovering defender ringed |
| 6 | **Load & sub card (full match only)** | Second-half HSR decline is documented. https://www.sciencedirect.com/science/article/abs/pii/S1440244012001223 · https://onlinelibrary.wiley.com/doi/10.1111/sms.14508 | ✓ speed per 5 min vs own early-match baseline; pressing intensity over time | Player card with falling sparkline; "red-zone load" flag |

Bonus 7th: **set-piece marking map** (zonal vs man, screens, second balls) if a corner clip is available.

Other insights researched (stretch): half-space occupation, final-third entry zones, off-ball run types (SkillCorner lists 10: https://skillcorner.com/articles/game-intelligence-off-ball-run-types), switch-of-play speed, shot angle/blockers, build-up under pressure, pressing traps/triggers, block compactness/line height, weak-side vulnerability, cover shadow, recovery time between sprints.

### 5.3 Full-pitch role metrics (computable from positions + ball)
| Role | Metrics | Visual |
|---|---|---|
| **Attackers** | Off-ball run timing vs offside line; passing lane open; shooting lane/blockers; simple xG; space created by decoy runs; pressing trigger | Offside line + dashed run; green/red lane; shot cone with blocker rings; vacated zone shaded |
| **Midfielders** | Line-breaking options; passing triangles; progressive carry; cover shadow; pressing trap; counter-press recovery | Bands between lines; triangle edges; carry arrow with metres; dark cone; trap box; timer |
| **Defenders** | Line height; CB–CB / CB–FB gaps; block compactness (convex hull); tracking runners; 1v1 closing speed; body orientation (needs pose, approximate) | Line band with metres; links in metres; hull polygon; tether turning red |
| **Goalkeepers** | Starting position / sweeper distance; angle narrowing; off line at shot; sweeper actions | Keeper-to-line band; shot cone with uncovered goal shaded |
| **Whole match** | Fatigue: HSR decline, metabolic power (floodlight); pressing intensity over time (unravelsports); pitch control, dangerous space (databallpy); momentum (rolling xT) | Sparklines, team line charts |

### 5.4 Six UX patterns borrowed from `Sahid-m/alfrd` (Quicky): INSPIRATION ONLY, write fresh
Repo: https://github.com/Sahid-m/alfrd (private; "HeyClicky for accountants", Swift macOS voice app).
1. **Numbered scene list, reference by id only.** The model must use #ids and "never invent ids". → Football: #P7, #G3, #L1.
2. **Audio is the clock.** ElevenLabs character timestamps fire each mark when its word is heard. First sentence ≤ 12 words.
3. **Fallback auto-marking.** If the model forgets a tag, match words (player name, role) to objects and mark anyway.
4. **Side diagram that builds as it talks.** Mini tactics board assembles beside the video: "ball lost → 2 v 3 → gap → shot".
5. **Interaction gates and chips.** "Tap the player who should have tracked the runner" quiz; follow-up chips ("What if he'd stayed?").
6. **Code checks the maths.** Like Quicky's arithmetic verifier: recompute every metre/second before speaking.

**Bugs they hit, to avoid:** malformed JSON schema silently dropped (validate loudly); visuals fired before audio started (gate on audio start); streamed text decoded as Latin-1 garbling £/emoji (use UTF-8); clutter (max 1–2 marks per sentence, ≥3 per answer); demo on mock/synthetic data (use real tracking).

---

## 6. Minute-by-Minute 3-Hour Build Plan (14:45–17:45)

**Strategy:** get a working end-to-end thin slice early (data → ClickHouse → overlay → voice), then deepen. **Fast path:** stream SoccerTrack v2 **ground-truth** tracking as the live feed so the product works even if CV is slow; run the **Modal GPU vision** on a clip in parallel to prove live CV.

### Must-have MVP (ship these, in this order)
1. Data loaded into ClickHouse (`frames`, `homography`, `tactics`).
2. Replay feed advancing in real time + video with synced overlay.
3. Overlay drawings projected onto the pitch (rings, links with metres, arrows).
4. Moment detector + auto-freeze for at least 2 of the top-6 insights (start with #4 gap/run and #1 rest defence).
5. Claude draw-script from numbered scene list + verifier.
6. ElevenLabs pundit voice synced to drawings.
7. Langfuse traces + "Why this arrow?" drawer.
8. Modal GPU used for real work (CV on a clip and/or models), visible in the demo.

### Stretch (only after MVP works, in priority order)
S1 Drag-a-defender what-if · S2 Modal Sandbox running Claude-written analysis code · S3 Danger % / ghost runs (must beat ball-only baseline) · S4 Fatigue/load panel from full-match tracking · S5 Side tactics board · S6 Coach scenario search in ClickHouse · S7 Quiz gates/chips · S8 5-a-side 4-corner tap + bib colour · S9 Mistral multilingual.

### Timeline
| Time | Work | Milestone |
|---|---|---|
| **14:20–14:45** | Setup only (if pre-work allowed; ask): repo + git config (§0), `.env`, Modal auth, download one SoccerTrack v2 half, ClickHouse up, Langfuse keys. Ask mentors: provided feed? Sandbox tips? | Keys + data ready |
| **14:45–15:05** | Create schema; load tracking + events + calibration into ClickHouse; verify row counts and a sanity query (positions in 0–105 / 0–68) | Data queryable |
| **15:05–15:30** | Frontend shell: video + canvas overlay; sync frames; project pitch → pixels with H; draw rings under players and one gap link in metres | **Drawings on the grass** |
| **15:30–15:50** | Replay feed writing/advancing in real time; moment detector for gap+run and rest defence; auto-freeze | **Live moment freezes** |
| **15:50–16:15** | Claude draw-script (numbered scene list, JSON schema) + verifier + fallback template | **Grounded pundit script** |
| **16:15–16:30** | ElevenLabs voice with timestamps; fire drawings on words; simple 2D presenter | End-to-end slice |
| **16:30** | **HARD CUT #1.** If the end-to-end slice isn't working: drop all stretch, fix the slice. If CV isn't working: use ground-truth tracking for the feed and show CV output on one precomputed clip. | |
| **16:30–16:50** | Langfuse spans on every step + "Why this arrow?" drawer; show a ClickHouse query in the drawer | Both bonus prizes covered |
| **16:50–17:05** | Modal GPU: run CV on a clip (or fatigue/danger model); Modal Sandbox for Claude-written analysis (S2) if on track | Modal usage visible |
| **17:05–17:15** | One stretch max (what-if first) | |
| **17:15** | **HARD CUT #2. FEATURE FREEZE.** Only bug fixes, demo polish, record backup video of the working demo | Demo locked path |
| **17:15–17:30** | Polish UI, precompute/warm Modal containers (avoid cold start), rehearse the 2-minute script twice | **Demo 100% locked by 17:30** |
| **17:30–17:45** | Rehearse, write README (credits, how to run), push, prepare the submission link, backup video on the laptop | Submit by 17:45 |

**Drop order if behind:** S9 → S8 → S7 → S6 → S5 → S4 → S3 → S2 → S1 → presenter avatar (keep voice) → reduce to 2 insights.

---

## 7. 2-Minute Live Demo Script + Competitor Differentiators + Judge Q&A

### 7.1 Script (no slides, at the table)
| Time | Action | Say |
|---|---|---|
| 0:00–0:10 | Open the live replay; players ringed on the grass | "Match insight usually arrives after the moment. This is a real match replayed live through our pipeline on Modal." |
| 0:10–0:35 | Feed plays; moment detector flags a ball loss; auto-freeze; rest defenders blue, attackers red, "3 v 2" | Pundit: "Here. They lost it with only two behind the ball." Drawings land on the words. |
| 0:35–0:55 | Next moment: back-line gap link "11.4 m" + run in behind + offside line | "The gap is 11.4 metres, and the runner is onside." |
| 0:55–1:10 | Tap the gap link → **"Why this arrow?"** drawer: refs, SQL, computed 11.4 m, verifier ✓, Langfuse trace | "Every line is measured. Tap any arrow to see the query behind it." |
| 1:10–1:30 | (If built) Drag a defender 3 m → lane closes, danger drops. Or ask: "Who was open between the lines?" → new drawings | "What if he'd stepped across?" |
| 1:30–1:45 | Fatigue/load card (full match) or counter-press 5-second clock | "From 70 minutes of tracking, his high-speed running is down X% vs his own baseline: red-zone load." (use real computed X) |
| 1:45–2:00 | Show Modal dashboard/logs (GPU + Sandbox), ClickHouse tables | "GPUs track and model live, Sandboxes run the analyst's own code safely, ClickHouse holds every frame, Langfuse traces every step." |

Backup: recorded video of the same run, only if live fails.

### 7.2 Competitor differentiators (opened, not judged by title)
| Existing | What it does | Our difference |
|---|---|---|
| **MyGamePlan MGPT** (closest) | On-the-grass telestration (17 Nov 2026); "Ask MGPT and it draws the press…" (3 Dec 2026). Coach SaaS, typed requests. https://www.mygameplan.ai/blog/mgpt-telestration · https://x.com/mygameplanai/status/2128411538012717092 | Live feed that **decides** the moment (models), spoken pundit for fans, every drawing verifiable, what-if with computed consequence |
| **SoccerMap** | Analytics overlays on SoccerTrack v2 video from dataset labels, no CV; player positions gave no gain over ball-only for its shot model. https://github.com/ivan-chongmx/SoccerMap | Automatic pundit + voice + what-if + CV path; **danger model must beat ball-only baseline** |
| **DeepMind TacticAI** | Corners (Nature Comms 2024); open play with Palmeiras Jun 2026, predicts up to 8 s, drag what-if; coach-facing. https://www.nature.com/articles/s41467-024-45965-x · https://thenextweb.com/news/google-deepmind-tacticai-football-palmeiras-predict-plays | Fan/broadcast-style alt-cast, spoken, traced explanations |
| **Chyron PAINT / Viz Libero / PIERO / Sky MNF** | Broadcast telestrators; AI tracks/calibrates, **human draws**. https://chyron.com/paint-9-3-with-ai-replay-and-telestration/ · https://www.vizrt.com/product-updates/viz-libero-overview/ · https://www.rossvideo.com/products/graphics-and-virtual/piero/ | Fully automatic choice + drawing + explanation |
| **SoccerVision, MatchCast** | YOLO + tracking + LLM commentary/subtitles | Drawing grounded in metres + verifier + what-if |
| **PL / Oracle Win Probability, PL Companion** | Stats, win probability, chatbot over history | Live tactical moments drawn on video |
| **Data-Driven Ghosting (2017)** | Where defenders should have been | Ghost runs drawn on real video for fans. https://studios.disneyresearch.com/2017/03/03/data-driven-ghosting-using-deep-imitation-learning/ |

### 7.3 Likely judge Q&A
- **"Is it live?"** It's a real match replayed at real-time speed through the live pipeline; rows stream into ClickHouse as the match plays. A real product would use a club/league tracking feed.
- **"Why Modal?"** GPUs run detection/tracking/calibration and models per chunk in parallel (`.map()`); Sandboxes run Claude-written analysis code in isolation with a read-only DB user and timeouts; endpoints scale without servers.
- **"Why ClickHouse?"** Every player-frame is a row (millions per match); materialised views keep per-minute load and line metrics fresh; scenario search and the verifier query it in milliseconds.
- **"How do you stop made-up tactics?"** Draw-by-ID only; verifier recomputes every number; fallback templates; Langfuse shows the evidence.
- **"Injury risk?"** We show load/fatigue red-zone risk from full-match tracking, not a medical injury prediction.
- **"Can you use Premier League footage?"** Not without a licence. Clubs' own tactical cameras are the target; demo data is SoccerTrack v2 (CC BY 4.0).
- **"Isn't this MGPT?"** MGPT draws what a coach types. Ours picks the moment live, speaks, proves each line and computes what-ifs.
- **"Accuracy?"** Broadcast/CV tracking is approximate; we show calibration confidence and use ground truth where available.

---


## 8. Master Links Directory

### 8.1 Event
- Luma event: https://luma.com/clickh-gqb5
- Mirrors: https://www.anopenroom.com/london/events/kickoff-hack-demo-play-fc27-at-fulhams-craven-cottage-1217 · https://aihackclub.com/hackathon/kickoff-hack-demo-play-fc27-at-fulhams-craven-cottage-2026-12/ · https://www.competehub.dev/en/competitions/lumaevt-ODYLpVRssgsX354 · https://buildin.london/events/kickoff-hack-demo-play-fc27-at-fulham-s-craven-cottage-gsX354
- ClickHouse LinkedIn announcement: https://www.linkedin.com/posts/clickhouseinc_kickoff-hack-demo-play-fc27-at-fulham-activity-7526560371491553280-6N_9
- ClickHouse X: lineup https://x.com/ClickHouseDB/status/2130950659969098187 · "The ClickHouse Challenges" film (#EveryMillisecondCounts) https://x.com/ClickHouseDB/status/2132797214682382721 · https://x.com/ClickHouseDB/status/2133490117717213374
- Other X: https://x.com/megaconfidence/status/2133173866159542466 · https://x.com/forkcastglobal/status/2132906071479968070 · https://x.com/BelvezeJules/status/2130951468522082775
- Paris "Ahead of Time" (ClickHouse x Mistral x Langfuse) pattern, forecast + backtest + human approval + tracing: https://www.anopenroom.com/paris/fr/events/ahead-of-time-un-hackathon-mistral-et-clickhouse-1205 · winners https://x.com/LouenPottier/status/2129923251426009594 · https://x.com/guillaume_vele/status/2129589394159931903 · https://x.com/BuildRunnerFr/status/2130437334059659369
- Langfuse X (unrelated event): https://x.com/langfuse/status/2132506040641917349
- SkillCorner x Zurich hackathon winner "Phasing": https://skillcorner.com/articles/meet-the-winners-of-the-skillcorner-x-zurich-sports-analytics-club-hackathon

### 8.2 Fulham
- ClickHouse principal partner: https://clickhouse.com/blog/clickhouse-announced-principal-partner-sponsor-fulham-fc · https://www.fulhamfc.com/news/2026/july/21/clickhouse-announced/ · https://www.sportcal.com/sponsorship/fulham-name-tech-company-clickhouse-as-new-shirt-sponsor/
- App relaunch: https://www.insideworldfootball.com/2026/10/26/fulham-reconfigure-digital-platforms-into-consolidated-content-and-club-experience/ · https://www.footballbusinessjournal.com/post/fulham-fc-launches-redesigned-website-and-mobile-app-with-new-digital-features · https://apps.apple.com/gb/app/official-fulham-fc-app/id1479884451
- Mascots Billy & Bella: https://www.fulhamfc.com/news/2025/october/06/introducing-bella-the-badger/
- Accessibility: https://www.fulhamfc.com/news/2022/april/17/Introducing-Audio-Descriptive-Commentary/ · https://www.fulhamfc.com/news/2025/november/21/bsl-trial-at-craven-cottage/ · https://www.fulhamfc.com/fans/accessibility/disabled-supporter-information · https://x.com/AlanMarchSport/status/2124880760200933495
- Oracle x Fulham: https://www.oracle.com/news/announcement/fulham-football-club-scores-with-oracle-cloud-2025-07-15/ · https://insidersport.com/2025/07/15/fulham-fc-uses-oracle-tech-to-power-hospitality-transformation/

### 8.3 Premier League and other leagues/sports
- Oracle PL Match Insights: https://www.oracle.com/premier-league/
- Microsoft PL Companion: https://www.premierleague.com/en/news/4345260/what-is-the-premier-league-companion · https://www.intelligenthq.com/microsoft-ecosystem/case-studies/premier-league-companion/ · https://news.microsoft.com/source/emea/features/fantasy-premier-league-companion-gives-managers-a-new-tool-for-success/
- Genius Sports: https://www.sportsbusinessjournal.com/Articles/2024/08/14/premier-league-genius-sports-var/ · https://trainingground.guru/james-young-genius-ai-and-life-after-club-football/ · https://soccer.realgm.com/wiretap/11583/Premier-League-Adopts-Advanced-Skeletal-Tracking-Technology · https://www.geniussports.com/engage/augmentation/ · https://x.com/GeniusSports/status/2122706528775925996
- TacticAI: https://www.nature.com/articles/s41467-024-45965-x · https://thenextweb.com/news/google-deepmind-tacticai-football-palmeiras-predict-plays
- LaLiga Beyond Stats: https://www.laliga.com/en-GB/beyondstats
- Bundesliga Match Facts: https://www.bundesliga.com/de/bundesliga/news/match-facts-amazon-aws-xgoals-pass-profil-speed-alarm-realformation-angriffszonen-17230 · https://aws.amazon.com/sports/bundesliga/most-pressed-player/
- NFL Prime Vision: https://www.aboutamazon.com/news/entertainment/thursday-night-football-amazon-prime-video-ai-features
- F1 Strategy Insight: https://www.sportsbusinessjournal.com/Articles/2026/07/24/f1-aws-add-new-strategy-insight-broadcast-tool
- Wimbledon x IBM: https://newsroom.ibm.com/2026-06-22-wimbledon-and-ibm-introduce-new-ai-powered-fan-experiences-and-modernized-digital-platforms-for-the-championships-2026?asPDF=1
- MLB Gameday 3D: https://www.mlb.com/news/mlb-gameday-3d-guide · NBA Prime 360: https://www.geekwire.com/2026/amazons-nba-coverage-adds-prime-360-ai-replays-that-fly-the-camera-through-the-action/
- Accessibility elsewhere: https://www.cnn.com/world/europe/field-of-vision-blind-sport-stadium-spc · https://www.bbc.co.uk/news/articles/cer39xj4wrro
- Ghosting research: https://studios.disneyresearch.com/2017/03/03/data-driven-ghosting-using-deep-imitation-learning/
- PL trends (Opta): https://theanalyst.com/articles/premier-league-2026-27-five-trends · set pieces: https://totalfootballanalysis.com/set-piece-analysis/premier-league-set-pieces

### 8.4 Competitors / telestrators
- MyGamePlan MGPT: https://www.mygameplan.ai/blog/mgpt-telestration · https://x.com/mygameplanai/status/2128411538012717092
- Chyron PAINT: https://chyron.com/paint-9-3-with-ai-replay-and-telestration/ · comparison https://proplayvision.com/best-football-telestrator.html · Coach Paint https://www.sportsvideo.org/2019/05/03/true-bangkok-united-f-c-chooses-chyronhegos-coach-paint-telestration-tool/
- Viz Libero: https://www.vizrt.com/product-updates/viz-libero-overview/ · https://www.youtube.com/watch?v=7uTLveZ7jMk
- PIERO: https://www.rossvideo.com/products/graphics-and-virtual/piero/
- Sky MNF: https://www.sharp.co.uk/news-events/insights-hub/case-studies/sky-sports · https://www.svgeurope.org/blog/headlines/breaking-the-lines-sky-sports-unveils-mixed-reality-presentation-studio-for-monday-night-football-and-us-open-tennis-coverage/
- Hudl Studio: https://www.hudl.com/products/studio · Metrica PlayBase: https://www.metrica-sports.com/playbase-features · https://www.metrica-sports.com/help-center/playbase-tutorials/automatic-field-tracking
- Once: https://once.sport/once-telestrator/ · KlipDraw: https://www.klipdraw.com/en/pricing.php
- Veo: https://support.veo.com/hc/en-us/articles/48096919751313-Veo-Vision · https://support.veo.com/hc/en-us/articles/27698176364817-Veo-Player-Moments-how-to-track-and-follow-players-in-your-recordings · https://www.veo.com/article/soccer-camera-systems-compared
- Trace / Spiideo / Bepro: https://traceup.com/compare/how-automated-game-analysis-works-for-youth-sports · https://www.spiideo.com/ · https://www.bepro11.com
- Hackathon projects: SoccerVision https://paris.aitinkerers.org/hackathons/h_FwbOwyDjzgU/entries/ht_XaHbga4cZes · MatchCast https://devpost.com/software/match-cast · text-only AI pundits https://devpost.com/software/ai-football-analyst · https://devpost.com/software/pitchiq-5rblm7 · https://devpost.com/software/matchmind-gchudn
- SoccerMap (prior art on SoccerTrack v2): https://github.com/ivan-chongmx/SoccerMap

### 8.5 Datasets
- **SoccerTrack v2** (video + ground truth, CC BY 4.0): https://huggingface.co/datasets/atomscott/soccertrack-v2 · https://github.com/AtomScott/SoccerTrack-v2
- SkillCorner open data (MIT, 10 matches, tracking, physical, pose for 2): https://github.com/SkillCorner/opendata
- Metrica sample (3 games, no licence file): https://github.com/metrica-sports/sample-data
- StatsBomb / Hudl open data (research use only): https://github.com/hudl/open-data · https://github.com/statsbomb/open-data
- Wyscout event dataset (CC BY 4.0 per paper): https://figshare.com/collections/Soccer_match_event_dataset/4415000
- SoccerNet (NDA, copyright): https://www.soccer-net.org/faq
- ClickHouse playground (no football data listed): https://clickhouse.com/docs/get-started/sample-datasets/playground

### 8.6 GitHub repos (licence as verified today)
**Detection / tracking / teams**
- https://github.com/roboflow/sports (MIT repo; YOLO weights AGPL) · soccer example https://github.com/roboflow/sports/blob/main/examples/soccer/README.md
- https://github.com/roboflow/supervision (MIT) · https://github.com/ultralytics/ultralytics (AGPL-3.0) · https://github.com/roboflow/rf-detr (Apache-2.0)
- https://github.com/ifzhang/ByteTrack (MIT) · https://github.com/NirAharon/BoT-SORT (MIT) · https://github.com/mikel-brostrom/boxmot (AGPL-3.0)
- https://github.com/facebookresearch/sam2 (Apache-2.0) · https://github.com/facebookresearch/co-tracker (CC-BY-NC 4.0)
- https://github.com/mkoshkina/jersey-number-pipeline (custom licence, not checked) · https://github.com/AdamSpannbauer/python_video_stab (MIT)
- https://github.com/Smasko7/Football-Vision

**Calibration**
- https://github.com/mguti97/PnLCalib (GPL-style) · https://github.com/mguti97/No-Bells-Just-Whistles (GPL-2.0) · https://github.com/MM4SPA/tvcalib (MIT)
- https://github.com/evs-broadcast/BroadTrack (proprietary agreement) · https://github.com/SoccerNet/sn-calibration (no licence file) · https://github.com/vcg-uvic/sportsfield_release (academic)
- https://github.com/Spiideo/sskit (no licence file) · https://github.com/cemunds/awesome-sports-camera-calibration (CC0) · https://github.com/SoccerNet/sn-gamestate (GPL-3.0) · https://github.com/soccernet/sn-gamestate · https://github.com/orgs/SoccerNet/repositories
- Guide: https://blog.roboflow.com/camera-calibration-sports-computer-vision/

**Analytics**
- https://github.com/PySport/kloppy (BSD-3) · https://github.com/Alek050/databallpy (MIT), docs https://databallpy.readthedocs.io · https://github.com/floodlight-sports/floodlight (MIT) · https://github.com/UnravelSports/unravelsports (MPL-2.0)
- https://github.com/ML-KULeuven/socceraction (MIT) · https://github.com/Friends-of-Tracking-Data-FoTD/LaurieOnTracking (MIT) · https://github.com/Friends-of-Tracking-Data-FoTD/SoccermaticsForPython (MIT) · https://github.com/andrewRowlinson/mplsoccer (MIT)

**Rendering / avatar**
- https://github.com/konvajs/konva (MIT) · https://github.com/pixijs/pixijs (MIT) · https://github.com/rive-app/rive-wasm (MIT) · https://github.com/met4citizen/TalkingHead (MIT) · https://github.com/DanielSWolf/rhubarb-lip-sync (MIT) · https://github.com/wass08/wawa-lipsync (MIT)
- Lip-sync video (stretch, pre-render only): https://github.com/TMElyralab/MuseTalk · https://github.com/KwaiVGI/LivePortrait/issues/35

**ClickHouse**
- https://github.com/ClickHouse/mcp-clickhouse · https://github.com/clickhouse/agent-skills/blob/main/skills/clickhouse-best-practices/rules/agent-query-safety.md · https://clickhouse.com/blog/agenthouse-demo-clickhouse-llm-mcp

**Inspiration only (no code reuse)**
- https://github.com/Sahid-m/alfrd (private)

### 8.7 Sponsor docs
- Modal examples: https://modal.com/docs/examples · WebRTC YOLO: https://modal.com/docs/examples/webrtc_yolo
- ElevenLabs: https://elevenlabs.io/docs/eleven-api/best-practices/latency-optimization · https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
- Mistral audio: https://docs.mistral.ai/capabilities/audio/

### 8.8 Coach insight sources
- Half-time workflow: https://www.hudl.com/blog/use-video-to-boost-halftime-adjustments-and-maximize-intermission · opposition analysis: https://www.hudl.com/blog/workflows-pre-match-opposition-analysis
- Rest defence: https://thefalse9.com/2026/11/rest-defence-explained.html
- Counter-press: https://statsbomb.com/articles/soccer/how-statsbomb-data-helps-measure-counter-pressing/
- Packing: https://the-footballanalyst.com/packing-rate-football-statistics-explained/
- Off-ball runs: https://skillcorner.com/articles/game-intelligence-off-ball-run-types
- Fatigue: https://www.sciencedirect.com/science/article/abs/pii/S1440244012001223 · https://onlinelibrary.wiley.com/doi/10.1111/sms.14508

---

## 9. Unverified / Open Items to Check at 14:20–14:45
1. **Does the organiser provide a match feed or dataset?** Not published as of 13 Dec research. Ask at the partner intros or ask Filip/Imane.
2. **Pre-work rules:** not stated. Ask before setting up anything beyond installs.
3. **Submission:** "one link: repo or live URL via Luma email form" (from the Table 2 card). Confirm the form arrives by email.
4. **SoccerTrack v2 download size/time:** check one half downloads fast enough; otherwise use SkillCorner/Metrica tracking.
5. **Kaggle DFL Shootout clip terms** (roboflow sample clips): not opened. Prefer SoccerTrack v2.
6. **SoccerMap licence:** no licence file. Read only, don't reuse.
7. **Metrica licence and frame rate:** not fully read.
8. **Modal Sandbox API details and GPU availability** on Ibad's account: confirm with mentors; check remaining credits in workspace `ibad-10`.
9. **Judges' names:** not published.
10. **Set-piece 27.5% figure:** via Total Football Analysis citing Opta, not Opta directly.
11. **FC 27 Showdown footage** as a fun extra test: untested, EA terms unchecked.
12. **Speed thresholds** for HSR/sprints: choose and display.
13. **Which decisions are Ibad's vs relayed:** see §3; confirm D5–D7 if unsure.

---

## Appendix: source files in this folder
- `DAY_OF_SPONSORS_AND_TRACKS.md` · `LEAGUE_GAP_AND_BIG_IDEAS.md` · `AI_TELESTRATOR_BLUEPRINT.md` · `OPEN_SOURCE_AND_ANGLES.md` · `COACH_INSIGHTS_AND_ALFRD_PATTERNS.md` · `RESEARCH.md` (13 Dec)

