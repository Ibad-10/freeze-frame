// Landing page checks at all viewports. Usage: node landing.mjs
import { BASE, VIEWPORTS, launch, instrument, audit, fps, text, save } from './lib.mjs'
const browser = await launch()
const out = {}
try {
  for (const [vp, opts] of Object.entries(VIEWPORTS)) { if (process.argv[2] && !process.argv.slice(2).includes(vp)) continue; try {
    const context = await browser.newContext(opts)
    const page = await context.newPage(); page.setDefaultTimeout(8000)
    const log = instrument(page)
    const r = { vp }
    const t0 = Date.now()
    await page.goto(BASE + '/', { waitUntil: 'load' })
    await page.waitForTimeout(2500)
    r.loadMs = Date.now() - t0
    await page.screenshot({ path: `shots/landing-${vp}-0-hero.png` })
    r.heroFps = await fps(page, 2000)
    r.heroAudit = await audit(page, { touch: !!opts.hasTouch })
    const H = await page.evaluate(() => document.documentElement.scrollHeight)
    const vh = opts.viewport.height
    r.height = H
    const scrollFps = []
    let i = 1
    for (let y = vh; y < H; y += vh) {
      await page.evaluate(y => window.scrollTo({ top: y, behavior: 'instant' }), y)
      const f = fps(page, 900)
      await page.mouse.wheel(0, 120)
      scrollFps.push((await f).fps)
      await page.waitForTimeout(400)
      if (i <= 12) await page.screenshot({ path: `shots/landing-${vp}-${i}.png` })
      i++
    }
    r.scrollFps = scrollFps
    const t = await text(page)
    r.text = t.slice(0, 3000)
    r.numbers = [...t.matchAll(/[^\n]{0,40}\b\d[\d,.]*\s?(%|ms|s\b|GPUs?|futures|rollouts|m\b|fps|frames|rows)[^\n]{0,30}/g)].map(m => m[0].trim()).slice(0, 30)
    r.injury = /injur/i.test(t)
    r.credits = { soccertrack: /soccertrack/i.test(t), statsbomb: /statsbomb/i.test(t), metrica: /metrica/i.test(t) }
    r.example = /example/i.test(t)
    r.cta = await page.getByRole('link', { name: /enter|live match/i }).count()
    r.endAudit = await audit(page, { touch: !!opts.hasTouch })
    r.log = log
    out[vp] = r
    console.log(`${vp}: load ${r.loadMs} ms, hero fps ${r.heroFps.fps} (worst ${r.heroFps.worst_ms} ms), scroll fps ${scrollFps.join(',')}, height ${H}, cta links ${r.cta}, injury=${r.injury}, credits=${JSON.stringify(r.credits)}, example=${r.example}, overflowX=${r.heroAudit.overflowX}/${r.endAudit.overflowX}, offscreen=${r.endAudit.offscreen.length}, small=${r.endAudit.small.length}, lowContrast=${r.endAudit.lowContrast.length}, console=${log.console.length}, pageerrors=${log.pageerrors.length}`)
    await context.close()
    } catch (e) { console.log(vp, 'CRASH', e.message.slice(0, 200)) }
  }
  // reduced motion
  const context = await browser.newContext({ ...VIEWPORTS['1440x900'], reducedMotion: 'reduce' })
  const page = await context.newPage()
  await page.goto(BASE + '/'); await page.waitForTimeout(2500)
  out.reduced = await page.evaluate(() => document.getAnimations().filter(a => { const t = a.effect?.getTiming?.(); return t && (+t.duration > 50 || t.iterations === Infinity) }).length)
  out.reducedFps = await fps(page, 1500)
  console.log('reduced motion: long/infinite CSS animations =', out.reduced, 'rAF fps', out.reducedFps.fps)
  await context.close()
} finally { save('landing', out); await browser.close() }
