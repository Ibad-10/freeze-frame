// Frame cost of the ink layer with every player moving (worst case: all marks re-projected each frame).
// The dev server is shared, so a reload from someone else's edit can interrupt a run: each case retries.
import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
const measure = () => new Promise(done => {
  const gaps = []; let last = performance.now(), n = 0
  const loop = t => {
    gaps.push(t - last); last = t
    if (++n < 180) return requestAnimationFrame(loop)
    gaps.shift(); gaps.sort((a, b) => a - b)
    done({
      fps: Math.round(1000 / (gaps.reduce((a, b) => a + b, 0) / gaps.length)), p95_frame_ms: +gaps[Math.floor(gaps.length * 0.95)].toFixed(1),
      ink_ms: document.querySelector('.ink-root')?.dataset.inkMs, marks: document.querySelectorAll('.ink-mark[data-ink]').length,
    })
  }
  requestAnimationFrame(loop)
})
try {
  for (const [w, h] of [[1440, 900], [390, 844]]) {
    const page = await (await browser.newContext({ viewport: { width: w, height: h } })).newPage()
    for (const beat of [0, 1]) {
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          await page.goto(`http://localhost:5173/src/ink/demo.html?ink=demo&move=1&tilt=1&beat=${beat}`, { waitUntil: 'load' })
          await page.waitForTimeout(7000)
          console.log(JSON.stringify({ size: `${w}x${h}`, beat: beat + 1, ...(await page.evaluate(measure)) }))
          break
        } catch (e) { if (attempt === 2) console.log(`failed ${w}x${h} beat ${beat + 1}: ${String(e.message).split('\n')[0]}`) }
      }
    }
    await page.context().close()
  }
} finally { await browser.close() }
