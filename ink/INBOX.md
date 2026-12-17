# Messages (newest first)

## 17:00 Ibad: ink must NOT run during live play (it keeps erasing and redrawing). Make InkLayer render nothing unless `frozen === true`. On freeze, draw beats in order, and on Continue, fade out once. Guard against remounts restarting the animation: key the marks by moment_id + beat index and never replay a mark that's already drawn.

## 16:50 HERO DEMO (Ibad): hear the voice and see the ink drawn ON THE VIDEO. This is the judge moment; build it next
Flow in the Video view:
1. The real clip plays (`public/video/sample_overlay.mp4`, or the SoccerTrack clip when it lands) with tracking rings.
2. At a video moment (from `/api/moments?source=video`, or the cached `moments_video_2e57b9_0.json` in api), **the video pauses on the frame**. Letterbox bars and a slow 1.05x zoom, then the Gaffer speaks (ElevenLabs `audio_url`).
3. The **ink layer draws on the video frame**, using `toScreen` = the metres→pixel homography from `video.json` (or the px/py of the tracked players directly). Rings round players, the defensive line through them, a gap bracket with metres, and an arrow for the run. Each mark fires on its spoken word, and the eraser wipes between beats.
4. Tap a ring on the video to open the Player Monitor for that track.
5. "Continue" resumes the video.
**Audio:** the "Kick off, with commentary" gate unlocks the audio (16:27 message). Never autoplay muted silently. Show the voice bar.
web: the video player, pause and resume, and wiring. ink: projection over the video and the marks. api: make sure the video moments have beats with `audio_url`, `word_times` and `at_word` draws whose `refs` are video track ids.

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
