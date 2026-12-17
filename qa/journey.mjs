// Full fan/judge journey. Usage: node journey.mjs [viewport] [query]   e.g. node journey.mjs 1440x900 source=mock
import { BASE, VIEWPORTS, launch, instrument, stepper, fps, audit, text, save } from './lib.mjs'

const vpName = process.argv[2] || '1440x900'
const query = process.argv[3] ? '?' + process.argv[3] : ''
const tag = (process.env.TAG || '') + vpName + (process.argv[3] ? '-' + process.argv[3].replace(/[^a-z0-9]+/gi, '') : '')
const touch = !!VIEWPORTS[vpName].hasTouch
const browser = await launch()
const result = { vp: vpName, query, started: new Date().toISOString() }
try {
  const context = await browser.newContext(VIEWPORTS[vpName])
  const page = await context.newPage()
  page.setDefaultTimeout(8000)
  const log = instrument(page)
  const { step, steps } = stepper(tag, page)
  const tap = async loc => touch ? loc.tap() : loc.click()
  const clock = async () => page.evaluate(() => {
    const t = document.querySelector('time')?.textContent?.trim()
    if (t) return t
    const m = (document.querySelector('header')?.innerText || document.body.innerText).match(/\b\d{1,3}:\d{2}\b/)
    return m ? m[0] : ''
  })
  const visible = async loc => (await loc.count()) > 0 && await loc.first().isVisible().catch(() => false)
  const firstVisible = async (...locs) => { for (const l of locs) { const n = await l.count(); for (let i = 0; i < n; i++) if (await l.nth(i).isVisible().catch(() => false)) return l.nth(i) } return null }

  await step('landing', async () => {
    const r = await page.goto(BASE + '/' + query, { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(2500)
    const body = await text(page)
    result.landingText = body.slice(0, 600)
    const enter = await firstVisible(page.getByRole('link', { name: /enter|live match|launch|open/i }), page.getByRole('button', { name: /enter|live match|launch/i }))
    result.landingIsApp = !enter
    result.landingAudit = await audit(page, { touch })
    result.landingFps = await fps(page, 2000)
    return `status ${r.status()} enterButton=${!!enter} fps=${result.landingFps.fps}`
  })

  await step('enter app', async () => {
    const enter = await firstVisible(page.getByRole('link', { name: /enter|live match|launch|open/i }), page.getByRole('button', { name: /enter|live match|launch/i }))
    if (enter) { const t0 = Date.now(); await tap(enter); await page.waitForURL(/\/app/, { timeout: 8000 }).catch(() => {}); result.enterMs = Date.now() - t0 }
    else await page.goto(BASE + '/app' + query)
    await page.locator('[data-player], canvas, svg[aria-label="Tactical pitch"]').first().waitFor({ timeout: 15000 })
    await page.waitForTimeout(1500)
    const ko = await firstVisible(page.getByRole('button', { name: /kick off/i }))
    result.kickoff = !!ko
    if (ko) { await tap(ko); await page.waitForTimeout(1200) }
    return `kickoffGate=${!!ko} url=${page.url().replace(BASE, '')} players=${await page.locator('[data-player]').count()} canvas=${await page.locator('canvas').count()}`
  })

  await step('live match plays', async () => {
    const a = await clock(); await page.waitForTimeout(3000); const b = await clock()
    result.playFps = await fps(page, 3000)
    const body = await text(page)
    result.synthetic = /synthetic/i.test(body)
    if (a === b) throw Error(`clock did not advance (${a} -> ${b})`)
    return `clock ${a} -> ${b}; fps ${result.playFps.fps} worst ${result.playFps.worst_ms} ms jank ${result.playFps.jank_frames}; syntheticLabel=${result.synthetic}`
  })

  await step('freeze at a moment (N / Next moment)', async () => {
    const next = await firstVisible(page.getByRole('button', { name: /next moment/i }))
    const t0 = Date.now()
    if (touch && next) await next.tap(); else await page.keyboard.press('n')
    await page.getByRole('button', { name: /^continue$/i }).first().waitFor({ timeout: 20000 })
    result.freezeMs = Date.now() - t0
    await page.waitForTimeout(1200)
    const a = await clock(); await page.waitForTimeout(2000); const b = await clock()
    const frozen = /freeze|drag a player/i.test(await text(page))
    if (a !== b) throw Error(`clock still moving after N (${a} -> ${b})`)
    result.freezeFps = await fps(page, 2000)
    return `froze in ${result.freezeMs} ms; clock held at ${a}; frozenText=${frozen}; fps ${result.freezeFps.fps}`
  }, { timeout: 30000 })

  await step('beats and drawings', async () => {
    const beats = await page.locator('.beats button, [data-beat], .beat-dots button').count()
    const drawings = await page.locator('g.drawing, [data-why], [data-ink]').count()
    const caption = (await page.locator('.caption, [aria-live]').first().innerText().catch(() => '')).trim()
    result.caption = caption
    if (!drawings) throw Error(`no drawings on pitch; beats=${beats}`)
    return `beats=${beats} drawings=${drawings} caption="${caption.slice(0, 80)}"`
  })

  await step('tap a drawing -> Why drawer', async () => {
    const d = await firstVisible(page.locator('[data-why]'), page.locator('g.drawing .float-label'), page.locator('g.drawing'))
    if (!d) throw Error('no visible drawing to tap')
    const bb = await d.boundingBox()
    result.drawingBox = bb
    await page.mouse.click(bb.x + bb.width / 2, bb.y + bb.height / 2)
    result.drawingClickTop = await page.evaluate(([x, y]) => { const e = document.elementFromPoint(x, y); return e ? e.tagName + '.' + (e.getAttribute('class') || '') : 'none' }, [bb.x + bb.width / 2, bb.y + bb.height / 2])
    const dlg = page.locator('dialog[open]')
    await dlg.waitFor({ timeout: 6000 }).catch(() => { throw Error('no dialog after clicking drawing; element at its centre = ' + result.drawingClickTop) })
    await page.waitForTimeout(1500)
    const t = await dlg.innerText()
    result.why = t.slice(0, 800)
    const hasSql = /select/i.test(t), verified = /verified/i.test(t), trace = /langfuse/i.test(t)
    return `sql=${hasSql} verified=${verified} langfuse=${trace}`
  })

  await step('caption Why? button -> drawer', async () => {
    await page.keyboard.press('Escape'); await page.waitForTimeout(300)
    const b = await firstVisible(page.getByRole('button', { name: /why\?/i }))
    if (!b) throw Error('no Why? button')
    await tap(b)
    const dlg = page.locator('dialog[open]')
    await dlg.waitFor({ timeout: 6000 })
    await page.waitForTimeout(1500)
    const t = await dlg.innerText()
    result.why2 = t.slice(0, 800)
    return `sql=${/select/i.test(t)} verified=${/verified/i.test(t)} langfuse=${/langfuse/i.test(t)} "${t.replace(/\s+/g, ' ').slice(0, 200)}"`
  })

  await step('Escape closes drawer', async () => {
    await page.keyboard.press('Escape'); await page.waitForTimeout(500)
    if (await visible(page.locator('dialog[open]'))) throw Error('dialog still open after Escape')
  })

  await step('drag a defender -> what-if', async () => {
    const players = page.locator('[data-player]')
    const n = await players.count()
    if (!n) throw Error('no [data-player] elements to drag')
    // pick a player of the defending (away) side nearest to the drawings, fall back to #P4
    const id = await page.evaluate(() => {
      const refs = [...document.querySelectorAll('g.drawing')].length
      const cand = document.querySelector('[data-player="#P4"]') || document.querySelector('[data-player]')
      return cand.getAttribute('data-player')
    })
    const box = await page.locator(`[data-player="${id}"]`).boundingBox()
    const cx = box.x + box.width / 2, cy = box.y + box.height / 2
    const t0 = Date.now()
    await page.mouse.move(cx, cy); await page.mouse.down()
    await page.mouse.move(cx - box.width * 2, cy, { steps: 8 }); await page.mouse.up()
    await page.getByText(/conceding/i).first().waitFor({ timeout: 12000 })
    await page.getByText(/\d+(\.\d)?%/).first().waitFor({ timeout: 12000 })
    result.whatifMs = Date.now() - t0
    await page.waitForTimeout(1500)
    const panel = await page.locator('.result, aside').first().innerText().catch(() => '')
    result.whatif = panel.slice(0, 500)
    return `moved ${id}; result in ${result.whatifMs} ms; "${panel.replace(/\s+/g, ' ').slice(0, 160)}"`
  }, { timeout: 20000 })

  await step('what-if Before/After toggle', async () => {
    const before = await firstVisible(page.getByRole('button', { name: /^before$/i }))
    if (!before) throw Error('no Before toggle')
    await tap(before); await page.waitForTimeout(900)
    const after = await firstVisible(page.getByRole('button', { name: /^after$/i }))
    await tap(after); await page.waitForTimeout(900)
  })

  await step('load card', async () => {
    const tab = await firstVisible(page.getByRole('tab', { name: /load|fatigue|^player$/i }), page.getByRole('button', { name: /^(load|fatigue|player)$/i }))
    if (tab) { await tap(tab); await page.waitForTimeout(1500) }
    const t = await text(page)
    const has = /load index|red.?zone|high.?speed|baseline/i.test(t)
    if (!has) throw Error(`no load card found (tab=${!!tab})`)
    return `tab=${!!tab}`
  })

  await step('Ask the gaffer', async () => {
    const tab = await firstVisible(page.getByRole('tab', { name: /ask/i }), page.getByRole('button', { name: /^ask/i }))
    if (tab) { await tap(tab); await page.waitForTimeout(800) }
    const box = await firstVisible(page.locator('input[type=text], input:not([type]), input[type=search], textarea'))
    if (!box) throw Error(`no question box (tab=${!!tab})`)
    await box.fill('Who was open between the lines?')
    const before = await text(page)
    await box.press('Enter')
    await page.waitForTimeout(6000)
    const after = await text(page)
    result.ask = after.slice(0, 400)
    if (after === before) throw Error('nothing changed after asking')
    return `answer area changed; sandbox=${/sandbox/i.test(after)}`
  }, { timeout: 30000 })

  await step('video view', async () => {
    const tab = await firstVisible(page.getByRole('tab', { name: /video/i }), page.getByRole('button', { name: /video/i }))
    if (tab) { await tap(tab); await page.waitForTimeout(2500) }
    const vids = await page.locator('video').count()
    const credit = /soccertrack/i.test(await text(page))
    if (!vids) throw Error(`no <video> element (tab=${!!tab}); credit=${credit}`)
    const state = await page.locator('video').first().evaluate(v => ({ ready: v.readyState, err: v.error?.code ?? null, src: v.currentSrc.slice(-60), paused: v.paused }))
    return `videos=${vids} credit=${credit} ${JSON.stringify(state)}`
  })

  await step('next moment button', async () => {
    const title0 = await page.locator('h1').first().innerText().catch(() => '')
    const next = await firstVisible(page.getByRole('button', { name: /next moment/i }))
    if (!next) throw Error('no Next moment button visible')
    await tap(next); await page.waitForTimeout(2500)
    const title1 = await page.locator('h1').first().innerText().catch(() => '')
    if (title0 === title1) throw Error(`title unchanged: "${title0}"`)
    return `"${title0}" -> "${title1}"`
  })

  await step('speed buttons 1x 4x 16x', async () => {
    const play = await firstVisible(page.getByRole('button', { name: /^(continue|play)$/i }))
    if (play) await tap(play)
    const rates = {}
    for (const s of ['1×', '4×', '16×']) {
      let b = await firstVisible(page.getByRole('button', { name: s, exact: true }))
      if (!b) { const menu = await firstVisible(page.getByRole('button', { name: /playback settings|settings|more/i })); if (menu) { await tap(menu); await page.waitForTimeout(400) } b = await firstVisible(page.getByRole('button', { name: s, exact: true })) }
      if (!b) throw Error('missing speed button ' + s)
      await tap(b)
      const toS = c => { const [m, ss] = c.split(':').map(Number); return m * 60 + ss }
      const a = await clock(); await page.waitForTimeout(2000); const c = await clock()
      rates[s] = `${a}->${c} (${toS(c) - toS(a)} s in 2 s)`
    }
    return JSON.stringify(rates)
  })

  if (!touch) await step('keyboard Space/N/Escape/T', async () => {
    const out = []
    const c0 = await clock(); await page.keyboard.press('Space'); await page.waitForTimeout(1500); const c1 = await clock(); await page.waitForTimeout(1500); const c2 = await clock()
    out.push(`space: ${c0} ${c1} ${c2}`)
    await page.keyboard.press('n'); await page.waitForTimeout(2500)
    out.push(`n: title="${(await page.locator('h1').first().innerText().catch(() => '')).slice(0, 40)}"`)
    const can0 = await page.locator('canvas').count()
    await page.keyboard.press('t'); await page.waitForTimeout(1200)
    const can1 = await page.locator('canvas').count()
    await page.keyboard.press('t'); await page.waitForTimeout(800)
    out.push(`t: canvas ${can0}->${can1}`)
    await page.keyboard.press('Escape')
    if (can0 === can1) throw Error('T did not toggle the view; ' + out.join(' | '))
    return out.join(' | ')
  })

  await step('truth scan', async () => {
    const t = await text(page)
    const html = await page.content()
    const issues = []
    if (/injur/i.test(t)) issues.push('"injury" wording on screen')
    if (!/soccertrack/i.test(t)) issues.push('no SoccerTrack video credit')
    if (!/statsbomb/i.test(t)) issues.push('no StatsBomb credit')
    if (query.includes('mock') && !/synthetic/i.test(t)) issues.push('mock data with no synthetic label')
    result.truthText = t.slice(0, 2000)
    if (issues.length) throw Error(issues.join('; '))
  })

  await step('final layout audit', async () => { result.audit = await audit(page, { touch }); const a = result.audit; return `overflowX=${a.overflowX} clipped=${a.clipped.length} offscreen=${a.offscreen.length} small=${a.small.length} overlaps=${a.overlaps.length} lowContrast=${a.lowContrast.length}` })

  result.steps = steps
  result.log = log
  const passed = steps.filter(s => s.ok).length
  console.log(`\n${tag}: ${passed}/${steps.length} steps passed`)
  console.log('request counts', JSON.stringify(log.counts))
  console.log('navigations', JSON.stringify(log.navs)); console.log('slow', JSON.stringify(log.slow)); console.log('failed', JSON.stringify(log.failed.slice(0,8)));
  console.log('console', log.console.length, 'pageerrors', log.pageerrors.length, 'failed', log.failed.length, 'bad', log.bad.length)
} finally {
  save(tag, result)
  await browser.close()
}
