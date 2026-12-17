// Targeted probes for suspected bugs. Usage: node probe.mjs
import { BASE, VIEWPORTS, launch, instrument, stepper, text, save } from './lib.mjs'
const browser = await launch()
try {
  const context = await browser.newContext(VIEWPORTS['1440x900'])
  const page = await context.newPage(); page.setDefaultTimeout(8000)
  const log = instrument(page)
  const { step, steps } = stepper('probe', page)
  const clock = () => page.evaluate(() => document.querySelector('time')?.textContent?.trim() || '')
  const frozen = () => page.getByRole('button', { name: /^continue$/i }).first().waitFor({ timeout: 25000 })
  await step('load real', async () => { await page.goto(BASE + '/app'); await page.locator('[data-player]').first().waitFor({ timeout: 20000 }); await page.waitForTimeout(2000); return `synthetic=${/synthetic/i.test(await text(page))}` })
  await step('speed hammer then watch 8 s', async () => {
    const names = ['1×', '4×', '16×']
    for (let i = 0; i < 20; i++) await page.getByRole('button', { name: names[i % 3], exact: true }).first().click({ timeout: 1000 }).catch(() => {})
    const seq = []
    for (let i = 0; i < 8; i++) { seq.push(await clock()); await page.waitForTimeout(1000) }
    return `last pressed=${await page.evaluate(() => [...document.querySelectorAll('button[aria-pressed=true]')].map(b => b.textContent).join(','))} clocks=${seq.join(' ')}`
  }, { timeout: 30000 })
  await step('freeze (N)', async () => { await page.keyboard.press('n'); await frozen(); await page.waitForTimeout(2500); return `title=${await page.locator('h1').first().innerText()}` }, { timeout: 30000 })
  await step('click ring rim (not centre)', async () => {
    const rings = page.locator('g.drawing.ring circle, g.drawing circle')
    const n = await rings.count(); if (!n) return 'no ring drawing in this moment'
    const b = await rings.first().boundingBox()
    const centreTop = await page.evaluate(([x, y]) => { const e = document.elementFromPoint(x, y); return e?.closest('[data-player]') ? 'player ' + e.closest('[data-player]').getAttribute('data-player') : e?.tagName }, [b.x + b.width / 2, b.y + b.height / 2])
    await page.mouse.click(b.x + b.width / 2, b.y + 2)
    await page.waitForTimeout(1500)
    const open = await page.getByRole('dialog').isVisible().catch(() => false)
    await page.keyboard.press('Escape')
    return `rings=${n} ringBox=${Math.round(b.width)}x${Math.round(b.height)} centre is ${centreTop}; rim click opened dialog=${open}`
  })
  await step('small drag 25 px -> whatif request?', async () => {
    const before = log.counts['/api/whatif'] || 0
    const p = page.locator('[data-player="#P20"], [data-player]').first(); const b = await p.boundingBox()
    await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x + b.width / 2 - 25, b.y + b.height / 2, { steps: 4 }); await page.mouse.up()
    await page.waitForTimeout(9000)
    const t = await text(page)
    return `whatif requests=${(log.counts['/api/whatif'] || 0) - before} result=${/conceding/i.test(t)} ${t.match(/\d+(\.\d+)?% → \d+(\.\d+)?%|\d+(\.\d+)?%\s*\n?→\s*\n?\d+(\.\d+)?%/)?.[0] || ''} ${t.match(/[\d,]+ futures on \d+ Modal GPUs[^\n]*\n?[^\n]*/)?.[0]?.replace(/\n/g, ' ') || ''}`
  }, { timeout: 30000 })
  console.log('counts', JSON.stringify(log.counts)); console.log('bad', log.bad.slice(0, 6)); console.log('slow', log.slow)
  save('probe', { steps, log })
} finally { await browser.close() }
