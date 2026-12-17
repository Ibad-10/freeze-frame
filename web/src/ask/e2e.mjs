// End-to-end: the real app and API. Tap a player, ask a suggested question, expect a checked answer and ink marks.
// Usage (from web/): node src/ask/e2e.mjs [http://localhost:5173] [#P6] [390x844]
import assert from 'node:assert/strict'
import { mkdirSync } from 'node:fs'
import { chromium } from 'playwright'

const [base = 'http://localhost:5173', id = '#P6', size = '1440x900'] = process.argv.slice(2)
const [width, height] = size.split('x').map(Number)
const phone = width < 700
const out = new URL('../../../ask/shots/', import.meta.url)
mkdirSync(out, { recursive: true })
const shot = name => new URL(`e2e-${size}-${name}.png`, out).pathname.slice(1)
const errors = []
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
try {
  const page = await browser.newPage({ viewport: { width, height }, isMobile: phone, hasTouch: phone })
  page.setDefaultTimeout(20000)
  page.on('pageerror', e => errors.push(e.message))
  await page.goto(`${base}/app`)
  const kick = page.getByRole('button', { name: /Kick off/ })
  await kick.first().waitFor({ timeout: 15000 }).then(() => kick.first().click()).catch(() => {})
  await page.waitForTimeout(2500)
  await page.evaluate(() => (document.activeElement instanceof HTMLElement) && document.activeElement.blur())
  if (!(await page.locator(`[data-player="${id}"] .disc`).count())) await page.keyboard.press('t')
  await page.keyboard.press('Space')
  const disc = page.locator(`[data-player="${id}"] .disc`)
  await disc.waitFor()
  await disc.click({ force: true })
  const chip = page.locator('.ask-chip', { hasText: 'Is he tired?' })
  await chip.waitFor({ timeout: 40000 }).catch(async e => {
    await page.screenshot({ path: shot('fail') })
    console.log('monitor text:', (await page.locator('.monitor').allTextContents()).join(' | ').slice(0, 400))
    throw e
  })
  await page.screenshot({ path: shot('monitor') })
  const t0 = Date.now()
  await chip.click()
  await page.locator('.ask-meta').waitFor({ timeout: 90000 }).catch(async e => {
    await page.screenshot({ path: shot('fail2') })
    console.log('errors:', errors, '\nsheet:', (await page.locator('.ask').allTextContents()).join(' | ').slice(0, 500))
    throw e
  })
  const ms = Date.now() - t0
  await page.waitForTimeout(4500)
  await page.screenshot({ path: shot('answer') })
  const say = await page.locator('.ask-say').getAttribute('aria-label')
  const badge = await page.locator('.ask-meta .ask-badge').first().textContent()
  console.log(`answer in ${ms} ms | ${badge} | ${say}`)
  assert.ok(say && say.length > 5)
  assert.match(badge ?? '', /Numbers checked|Synthetic/)
  assert.deepEqual(errors, [])
  console.log('PASS: player tap -> ask chip -> checked answer')
} finally {
  await browser.close()
}
