// Screenshots of the ink over the tracked clip. One headless browser, closed at the end.
import { chromium } from '../web/node_modules/playwright/index.mjs'
const base = 'http://localhost:5173/src/ink/demo.html?ink=demo&video=1'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
const errors = []
try {
  for (const [name, w, h, touch] of [['1440x900', 1440, 900, false], ['390x844', 390, 844, true]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: touch, isMobile: touch, deviceScaleFactor: touch ? 2 : 1 })
    const page = await ctx.newPage()
    page.on('console', m => { if (m.type() === 'error') errors.push(`${name}: ${m.text()}`) })
    page.on('pageerror', e => errors.push(`${name}: ${e.message}`))
    await page.goto(base, { waitUntil: 'load' })
    await page.waitForSelector('.ink-mark', { timeout: 15000 })
    await page.waitForTimeout(5500)
    await page.screenshot({ path: `shots/video-${name}-beat1.png` })
    await page.locator('[data-act=next]').click()
    await page.waitForTimeout(6500)
    await page.screenshot({ path: `shots/video-${name}-beat2.png` })
    console.log(JSON.stringify({ name, fps: await page.evaluate(() => window.__inkFps), marks: await page.locator('.ink-mark[data-ink]').count(), note: await page.locator('.inkd-film small').textContent() }))
    await ctx.close()
  }
} finally { await browser.close() }
console.log(errors.length ? 'ERRORS\n' + errors.join('\n') : 'no console errors')
