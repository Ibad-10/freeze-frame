// Real touch input on the pen: draw two strokes with a finger, rub one out with the eraser, clear the rest.
import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
try {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 })
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  await page.goto('http://localhost:5173/src/ink/demo.html?ink=demo&pen=1&auto=0', { waitUntil: 'load' })
  await page.waitForSelector('.ink-tools')
  const cdp = await ctx.newCDPSession(page)
  const drag = async (pts) => {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: pts[0][0], y: pts[0][1] }] })
    for (const p of pts.slice(1)) await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: p[0], y: p[1] }] })
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
  }
  const wave = (y) => Array.from({ length: 30 }, (_, i) => [90 + i * 7, y + Math.sin(i / 4) * 18])
  const count = () => page.evaluate(() => document.querySelectorAll('.ink-fan > .ink-mark').length - 1)
  await drag(wave(380)); await drag(wave(460))
  const drawn = await count()
  await page.screenshot({ path: 'shots/390x844-touch-pen.png' })
  await page.locator('.ink-tools button[aria-label=Eraser]').tap()
  await drag([[150, 430], [150, 470], [160, 480]])
  const afterRub = await count()
  await page.locator('.ink-tools button[aria-label="Clear my drawing"]').tap()
  await page.waitForTimeout(300)
  await page.screenshot({ path: 'shots/390x844-touch-clear.png' })
  await page.waitForTimeout(700)
  console.log(JSON.stringify({ drawn, afterRub, afterClear: await count(), scrolled: await page.evaluate(() => scrollY), errors }))
} finally { await browser.close() }
