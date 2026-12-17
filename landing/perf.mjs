import { chromium } from '../web/node_modules/playwright/index.mjs'
const sizes = (process.argv[2] || '1440x900').split(',').map(s => s.split('x').map(Number))
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  for (const [width,height] of sizes) {
    const page = await browser.newPage({ viewport:{width,height} })
    await page.goto((process.env.BASE||'http://localhost:5173')+'/',{waitUntil:'load'})
    await page.locator('.lp-chapter').first().waitFor()
    if (process.argv[4]) await page.evaluate(v => { window.__only = v.split(',') }, process.argv[4])
    if (process.argv[3]) await page.addStyleTag({content: process.argv[3]})
    await page.waitForTimeout(6000)
    const r = await page.evaluate(async () => {
      const out = {}
      for (const sel of (window.__only || ['.lp-hero','.lp-manifesto','#track','#moment','#manager','#proof','.lp-finale'])) {
        const el = document.querySelector(sel)
        const top = el.getBoundingClientRect().top + scrollY, travel = Math.max(200, el.offsetHeight - (sel.startsWith('#') ? innerHeight : 0))
        out[sel] = await new Promise(done => {
          const times = []; let last = performance.now(); const t0 = last; const dur = 2500
          function f(now) { times.push(now - last); last = now
            scrollTo({top: top + travel * Math.min(1,(now - t0)/dur), behavior:'instant'})
            if (now - t0 < dur) requestAnimationFrame(f)
            else { times.sort((a,b)=>a-b); done(Math.round(times.length/dur*1000) + 'fps p95 ' + Math.round(times[Math.floor(times.length*.95)]) + 'ms') } }
          requestAnimationFrame(f)
        })
      }
      out.tier = window.__lpTier?.()
      return out
    })
    console.log(width+'x'+height, JSON.stringify(r))
    await page.close()
  }
} finally { await browser.close() }
