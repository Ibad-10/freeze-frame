// Reproduce the Video tab crash and capture the stack. Usage: APP_URL=... node probe-video.mjs [freeze]
import { BASE, VIEWPORTS, launch } from './lib.mjs'
const browser = await launch()
try {
  const page = await (await browser.newContext(VIEWPORTS['1440x900'])).newPage()
  const errs = []
  page.on('pageerror', e => errs.push(e.stack?.split('\n').slice(0, 6).join('\n')))
  await page.goto(BASE + '/app'); await page.locator('[data-player]').first().waitFor({ timeout: 20000 })
  const ko = page.getByRole('button', { name: /kick off/i }); if (await ko.count()) await ko.click()
  await page.waitForTimeout(2000)
  if (process.argv[2] === 'freeze') { await page.keyboard.press('n'); await page.getByRole('button', { name: /^continue$/i }).first().waitFor({ timeout: 20000 }) }
  await page.getByRole('button', { name: /^ask$/i }).click(); const box = page.locator('input, textarea').first(); await box.fill('Who was open between the lines?'); await box.press('Enter'); const t0 = Date.now(); page.on('response', r => { if (r.url().includes('/api/ask')) r.text().then(b => console.log('ask response after', Date.now() - t0, 'ms', r.status(), b.slice(0, 300))).catch(() => {}) }); await page.waitForTimeout(25000)
  await page.waitForTimeout(4000)
  await page.screenshot({ path: 'shots/probe-ask.png' })
  console.log('videos', await page.locator('video').count(), 'bodyText', (await page.evaluate(() => document.body.innerText)).length)
  console.log(errs.join('\n---\n') || 'no page errors')
} finally { await browser.close() }
