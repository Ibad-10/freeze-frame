// Quick look: node peek.mjs <url> <viewport> <name>
import { launch, VIEWPORTS } from './lib.mjs'
const [url, vp = '1440x900', name = 'peek'] = process.argv.slice(2)
const b = await launch()
try {
  const p = await (await b.newContext(VIEWPORTS[vp])).newPage(); const e = []
  p.on('pageerror', x => e.push(x.message)); p.on('requestfailed', r => e.push('failed ' + r.url().slice(0, 100)))
  p.on('response', r => { if (r.status() >= 400) e.push(r.status() + ' ' + r.url().slice(0, 100)) })
  await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 }); await p.waitForTimeout(7000)
  await p.screenshot({ path: `shots/${name}.png` })
  const ko = p.getByRole('button', { name: /kick off/i }); if (await ko.count()) { await ko.first().click(); await p.waitForTimeout(3000); await p.screenshot({ path: `shots/${name}-after-kickoff.png` }) }
  console.log((await p.evaluate(() => document.body.innerText)).replace(/\n+/g, ' | ').slice(0, 900))
  console.log('buttons:', (await p.evaluate(() => [...document.querySelectorAll('button,a,select')].filter(x => x.offsetParent).map(x => (x.getAttribute('aria-label') || x.innerText || '').trim().slice(0, 30)).filter(Boolean))).join(' / '))
  console.log('errors:', e.slice(0, 10))
} finally { await b.close() }
