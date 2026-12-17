// Screenshots of the ink demo. One headless browser, closed at the end.
import { chromium } from '../web/node_modules/playwright/index.mjs'
const base = process.env.INK_URL ?? 'http://localhost:5173/src/ink/demo.html?ink=demo'
const only = process.argv[2]
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
const errors = []
try {
  for (const [name, w, h, touch] of [['1440x900', 1440, 900, false], ['390x844', 390, 844, true]]) {
    if (only && only !== name) continue
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: touch, isMobile: touch, deviceScaleFactor: touch ? 2 : 1 })
    const page = await ctx.newPage()
    page.on('console', m => { if (m.type() === 'error') errors.push(`${name}: ${m.text()}`) })
    page.on('pageerror', e => errors.push(`${name}: ${e.message}`))
    await page.goto(base, { waitUntil: 'networkidle' })
    await page.waitForTimeout(1500)
    await page.screenshot({ path: `shots/${name}-beat1-mid.png` })
    await page.waitForTimeout(4500)
    await page.screenshot({ path: `shots/${name}-beat1.png` })
    const fps1 = await page.evaluate(() => window.__inkFps)
    await page.locator('[data-act=next]').click()
    await page.waitForTimeout(350)
    await page.screenshot({ path: `shots/${name}-erasing.png` })
    await page.waitForTimeout(6500)
    await page.screenshot({ path: `shots/${name}-beat2.png` })
    await page.locator('[data-act=tilt]').click()
    await page.locator('[data-act=move]').click()
    await page.locator('[data-act=next]').click()
    await page.waitForTimeout(4000)
    await page.screenshot({ path: `shots/${name}-beat3-tilt.png` })
    const fps2 = await page.evaluate(() => window.__inkFps)
    // tap a mark
    const pt = await page.evaluate(() => {
      const el = document.querySelector('.ink-mark[data-ink=ring] .ink-hit')
      if (!el) return null
      const p = el.getPointAtLength(el.getTotalLength() * 0.2), r = el.ownerSVGElement.getBoundingClientRect()
      return [r.left + p.x, r.top + p.y]
    })
    if (pt) { if (touch) await page.touchscreen.tap(pt[0], pt[1]); else await page.mouse.click(pt[0], pt[1]) }
    await page.waitForTimeout(100)
    const picked = await page.locator('.inkd-picked').textContent()
    // pen
    await page.locator('[data-act=move]').click()
    await page.locator('[data-act=pen]').click()
    const cx = w / 2, cy = h * 0.42
    await page.mouse.move(cx - 80, cy)
    await page.mouse.down()
    for (let i = 0; i <= 40; i++) await page.mouse.move(cx - 80 + i * 4, cy + Math.sin(i / 5) * 30)
    await page.mouse.up()
    await page.waitForTimeout(200)
    await page.screenshot({ path: `shots/${name}-pen.png` })
    const strokes = await page.locator('.ink-fan > .ink-mark').count()
    await page.locator('.ink-tools button[aria-label="Clear my drawing"]').click()
    await page.waitForTimeout(300)
    await page.screenshot({ path: `shots/${name}-pen-clear.png` })
    await page.waitForTimeout(700)
    const after = await page.locator('.ink-fan > .ink-mark').count()
    console.log(JSON.stringify({ name, fps1, fps2, picked, strokes, after }))
    await ctx.close()
  }
} finally { await browser.close() }
console.log(errors.length ? 'ERRORS\n' + errors.join('\n') : 'no console errors')
