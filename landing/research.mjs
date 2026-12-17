import { chromium } from '../web/node_modules/playwright/index.mjs'
const sites = { linear:'https://linear.app', vercel:'https://vercel.com', stripe:'https://stripe.com', raycast:'https://www.raycast.com', apple:'https://www.apple.com/iphone/', arc:'https://arc.net', f1:'https://www.formula1.com', nike:'https://www.nike.com' }
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  for (const [name,url] of Object.entries(sites)) {
    const page = await browser.newPage({ viewport:{width:1440,height:900} })
    try {
      await page.goto(url,{waitUntil:'domcontentloaded',timeout:12000})
      await page.waitForTimeout(2500)
      await page.screenshot({path:`shots/ref/${name}-1.jpg`,type:'jpeg',quality:60})
      const info = await page.evaluate(()=>{
        const h=document.querySelector('h1'); if(!h) return null
        const s=getComputedStyle(h)
        return {text:h.textContent.trim().slice(0,90),size:s.fontSize,weight:s.fontWeight,tracking:s.letterSpacing,lh:s.lineHeight,family:s.fontFamily.slice(0,60),bg:getComputedStyle(document.body).backgroundColor,height:document.documentElement.scrollHeight}
      })
      console.log(name, JSON.stringify(info))
      await page.mouse.wheel(0,1800); await page.waitForTimeout(1200)
      await page.screenshot({path:`shots/ref/${name}-2.jpg`,type:'jpeg',quality:60})
    } catch(e) { console.log(name,'FAILED',String(e).slice(0,120)) }
    await page.close()
  }
} finally { await browser.close() }
