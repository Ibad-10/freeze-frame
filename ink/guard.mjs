// Checks the 17:00 rules: nothing drawn unless frozen, one fade on Continue, and no replay on a remount.
import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
const state = () => ({
  marks: document.querySelectorAll('.ink-mark[data-ink]').length,
  settled: document.querySelectorAll('.ink-mark[data-ink].ink-settled').length,
  erasing: document.querySelectorAll('.ink-erasing').length,
  fading: document.querySelectorAll('.ink-mark.ink-fading').length,
  drawing: document.getAnimations().filter(a => a.animationName === 'ink-draw' && a.playState === 'running').length,
})
try {
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage()
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  await page.goto('http://localhost:5173/src/ink/demo.html?ink=demo', { waitUntil: 'load' })
  await page.waitForTimeout(6500)
  const out = { drawn: await page.evaluate(state) }
  await page.keyboard.press('m')
  await page.waitForTimeout(120)
  out.afterRemount = await page.evaluate(state)
  await page.screenshot({ path: 'shots/1440x900-after-remount.png' })
  await page.locator('[data-act=continue]').click()
  await page.waitForTimeout(80)
  out.onContinue = await page.evaluate(state)
  await page.waitForTimeout(1200)
  out.livePlay = await page.evaluate(state)
  await page.locator('[data-act=continue]').click()
  await page.waitForTimeout(150)
  out.onFreeze = await page.evaluate(state)
  await page.waitForTimeout(1500)
  out.frozenAgain = await page.evaluate(state)
  for (const [k, v] of Object.entries(out)) console.log(k.padEnd(13), JSON.stringify(v))
  console.log(errors.length ? 'ERRORS ' + errors.join(' | ') : 'no page errors')
} finally { await browser.close() }
