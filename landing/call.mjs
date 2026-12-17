import { chromium } from '../web/node_modules/playwright/index.mjs'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  const page = await browser.newPage({ viewport:{width:1440,height:900} })
  const errors=[]; page.on('pageerror', e=>errors.push(e.message))
  await page.goto('http://localhost:5173/',{waitUntil:'load'})
  await page.getByRole('link',{name:/call the gaffer/i}).click()
  await page.waitForURL(/\/app\?view=live&call=1/)
  await page.waitForTimeout(2500)
  console.log('url', page.url().replace(/^https?:\/\/[^/]+/,''), '| dialogs', await page.getByRole('dialog').count(), '| errors', JSON.stringify(errors.slice(0,3)))
  await page.screenshot({path:'shots/call-from-landing.jpg',type:'jpeg',quality:70})
  await page.goto('http://localhost:5173/',{waitUntil:'load'})
  await page.getByRole('link',{name:'Video',exact:true}).click()
  await page.waitForURL(/\/app\?view=video/)
  await page.waitForTimeout(2500)
  console.log('url', page.url().replace(/^https?:\/\/[^/]+/,''), '| errors', JSON.stringify(errors.slice(0,3)))
  await page.screenshot({path:'shots/video-from-landing.jpg',type:'jpeg',quality:70})
} finally { await browser.close() }
