import { chromium } from '../web/node_modules/playwright/index.mjs'
const [name='hero', scrolls='0', sizes='1440x900,390x844', path='/'] = process.argv.slice(2)
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  for (const size of sizes.split(',')) {
    const [width,height] = size.split('x').map(Number)
    const page = await browser.newPage({ viewport:{width,height}, deviceScaleFactor: width<700?2:1, hasTouch: width<700, isMobile: width<700 })
    const errors=[]
    page.on('pageerror', e=>errors.push(e.message))
    page.on('console', m=>{ if(m.type()==='error') errors.push(m.text()) })
    await page.goto('http://localhost:5173'+path,{waitUntil:'load'})
    await page.waitForTimeout(3500)
    for (const s of scrolls.split(',')) {
      const y = await page.evaluate(v=>{ const [sel,frac]=v.split('@'); if(!frac){ scrollTo({top:+v,behavior:'instant'}); return scrollY }
        const el=document.querySelector(sel); const top=el.getBoundingClientRect().top+scrollY; const y=top+(el.offsetHeight-innerHeight)*(+frac); scrollTo({top:y,behavior:'instant'}); return Math.round(y) }, s)
      await page.waitForTimeout(700)
      await page.screenshot({path:`shots/${name}-${width}-${s.replace(/[^a-z0-9.]/gi,'_')}.jpg`,type:'jpeg',quality:72})
    }
    const fps = await page.evaluate(()=>new Promise(r=>{ let n=0; const t0=performance.now(); function f(){ n++; if(performance.now()-t0<1000) requestAnimationFrame(f); else r(n) } requestAnimationFrame(f) }))
    console.log(size,'fps',fps,'errors',JSON.stringify(errors.slice(0,5)))
    await page.close()
  }
} finally { await browser.close() }
