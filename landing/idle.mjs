import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  const page = await browser.newPage({ viewport:{width:1440,height:900} })
  await page.goto('http://localhost:5173/',{waitUntil:'load'})
  await page.locator('.lp-chapter').first().waitFor()
  await page.waitForTimeout(4000)
  const fps = () => page.evaluate(()=>new Promise(r=>{ let n=0; const t0=performance.now(); function f(){ n++; if(performance.now()-t0<1500) requestAnimationFrame(f); else r(Math.round(n/1.5)) } requestAnimationFrame(f) }))
  for (const sel of ['.lp-hero','#track','#moment','#manager','#proof','.lp-stack','.lp-finale','.lp-footer']) {
    await page.evaluate(s => { const el=document.querySelector(s); scrollTo({top: el.getBoundingClientRect().top+scrollY + (s.startsWith('#')? (el.offsetHeight-innerHeight)*.5 : 0), behavior:'instant'}) }, sel)
    await page.waitForTimeout(500)
    console.log(sel, 'idle fps', await fps())
  }
} finally { await browser.close() }
