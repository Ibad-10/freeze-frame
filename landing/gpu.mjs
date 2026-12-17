import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  const page = await browser.newPage({ viewport:{width:1440,height:900} })
  await page.goto('http://localhost:5173/',{waitUntil:'load'})
  await page.locator('.lp-hero.live, .lp-hero.still').first().waitFor({timeout:20000})
  const fps = () => page.evaluate(()=>new Promise(r=>{ let n=0; const t0=performance.now(); function f(){ n++; if(performance.now()-t0<2000) requestAnimationFrame(f); else r(n/2) } requestAnimationFrame(f) }))
  console.log(await page.evaluate(()=>{ const c=document.createElement('canvas'); const gl=c.getContext('webgl2'); const e=gl.getExtension('WEBGL_debug_renderer_info'); return gl.getParameter(e.UNMASKED_RENDERER_WEBGL) }))
  for (let i=0;i<4;i++) { console.log('tier', await page.evaluate(()=>window.__lpTier?.()), 'idle fps', await fps()) }
  await page.addStyleTag({content:'.lp-scene canvas{display:none!important}'})
  console.log('canvas hidden idle fps', await fps())
} finally { await browser.close() }
