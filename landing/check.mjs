import assert from 'node:assert/strict'
import { chromium, devices } from '../web/node_modules/playwright/index.mjs'
const base = process.env.BASE || 'http://localhost:5173'
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist'] })
try {
  const page = await browser.newPage({ viewport:{width:1440,height:900} })
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  page.setDefaultTimeout(8000)
  await page.goto(base + '/')
  assert.match(await page.title(), /Freeze Frame/)
  await page.locator('.lp-hero.live').waitFor({timeout:15000})
  const cta = page.getByRole('link', {name:/enter the live match/i}).first()
  assert.equal(await cta.getAttribute('href'), '/app?view=live')
  assert.equal(await page.getByRole('link', {name:'Video', exact:true}).getAttribute('href'), '/app?view=video')
  await page.getByRole('link', {name:/call the gaffer/i}).waitFor()
  assert.match(await page.locator('.lp-measure').textContent(), /^\d+\.\d m$/)
  console.log('PASS: hero is live, CTA points at /app, gap label is measured')

  await page.getByRole('button', {name:/watch a moment/i}).click()
  await page.waitForTimeout(5200)
  const caption = await page.locator('.lp-caption').getAttribute('aria-label')
  assert.ok(await page.locator('.lp-freeze.frozen').count(), 'freeze chapter should be frozen after autoplay')
  assert.ok(caption.length > 10)
  await page.keyboard.press('Shift')
  console.log('PASS: Watch a moment scrolls to the freeze chapter and plays it:', caption)

  await page.evaluate(() => { const el = document.querySelector('#manager'); scrollTo({top: el.getBoundingClientRect().top + scrollY + 40, behavior:'instant'}) })
  await page.waitForTimeout(400)
  const before = await page.locator('.lp-chance b').textContent()
  const grab = await page.locator('.lp-grab').boundingBox()
  await page.mouse.move(grab.x + grab.width/2, grab.y + grab.height/2)
  await page.mouse.down()
  await page.mouse.move(grab.x + grab.width/2, grab.y + grab.height/2 - 60, {steps:8})
  await page.mouse.up()
  const after = await page.locator('.lp-chance b').textContent()
  assert.notEqual(before, after)
  assert.ok(parseInt(after) < parseInt(before), `chance should fall: ${before} -> ${after}`)
  await page.getByRole('button', {name:'Reset'}).click()
  console.log('PASS: dragging the defender moves the chance of conceding', before, '->', after)

  await page.evaluate(() => { const el = document.querySelector('#proof'); scrollTo({top: el.getBoundingClientRect().top + scrollY + el.offsetHeight - innerHeight, behavior:'instant'}) })
  await page.locator('.lp-verify.ok').waitFor()
  await page.getByText(/SoccerTrack v2 \(Scott et al\.\), CC BY 4\.0/).waitFor({state:'attached'})
  await page.getByText(/Cottage Clásico/).waitFor({state:'attached'})
  console.log('PASS: verifier tick, data credits and footer')

  await page.evaluate(() => scrollTo({top:0, behavior:'instant'}))
  await cta.click()
  await page.waitForURL(/\/app/)
  await page.locator('.wrap, .splash, main').first().waitFor()
  assert.equal(await page.locator('.lp').count(), 0)
  console.log('PASS: one click from the landing opens the app at', new URL(page.url()).pathname)
  await page.goBack()
  await page.locator('.lp-hero').waitFor()
  assert.equal(await page.evaluate(() => document.documentElement.classList.contains('lp-page')), true)
  console.log('PASS: the back button returns to the landing page')
  assert.deepEqual(errors, [])
  await page.close()

  const deep = await browser.newPage({ viewport:{width:1440,height:900} })
  await deep.goto(base + '/#story')
  await deep.locator('#track').waitFor()
  await deep.waitForFunction(() => Math.abs(document.querySelector('#story').getBoundingClientRect().top) < 4)
  console.log('PASS: /#story (the app How it works link) lands on the first chapter')
  await deep.close()

  const calm = await browser.newPage({ viewport:{width:1440,height:900}, reducedMotion:'reduce' })
  await calm.goto(base + '/')
  await calm.locator('.lp-chapter').first().waitFor()
  assert.equal(await calm.locator('.lp-hero canvas').count(), 0)
  assert.equal(await calm.locator('.lp-pin').first().evaluate(el => getComputedStyle(el).position), 'static')
  await calm.locator('.lp-verify.ok').waitFor()
  console.log('PASS: reduced motion gets the still image, unpinned chapters and final states')
  await calm.close()

  const phone = await browser.newPage({ ...devices['iPhone 13'] })
  await phone.goto(base + '/')
  await phone.locator('.lp-chapter').first().waitFor()
  const overflow = await phone.evaluate(async () => {
    const out = []
    for (let y = 0; y < document.documentElement.scrollHeight; y += innerHeight) {
      scrollTo({top:y, behavior:'instant'})
      await new Promise(r => requestAnimationFrame(r))
      if (document.documentElement.scrollWidth > innerWidth + 1) out.push(y)
      for (const el of document.querySelectorAll('.lp-pin')) { const r = el.getBoundingClientRect(); if (r.top <= 0 && r.bottom >= innerHeight) { const v = el.querySelector('.lp-visual'); const b = v.lastElementChild.getBoundingClientRect(); if (b.bottom > innerHeight + 1) out.push(el.parentElement.id + ' clipped by ' + Math.round(b.bottom - innerHeight)) } }
    }
    return [...new Set(out)]
  })
  assert.deepEqual(overflow, [])
  console.log('PASS: iPhone 13 (390x664 viewport) has no sideways scroll and no clipped chapter')
  await phone.close()
} finally { await browser.close() }
