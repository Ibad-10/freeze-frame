// Robustness checks. Usage: node robust.mjs [only-check-name]
import { BASE, VIEWPORTS, launch, instrument, stepper, audit, text, save, fps } from './lib.mjs'

const only = process.argv[2]
const API = /localhost:8000|127\.0\.0\.1:8000/
const browser = await launch()
const out = {}
const clock = page => page.evaluate(() => document.querySelector('time')?.textContent?.trim() || '')
const waitApp = page => page.locator('[data-player], canvas').first().waitFor({ timeout: 20000 })
const frozen = page => page.getByRole('button', { name: /^continue$/i }).first().waitFor({ timeout: 25000 })
async function fresh(opts = {}) {
  const context = await browser.newContext({ ...VIEWPORTS['1440x900'], ...opts })
  const page = await context.newPage()
  page.setDefaultTimeout(8000)
  return { context, page, log: instrument(page) }
}
const checks = {
  async apiDown() {
    const { context, page, log } = await fresh()
    await context.route(API, r => r.abort('connectionrefused'))
    const { step, steps } = stepper('robust-apidown', page)
    await step('load with API down', async () => {
      await page.goto(BASE + '/app'); await page.waitForTimeout(6000)
      const t = await text(page)
      return `synthetic=${/synthetic/i.test(t)} offline=${/offline|unavailable|retry/i.test(t)} text="${t.replace(/\s+/g, ' ').slice(0, 160)}"`
    })
    await context.close(); return { steps, log }
  },
  async apiDiesMidSession() {
    const { context, page, log } = await fresh()
    const { step, steps } = stepper('robust-dies', page)
    await step('load normally', async () => { await page.goto(BASE + '/app'); await waitApp(page); await page.waitForTimeout(3000); return `synthetic=${/synthetic/i.test(await text(page))}` })
    await context.route(API, r => r.abort('connectionrefused'))
    await step('N with API dead', async () => { await page.keyboard.press('n'); await page.waitForTimeout(6000); const t = await text(page); return `error-ui=${/unavailable|retry|offline/i.test(t)} clock=${await clock(page)}` })
    await step('drag with API dead', async () => {
      const p = page.locator('[data-player]').first(); const b = await p.boundingBox(); if (!b) return 'no player'
      await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x - 30, b.y, { steps: 5 }); await page.mouse.up()
      await page.waitForTimeout(5000); return `error-ui=${/unavailable|retry/i.test(await text(page))}`
    })
    await context.unroute(API)
    await step('recover after API back (click Retry if shown)', async () => {
      const retry = page.getByRole('button', { name: /retry/i })
      if (await retry.count()) await retry.first().click()
      await page.waitForTimeout(6000)
      const a = await clock(page); await page.waitForTimeout(2000); const b = await clock(page)
      return `retry=${await retry.count()} clock ${a}->${b}`
    })
    await context.close(); return { steps, log }
  },
  async apiSlow() {
    const { context, page, log } = await fresh()
    await context.route(/\/api\/(moment|whatif|why|ask)/, async r => { await new Promise(s => setTimeout(s, 6000)); await r.continue().catch(() => {}) })
    const { step, steps } = stepper('robust-slow', page)
    await step('load', async () => { await page.goto(BASE + '/app'); await waitApp(page); await page.waitForTimeout(2000) })
    await step('N with 6 s moment delay: loading feedback?', async () => {
      await page.keyboard.press('n'); await page.waitForTimeout(1500)
      const t = await text(page); return `feedback=${/finding|loading|\.\.\./i.test(t)}`
    })
    await step('N again during load (stale result must be ignored)', async () => {
      await page.keyboard.press('n'); await page.waitForTimeout(500); await page.keyboard.press('n')
      await frozen(page); await page.waitForTimeout(7000)
      const h = await page.locator('h1').first().innerText().catch(() => ''); const c = await clock(page)
      return `title="${h.slice(0, 60)}" clock=${c}`
    }, { timeout: 40000 })
    await step('drag with 6 s whatif delay: progress shown? then Continue mid-flight', async () => {
      const p = page.locator('[data-player]').first(); const b = await p.boundingBox()
      await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x - 30, b.y, { steps: 5 }); await page.mouse.up()
      await page.waitForTimeout(1500)
      const prog = /running|simulat|futures/i.test(await text(page))
      await page.getByRole('button', { name: /^continue$/i }).first().click().catch(() => {})
      await page.waitForTimeout(7000)
      const late = /conceding/i.test(await text(page))
      return `progress=${prog} lateResultShownAfterContinue=${late}`
    }, { timeout: 30000 })
    await context.close(); return { steps, log }
  },
  async hammer() {
    const { context, page, log } = await fresh()
    const { step, steps } = stepper('robust-hammer', page)
    await step('load', async () => { await page.goto(BASE + '/app'); await waitApp(page); await page.waitForTimeout(2000) })
    await step('Next moment x8 fast', async () => {
      const btn = page.getByRole('button', { name: /next moment/i }).first()
      for (let i = 0; i < 8; i++) await btn.click({ timeout: 2000 }).catch(() => {})
      await frozen(page); await page.waitForTimeout(3000)
      return `moment requests=${Object.entries(log.counts).filter(([k]) => k.includes('moment')).map(([, v]) => v).reduce((a, b) => a + b, 0)} title="${(await page.locator('h1').first().innerText().catch(() => '')).slice(0, 50)}" clock=${await clock(page)}`
    }, { timeout: 40000 })
    await step('speed buttons x30 random fast', async () => {
      await page.getByRole('button', { name: /^continue$/i }).first().click().catch(() => {})
      const before = log.counts['/api/stream'] || 0
      const names = ['1×', '4×', '16×']
      for (let i = 0; i < 30; i++) await page.getByRole('button', { name: names[i % 3], exact: true }).first().click({ timeout: 1000 }).catch(() => {})
      await page.waitForTimeout(3000)
      const a = await clock(page); await page.waitForTimeout(2000); const b = await clock(page)
      const pressed = await page.evaluate(() => [...document.querySelectorAll('button[aria-pressed=true]')].map(b => b.textContent).join(','))
      return `stream opens=${(log.counts['/api/stream'] || 0) - before} pressed=${pressed} clock ${a}->${b}`
    })
    await step('Space x10 fast', async () => {
      for (let i = 0; i < 10; i++) { await page.keyboard.press('Space'); await page.waitForTimeout(60) }
      await page.waitForTimeout(2000)
      return `label=${await page.locator('.actions .primary, button.primary').first().innerText().catch(() => '')} errors=${log.pageerrors.length}`
    })
    await step('drag 5 times quickly', async () => {
      await page.keyboard.press('n'); await frozen(page); await page.waitForTimeout(1500)
      const before = log.counts['/api/whatif'] || 0
      for (let i = 0; i < 5; i++) {
        const p = page.locator('[data-player]').nth(i); const b = await p.boundingBox(); if (!b) continue
        await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x - 25, b.y + 5, { steps: 3 }); await page.mouse.up()
        await page.waitForTimeout(150)
      }
      await page.waitForTimeout(6000)
      return `whatif requests=${(log.counts['/api/whatif'] || 0) - before} panel="${(await page.locator('aside').first().innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 140)}"`
    }, { timeout: 40000 })
    await context.close(); return { steps, log }
  },
  async resize() {
    const { context, page, log } = await fresh()
    const { step, steps } = stepper('robust-resize', page)
    await step('load + freeze', async () => { await page.goto(BASE + '/app'); await waitApp(page); await page.keyboard.press('n'); await frozen(page); await page.waitForTimeout(1500) })
    for (const [w, h] of [[390, 844], [844, 390], [1280, 720], [1440, 900]]) {
      await step(`resize to ${w}x${h}`, async () => { await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(1500); const a = await audit(page); return `overflowX=${a.overflowX} offscreen=${a.offscreen.length} overlaps=${a.overlaps.length} ${a.overlaps.slice(0, 2).join(' | ')}` })
    }
    await context.close(); return { steps, log }
  },
  async reducedMotion() {
    const { context, page, log } = await fresh({ reducedMotion: 'reduce' })
    const { step, steps } = stepper('robust-reduced', page)
    await step('reduced motion freeze', async () => {
      await page.goto(BASE + '/app'); await waitApp(page); await page.keyboard.press('n'); await frozen(page); await page.waitForTimeout(400)
      const anims = await page.evaluate(() => document.getAnimations().filter(a => { const t = a.effect?.getTiming?.(); return t && (+t.duration > 50 || t.iterations === Infinity) }).map(a => (a.animationName || a.constructor.name) + ':' + (a.effect.target?.getAttribute?.('class') || a.effect.target?.tagName)).slice(0, 15))
      return `running long/infinite animations=${anims.length} ${anims.join(', ')}`
    })
    await context.close(); return { steps, log }
  },
  async audioCount() {
    const { context, page, log } = await fresh()
    const { step, steps } = stepper('robust-audio', page)
    await step('play 3 moments through all beats, count TTS/audio', async () => {
      await page.goto(BASE + '/app'); await waitApp(page)
      let beats = 0
      for (let i = 0; i < 3; i++) {
        await page.keyboard.press('n'); await frozen(page)
        await page.waitForTimeout(14000)
        beats += await page.locator('.beats button, [data-beat]').count()
      }
      const audio = Object.entries(log.counts).filter(([k]) => /audio|speak|tts|elevenlabs/i.test(k))
      const total = audio.reduce((a, [, v]) => a + v, 0)
      const dup = audio.filter(([, v]) => v > 1)
      return `beats shown=${beats} audio requests=${total} unique=${audio.length} duplicates=${JSON.stringify(dup)}`
    }, { timeout: 90000 })
    await context.close(); return { steps, log }
  },
}
try {
  for (const [name, fn] of Object.entries(checks)) {
    if (only && only !== name) continue
    console.log('==', name)
    try { out[name] = await fn() } catch (e) { console.log('CHECK CRASHED', name, e.message.split('\n')[0]); out[name] = { crash: e.message } }
    if (out[name]?.log) console.log('   counts', JSON.stringify(out[name].log.counts), 'pageerrors', out[name].log.pageerrors.length, 'console', out[name].log.console.length)
  }
} finally { save('robust' + (only ? '-' + only : ''), out); await browser.close() }
