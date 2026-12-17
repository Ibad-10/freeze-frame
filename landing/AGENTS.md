# Landing page notes

- Code lives in `../web/src/landing/**` and `../web/src/router.tsx`. This folder holds the brief, research, progress log, screenshots and test scripts.
- Typecheck: `cd ../web && npx tsc --noEmit`.
- Browser checks: `node check.mjs` (needs the dev server on 5173; `BASE=...` to point at a built bundle).
- Screenshots: `node shoot.mjs <name> "<scrolls>" "1440x900,390x844"`. Re-capture the hero still with `node capture.mjs` after changing the 3D scene or colours.
- Scroll frame rate per section: `node perf.mjs 1440x900`. Headless Chromium under-reports when the WebGL hero is on screen.
- Scripts import Playwright from `../web/node_modules`. Run one headless browser at a time.
- All landing CSS is scoped under `.lp` or `html.lp-page`, because the app's global stylesheet also loads on `/`.
