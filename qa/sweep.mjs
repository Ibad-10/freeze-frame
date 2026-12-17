// Feature sweep (orchestrator 16:58 checklist). Usage: APP_URL=... node sweep.mjs <viewport>
import { BASE, VIEWPORTS, launch, instrument, stepper, text, save } from './lib.mjs'
const vp = process.argv[2] || '1440x900'
const touch = !!VIEWPORTS[vp].hasTouch
const tag = 'sweep-' + (process.env.TAG || '') + vp
const browser = await launch()
const res = { vp, base: BASE }
try {
  const ctx = await browser.newContext({ ...VIEWPORTS[vp], permissions: [] })
  const page = await ctx.newPage(); page.setDefaultTimeout(8000)
  const log = instrument(page)
  const { step, steps } = stepper(tag, page)
  const fv = async (...locs) => { for (const l of locs) { const n = await l.count(); for (let i = 0; i < n; i++) if (await l.nth(i).isVisible().catch(() => false)) return l.nth(i) } return null }
  const tap = async l => touch ? l.tap() : l.click()
  const btn = re => fv(page.getByRole('button', { name: re }), page.getByRole('link', { name: re }), page.getByRole('tab', { name: re }))
  const closeDialogs = async () => { for (let i = 0; i < 3; i++) { if (!(await page.locator('dialog[open]').count())) break; const x = await fv(page.locator('dialog[open]').getByRole('button', { name: /close/i })); if (x) await tap(x).catch(() => {}); else await page.keyboard.press('Escape'); await page.waitForTimeout(400) } }
  const freeze = async () => { const c = await fv(page.getByRole('button', { name: /^continue$/i })); if (c) return; await page.keyboard.press('n'); await page.getByRole('button', { name: /^continue$/i }).first().waitFor({ timeout: 20000 }) }
  const audio = () => Object.entries(log.counts).filter(([k]) => /audio|speak|tts|commentary/i.test(k)).reduce((a, [, v]) => a + v, 0)

  await step('landing -> app', async () => {
    await page.goto(BASE + '/'); await page.waitForTimeout(2500)
    const e = await btn(/enter|live match/i); if (!e) throw Error('MISSING: no Enter CTA on landing')
    await tap(e); await page.waitForURL(/\/app/, { timeout: 10000 }); await page.locator('[data-player]').first().waitFor({ timeout: 20000 })
    return 'works'
  }, { timeout: 40000 })
  await step('nav bar', async () => {
    const items = await page.evaluate(() => [...document.querySelectorAll('header a, header nav button, nav a, nav button')].filter(e => e.offsetParent).map(e => e.innerText.trim()).filter(Boolean))
    if (!items.length) throw Error('MISSING: no nav items')
    return 'nav: ' + [...new Set(items)].join(' / ')
  })
  await step('kick-off with commentary (audio)', async () => {
    const k = await btn(/kick off/i); if (!k) return 'no kick-off gate shown'
    const a0 = audio(); await tap(k); await page.waitForTimeout(8000)
    return `audio/commentary requests in 8 s: ${audio() - a0}; voice ui="${(await page.locator('.voice, [aria-label*=audio i]').first().innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 40)}"`
  }, { timeout: 25000 })
  await step('live strip (tactics/fatigue/load risk)', async () => {
    await page.waitForTimeout(4000)
    const t = await text(page)
    const waiting = (t.match(/waiting for data/gi) || []).length
    const strip = (t.match(/TACTICS[\s\S]{0,200}?(LOAD RISK[^\n]*\n[^\n]*)/i) || [''])[0].replace(/\s+/g, ' ').slice(0, 200)
    if (waiting) throw Error(`BROKEN: ${waiting} cells say "Waiting for data" after 12 s: ${strip}`)
    return strip || 'no strip found'
  })
  await step('match picker', async () => {
    const m = await btn(/switch match|matches/i); if (!m) throw Error('MISSING: no match picker')
    await tap(m); await page.waitForTimeout(1200)
    const opts = await page.evaluate(() => [...document.querySelectorAll('[role=menuitem], [role=option], [role=menu] button, [role=listbox] *, [data-radix-popper-content-wrapper] button, [data-radix-popper-content-wrapper] a')].filter(e => e.offsetParent).map(e => e.innerText.trim().replace(/\s+/g, ' ')).filter(Boolean))
    res.matches = opts
    await page.keyboard.press('Escape')
    if (opts.length < 2) throw Error(`only ${opts.length} match option(s): ${opts.join(' | ')}`)
    return `${opts.length} options: ${opts.slice(0, 6).join(' | ')}`
  })
  await step('moments of every kind', async () => {
    const marks = await page.evaluate(() => [...document.querySelectorAll('.timeline button[aria-label], .track button[aria-label]')].map(b => b.getAttribute('aria-label')).filter(l => !/^moments$/i.test(l)))
    const kinds = {}
    for (const m of marks) { const k = /counter/i.test(m) ? 'counter_press' : /gap/i.test(m) ? 'line_gap' : /ball lost|rest/i.test(m) ? 'rest_defence' : /break/i.test(m) ? 'line_break' : /transition/i.test(m) ? 'transition' : /fatigue|load/i.test(m) ? 'fatigue' : 'other'; kinds[k] = (kinds[k] || 0) + 1 }
    res.kinds = kinds
    const out = []
    for (const k of Object.keys(kinds)) {
      const label = marks.find(m => (k === 'counter_press' && /counter/i.test(m)) || (k === 'line_gap' && /gap/i.test(m)) || (k === 'rest_defence' && /ball lost|rest/i.test(m)) || (k === 'other'))
      const b = page.locator(`.timeline button[aria-label="${label}"], .track button[aria-label="${label}"]`).first()
      await tap(b).catch(() => {}); await page.getByRole('button', { name: /^continue$/i }).first().waitFor({ timeout: 20000 }).catch(() => {})
      await page.waitForTimeout(1500)
      const ink = await page.locator('[data-ink], [data-why], g.drawing').count()
      out.push(`${k}: drawings=${ink} title="${(await page.locator('h1').first().innerText().catch(() => '')).slice(0, 40)}"`)
      await page.screenshot({ path: `shots/${tag}-kind-${k}.png` })
    }
    await page.keyboard.press('Escape'); const x = await fv(page.getByRole('button', { name: /close/i })); if (x) await tap(x).catch(() => {}); await page.waitForTimeout(500)
    return `${marks.length} markers ${JSON.stringify(kinds)} | ${out.join(' | ')}`
  }, { timeout: 90000 })
  await step('freeze with Gaffer voice and ink', async () => {
    await freeze(); const a0 = audio(); await page.waitForTimeout(6000)
    const ink = await page.locator('[data-ink]').count(); const why = await page.locator('[data-why]').count()
    const cap = (await page.locator('.caption').first().innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 80)
    if (!ink && !why) throw Error('BROKEN: no ink on freeze')
    return `ink=${ink} why-targets=${why} new audio=${audio() - a0} caption="${cap}"`
  }, { timeout: 40000 })
  await step('tap a drawing -> Why + Langfuse link', async () => {
    const d = await fv(page.locator('[data-why]')); if (!d) throw Error('no [data-why] drawing')
    await tap(d); const dlg = page.locator('dialog[open]'); await dlg.waitFor({ timeout: 6000 })
    await page.waitForTimeout(2000)
    const sum = await fv(dlg.getByText(/for analysts/i)); if (sum) await tap(sum)
    await page.waitForTimeout(500)
    const t = await dlg.innerText(); const lf = await dlg.locator('a[href*="langfuse"]').count()
    await closeDialogs()
    return `verified=${/verified/i.test(t)} sql=${/select/i.test(t)} langfuseLinks=${lf} "${t.replace(/\s+/g, ' ').slice(0, 120)}"`
  })
  await step('what-if drag', async () => {
    await closeDialogs()
    const hint = await page.evaluate(() => { const h = [...document.querySelectorAll('*')].find(e => /drag me/i.test(e.textContent) && e.children.length < 3); return h ? h.textContent.trim().slice(0, 40) : '' })
    const players = await page.locator('[data-player]').evaluateAll(ps => ps.map(p => p.getAttribute('data-player')))
    const id = players.includes('#P3') ? '#P3' : players[0]
    const b = await page.locator(`[data-player="${id}"]`).boundingBox()
    const t0 = Date.now()
    await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x + b.width / 2 - b.width * 2, b.y + b.height / 2, { steps: 8 }); await page.mouse.up()
    const opened = await page.locator('dialog[open]').count()
    await page.getByText(/conceding/i).first().waitFor({ timeout: 15000 })
    await page.waitForTimeout(2500)
    const panel = (await text(page)).match(/[\d,]+ futures[\s\S]{0,260}/)?.[0]?.replace(/\s+/g, ' ') || ''
    return `hint="${hint}" moved ${id} in ${Date.now() - t0} ms dialogOpened=${opened} | ${panel.slice(0, 200)}`
  }, { timeout: 30000 })
  await step('tap a player -> monitor', async () => {
    await closeDialogs()
    const r = await fv(page.getByRole('button', { name: /reset move/i })); if (r) await tap(r)
    const b = await page.locator('[data-player="#P10"], [data-player]').first().boundingBox()
    if (touch) await page.touchscreen.tap(b.x + b.width / 2, b.y + b.height / 2); else await page.mouse.click(b.x + b.width / 2, b.y + b.height / 2)
    await page.waitForTimeout(4000)
    const t = await text(page)
    const has = { photo: await page.locator('aside img, .monitor img, [class*=monitor] img').count() > 0, fatigue: /fatigue/i.test(t), load: /load/i.test(t), forecast: /forecast|next 15|projected/i.test(t), connections: /connection/i.test(t) }
    res.monitor = has
    const missing = Object.entries(has).filter(([, v]) => !v).map(([k]) => k)
    if (missing.length) throw Error('MISSING in monitor: ' + missing.join(', '))
    return JSON.stringify(has)
  })
  await step('Ask: chip + follow-up', async () => {
    await closeDialogs()
    const tab = await btn(/^ask$/i); if (tab) await tap(tab)
    await page.waitForTimeout(800)
    const chip = await fv(page.locator('.chips button, .ask button').filter({ hasText: /\?/ }))
    const t0 = Date.now(); const before = await text(page)
    if (chip) await tap(chip); else { const box = await fv(page.locator('input, textarea')); await box.fill('Who was open between the lines?'); await box.press('Enter') }
    await page.waitForFunction(() => !/analysing|thinking/i.test(document.body.innerText), null, { timeout: 25000 }).catch(() => {})
    const ms = Date.now() - t0; await page.waitForTimeout(1000)
    const t = await text(page)
    const ans = (t.match(/ASK THE GAFFER[\s\S]{0,300}/i)?.[0] || t.slice(0, 300)).replace(/\s+/g, ' ')
    const follow = await page.locator('.chips button').count()
    if (/no answer|unavailable|did not return/i.test(t)) throw Error(`BROKEN after ${ms} ms: ${ans.slice(0, 200)}`)
    return `chip=${!!chip} ${ms} ms follow-up chips=${follow} | ${ans.slice(0, 220)}`
  }, { timeout: 45000 })
  await step('Call the Gaffer', async () => {
    await closeDialogs()
    const c = await btn(/call the gaffer|^gaffer$/i); if (!c) throw Error('MISSING: no Call the Gaffer button')
    await tap(c); await page.waitForTimeout(2500)
    const d = await page.locator('dialog[open], [role=dialog]').count()
    const t = (await page.locator('dialog[open], [role=dialog]').last().innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 160)
    await closeDialogs()
    return `dialog=${d} "${t}" (mic not granted in headless)`
  })
  await step('video view: play / pause / ink / track tap', async () => {
    await closeDialogs()
    const v = await btn(/^video$/i); if (!v) throw Error('MISSING: no Video nav')
    await tap(v); await page.waitForTimeout(5000)
    const vid = page.locator('video').first()
    if (!(await vid.count())) throw Error('BROKEN: no <video> element')
    const s1 = await vid.evaluate(v => ({ t: +v.currentTime.toFixed(2), paused: v.paused, ready: v.readyState, err: v.error?.code ?? null }))
    await page.waitForTimeout(2000)
    const s2 = await vid.evaluate(v => ({ t: +v.currentTime.toFixed(2), paused: v.paused }))
    const pb = await fv(page.getByRole('button', { name: /pause clip|pause/i })); if (pb) await tap(pb); await page.waitForTimeout(1500)
    const s3 = await vid.evaluate(v => ({ t: +v.currentTime.toFixed(2), paused: v.paused }))
    const rings = await page.locator('[data-track], .track-ring, video ~ svg circle, [class*=track] circle').count()
    let mon = ''
    const tr = await fv(page.locator('[data-track]'))
    if (tr) { await tap(tr).catch(() => {}); await page.waitForTimeout(2500); mon = (await page.locator('aside').first().innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 120) }
    const ink = await page.locator('[data-ink], [data-why]').count()
    return `play ${JSON.stringify(s1)} -> ${JSON.stringify(s2)}; after pause ${JSON.stringify(s3)}; track rings=${rings} ink=${ink} trackTap="${mon}"`
  }, { timeout: 40000 })
  await step('ClickHouse ticker', async () => {
    const t = await text(page)
    const m = t.match(/ClickHouse\s*\n?\s*([^\n]*)/i)
    if (!m || !/\d/.test(m[1])) throw Error(`BROKEN: ticker "${m?.[0]?.replace(/\s+/g, ' ')}"`)
    return m[0].replace(/\s+/g, ' ')
  })
  res.steps = steps; res.log = log
  console.log(`${tag}: ${steps.filter(s => s.ok).length}/${steps.length}`)
  console.log('counts', JSON.stringify(log.counts)); console.log('bad', JSON.stringify(log.bad.slice(0, 8))); console.log('pageerrors', JSON.stringify(log.pageerrors)); console.log('navs', log.navs.length)
} finally { save(tag, res); await browser.close() }
