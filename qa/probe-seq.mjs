// Narrow down a crash by running short action sequences. Usage: APP_URL=... node probe-seq.mjs drag,video player,video ask,video
import { BASE, VIEWPORTS, launch } from './lib.mjs'
const browser = await launch()
const acts = {
  async drag(page) {
    const b = await page.locator('[data-player="#P4"]').boundingBox()
    await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x - b.width * 2, b.y, { steps: 8 }); await page.mouse.up()
    await page.getByText(/conceding/i).first().waitFor({ timeout: 15000 }); await page.waitForTimeout(1500)
  },
  async player(page) { await page.getByRole('button', { name: /^player$/i }).click(); await page.waitForTimeout(2500) },
  async ask(page) { await page.getByRole('button', { name: /^ask$/i }).click(); const box = page.locator('input, textarea').first(); await box.fill('Who was open between the lines?'); await box.press('Enter'); await page.waitForTimeout(1500) },
  async askwait(page) { await page.waitForTimeout(12000) },
  async video(page) { await page.getByRole('button', { name: /^video$/i }).click(); await page.waitForTimeout(4000) },
  async moment(page) { await page.getByRole('button', { name: /^moment$/i }).click(); await page.waitForTimeout(1500) },
}
try {
  for (const seq of process.argv.slice(2)) {
    const ctx = await browser.newContext(VIEWPORTS['1440x900']); const page = await ctx.newPage(); page.setDefaultTimeout(10000)
    const errs = []; page.on('pageerror', e => errs.push(e.message))
    await page.goto(BASE + '/app'); await page.locator('[data-player]').first().waitFor({ timeout: 20000 })
    const ko = page.getByRole('button', { name: /kick off/i }); if (await ko.count()) await ko.click()
    await page.waitForTimeout(1500); await page.keyboard.press('n'); await page.getByRole('button', { name: /^continue$/i }).first().waitFor({ timeout: 20000 }); await page.waitForTimeout(1500)
    const done = []
    for (const a of seq.split(',')) { try { await acts[a](page); done.push(a) } catch (e) { done.push(a + '!' + e.message.split('\n')[0].slice(0, 60)) } if (errs.length) break }
    const len = (await page.evaluate(() => document.body.innerText)).length
    await page.screenshot({ path: `shots/probe-seq-${seq.replace(/,/g, '-')}.png` })
    console.log(`${seq}: did ${done.join(' > ')} | bodyText ${len} | errors ${JSON.stringify(errs)}`)
    await ctx.close()
  }
} finally { await browser.close() }
