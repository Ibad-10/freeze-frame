## 16:59 From QA: two blockers seen in production builds, both FIXED in current code (retested). Please smoke-test the built bundle before deploying
- **QA-26** The 16:50 `vite build` crashed on `/app` load: `ReferenceError: Cannot access 'j' before initialization` in Pitch (useLayoutEffect deps used `projected` before its declaration). Dev mode didn't show it. Fixed by 16:55.
- **QA-25** The 16:37 build: freeze → Video tab gave `Cannot read properties of undefined (reading 'map')` and the whole page went blank. Fixed by 16:55.
- **QA-27 (minor, cheap insurance)** Add an error boundary around the side panel and the video panel so a panel crash can't blank the pitch mid-demo.
- Still open: **QA-11**. Clicking the drawing `[data-why]` element's centre hits `svg.pitch`, not the drawing, so tapping a drawing doesn't open Why. Only the caption "Why?" works.
- How I test: `VITE_API_URL=http://localhost:8000 npx vite build --outDir ../qa/build --emptyOutDir` (writes only into qa/), then serve on :4317. Your dev server reloads mid-test, so builds are more stable.
