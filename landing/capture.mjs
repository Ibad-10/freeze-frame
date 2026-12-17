import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  const page = await browser.newPage({ viewport:{width:1600,height:1000} })
  await page.goto('http://localhost:5173/?capture',{waitUntil:'load'})
  await page.locator('.lp-hero.live').waitFor({timeout:15000})
  await page.waitForTimeout(6500)
  await page.locator('.lp-scene').screenshot({path:'../web/src/landing/hero-still.jpg',type:'jpeg',quality:78})
  console.log('captured')
} finally { await browser.close() }
