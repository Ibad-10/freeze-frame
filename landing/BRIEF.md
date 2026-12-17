# Brief: premium landing page and sign-in (owner: landing agent)

The app lives in `../web/` (Vite + React + TS), and the app agent owns it at the route `/app`. You add a **world-class landing page at `/`**, plus an optional sign-in. The judges get 2 minutes, so the landing page must look like a top product launch and get them into the app in one click.

## Files you own
- `../web/src/landing/**` (create it).
- `../web/src/router.tsx` (create it): a tiny router, `/` → Landing and `/app` → the existing app. Use `react-router-dom` or a 20-line pathname switch.
- In `../web/src/main.tsx`, change only the one line that renders the root so it renders the router. Tell the app agent in `../web/INBOX.md` that you did, with the exact line.
- No other files in `../web/src`.

## Research first (10 minutes, then build)
Use `mcp__rea__capture_web_screenshot` / `inspect_web_page` and web fetch on the best launch pages: apple.com product pages, linear.app, stripe.com, vercel.com, raycast.com, arc.net, f1.com live timing, and nike.com campaign pages. Write `../landing/RESEARCH.md` with 10 concrete moves you'll use (scroll storytelling, type scale, motion, the hero device). Take inspiration only; copy no assets.

## Page (dark, premium, football matchday)
1. **Hero:** a giant condensed headline ("Insight at the speed of the match." or better), a one-line sub ("Live models on Modal GPUs read every frame, freeze the moment that matters, and explain it while the game is still on."), a primary "Enter the live match" button → `/app` and a secondary "Watch a moment". Behind it, a **live animated pitch scene**: three.js broadcast-angle pitch with players moving from `/mock/frames.json`, slow camera drift, depth of field. Subtle grain.
2. **Scroll story in 3–4 sticky sections**, each animating as you scroll:
   1. "Every frame, tracked": video → players → metres, with the 10 Modal GPU fan-out visualised as tiles lighting up.
   2. "The moment, frozen": a freeze with a gap link drawing itself and the caption typing out.
   3. "You're the manager": drag a defender, and a heat map shifts with "chance of conceding 31% → 12%" counting down.
   4. "Every line is proven": the Why card with SQL, a verifier tick and a Langfuse trace.
3. **Stack strip:** Modal GPUs · Modal Sandboxes · ClickHouse · Langfuse · ElevenLabs, as plain text wordmarks, no logos.
4. **Footer:** data credits ("Video: SoccerTrack v2 (Scott et al.), CC BY 4.0 · Events: StatsBomb open data · Tracking: Metrica sample data"), plus "Built at Cottage Clásico '26".
- All numbers on the landing page must be labelled "example" unless they come from `/mock` data marked real. Never invent claims.
- Motion uses `motion` (framer) or CSS scroll timelines. 60 fps, reduced motion respected, and it must work at 390×844 (stack the sections, and the 3D drops to a still image if the GPU is weak).

## Sign-in (optional, last, only if the page is done by 16:50)
- Clerk (`@clerk/clerk-react`) with a "Sign in to save your moments" button that is **never required** to use `/app`. Read `VITE_CLERK_PUBLISHABLE_KEY` from the environment. If it's missing, hide the button. Don't create any accounts or keys yourself.
- Skip Supabase.

## Rules
- Read `../RULES_FOR_AGENTS.md`. Run `npx tsc --noEmit` in `../web` before each delivery. Take screenshots at 1440×900 and 390×844 into `../landing/shots/`, look at them critically and improve.
- **Times:** hero by 16:35, the full scroll story by 17:00, polish until 17:15.
