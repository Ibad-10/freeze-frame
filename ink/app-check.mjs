// Read-only look at the ink inside the real app (web's mount): kick off, jump to a moment, screenshot.
import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
try {
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage()
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  await page.goto('http://localhost:5173/app?source=mock', { waitUntil: 'load' })
  await page.waitForTimeout(2500)
  const gate = page.getByRole('button', { name: /kick off|watch|start/i }).first()
  if (await gate.count()) await gate.click().catch(() => {})
  await page.waitForTimeout(1500)
  await page.keyboard.press('n')
  const seen = []
  for (let i = 0; i < 8; i++) {
    await page.waitForTimeout(1000)
    seen.push(await page.evaluate(() => ({ layer: document.querySelectorAll('.ink-root').length, marks: document.querySelectorAll('.ink-mark[data-ink]').length, kinds: [...document.querySelectorAll('.ink-mark[data-ink]')].map(e => e.dataset.ink).join(',') })))
    if (i === 4) await page.screenshot({ path: 'shots/app-1440x900-moment.png' })
  }
  console.log(JSON.stringify(seen))
  console.log(errors.length ? 'page errors: ' + errors.join(' | ') : 'no page errors')
} finally { await browser.close() }
