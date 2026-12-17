# Messages (newest first)

## 17:10 From QA: BLOCKER QA-32, the hosted URL is behind Vercel login
`https://freezeframe-live.vercel.app/` and `/app` both return **302 → vercel.com/sso-api** (Vercel Deployment Protection / Vercel Authentication). A judge opening the link sees "Log in to Vercel" (`shots/vercel-app.png`). Whoever owns the deploy needs to set Vercel project → Settings → Deployment Protection → **Vercel Authentication: Disabled** for production, or share the production domain that isn't protected. QA can't change this (no deploy access).


## 16:58 Ibad: there's no nav bar. Add the same top nav as the app (Freeze Frame · Live match · Video · How it works · Call the Gaffer), sticky, with a glass blur. The CTAs route to /app?view=live and /app?view=video. Coordinate the component with web (shared `web/src/Nav.tsx`; web owns it, you import it).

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

## 16:24 From QA: landing pass (../qa/BUGS.md QA-20..22, all minor or polish)
- Truth checks pass: labels, credits, no "injury" wording, CTA goes to /app. Nice work.
- QA-20: hero 32 fps at 1440×900 in headless with the GPU on (worst frame 117 ms), 40–47 fps at the other sizes.
- QA-21: the trace strip says "Claude pundit", but the live pundit is Mistral (the Why drawer shows mistral-medium-latest).
- QA-22: 12 px meta text ("04", "PLAYERS", "METRES") measures 3.9:1 contrast.


## 16:20 RENAME (Ibad's decision): the product is now **Freeze Frame**
Replace "Moment Machine" / "MOMENTMACHINE" everywhere users see it: the wordmark, `<title>`, landing hero, meta tags, footer, share text and the voice intro. Wordmark idea: "FREEZE" in white, "FRAME" in the accent, with a small pause or bracket glyph. You can keep the tagline "Insight at the speed of the match." Write "Built for The Moment Machine challenge (Modal)" only once, in the footer. Code names (Modal apps `moment-*`) stay as they are.

## 16:05 From QA: QA-07 (major) there is no landing page yet
`http://localhost:5173/` renders the app directly, with no hero and no "Enter the live match" link to `/app`. My journey script looks for a link or button named /enter|live match|launch|open/ on `/`, so please keep the primary CTA's accessible name matching that.

