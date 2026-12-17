// Screenshots of the ask demo harness. Usage (from web/): node src/ask/shot.mjs http://localhost:5199 "#P16" 1015.7
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'

const [base = 'http://localhost:5199', id = '#P16', t = '1015.7', chip = 'Is he tired?'] = process.argv.slice(2)
const out = new URL('../../../ask/shots/', import.meta.url)
mkdirSync(out, { recursive: true })
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
try {
  for (const [name, viewport, mobile] of [['desktop', { width: 1440, height: 900 }, false], ['phone', { width: 390, height: 844 }, true]]) {
    const page = await browser.newPage({ viewport, isMobile: mobile, hasTouch: mobile })
    page.on('console', m => { if (m.type() === 'error') console.log(name, 'console error:', m.text()) })
    await page.goto(`${base}/src/ask/demo.html?id=${encodeURIComponent(id)}&t=${t}`)
    await page.waitForSelector('.ask-chip')
    await page.screenshot({ path: new URL(`ask-${name}-idle.png`, out).pathname.slice(1) })
    const t0 = Date.now()
    await page.getByRole('listitem').filter({ hasText: chip }).click()
    await page.waitForTimeout(1500)
    await page.screenshot({ path: new URL(`ask-${name}-working.png`, out).pathname.slice(1) })
    await page.waitForSelector('.ask-meta', { timeout: 90000 })
    console.log(name, 'answer after', Date.now() - t0, 'ms')
    await page.waitForTimeout(6000)
    const det = page.locator('.ask-numbers summary')
    if (await det.count()) await det.click()
    await page.screenshot({ path: new URL(`ask-${name}-answer.png`, out).pathname.slice(1), fullPage: !mobile })
    console.log(name, 'say:', await page.locator('.ask-say').getAttribute('aria-label'))
    console.log(name, 'marks:', (await page.getByTestId('marks').textContent())?.slice(0, 300).replace(/\s+/g, ' '))
    await page.close()
  }
} finally {
  await browser.close()
}
