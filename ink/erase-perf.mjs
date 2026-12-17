// Frame rate while the eraser wipes a full beat (6 marks) and the next beat starts drawing.
import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
try {
  for (const [w, h] of [[1440, 900], [390, 844]]) {
    const page = await (await browser.newContext({ viewport: { width: w, height: h } })).newPage()
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        await page.goto('http://localhost:5173/src/ink/demo.html?ink=demo', { waitUntil: 'load' })
        await page.waitForTimeout(6500)
        const r = await page.evaluate(() => new Promise(done => {
          document.querySelector('[data-act=next]').click()
          const gaps = []; let last = performance.now(), start = last, peak = 0
          const loop = t => {
            gaps.push(t - last); last = t
            peak = Math.max(peak, document.querySelectorAll('.ink-erasing').length)
            if (t - start < 1200) return requestAnimationFrame(loop)
            gaps.shift(); gaps.sort((a, b) => a - b)
            done({ fps: Math.round(1000 / (gaps.reduce((a, b) => a + b, 0) / gaps.length)), worst_frame_ms: +gaps[gaps.length - 1].toFixed(1), erasing_at_once: peak })
          }
          requestAnimationFrame(loop)
        }))
        console.log(JSON.stringify({ size: `${w}x${h}`, ...r }))
        break
      } catch (e) { if (attempt === 2) console.log(`failed ${w}x${h}: ${String(e.message).split('\n')[0]}`) }
    }
    await page.context().close()
  }
} finally { await browser.close() }
