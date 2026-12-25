// Backup demo: records the ~2-minute judge journey to deploy/demo.webm (1440x900).
//
//   node deploy/record_demo.mjs
//
// Frontend: WEB_URL if set (e.g. http://localhost:5173, the web agent's dev server, which talks to localhost:8000).
// Otherwise the script starts its own Vite dev server for ../web on localhost:5199 whose VITE_LIVE_API is API_URL,
// or localhost:8000 when that API is healthy, or the Modal deployment as a fallback.
// One headless browser, closed at the end.
import { mkdirSync, renameSync, rmSync, existsSync, readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const web = join(here, '..', 'web')
const { chromium } = await import(pathToFileURL(join(web, 'node_modules', 'playwright', 'index.mjs')).href)
const MODAL_API = 'https://ibad-10--freeze-frame-api-web.us-east.modal.run'
const W = 1440, H = 900
const QUESTION = process.env.QUESTION || 'How many passes has Spain made so far?'
const PLAYER_QUESTION = process.env.PLAYER_QUESTION || 'Is he tired?'

async function healthy(url) {
  try { return (await fetch(`${url}/api/health`, { signal: AbortSignal.timeout(4000) })).ok } catch { return false }
}

let server, base = process.env.WEB_URL, api = process.env.API_URL
if (!base) {
  if (!api) api = (await healthy('http://localhost:8000')) ? 'http://localhost:8000' : MODAL_API
  process.env.VITE_LIVE_API = api
  const { createServer } = await import(pathToFileURL(join(web, 'node_modules', 'vite', 'dist', 'node', 'index.js')).href)
  server = await createServer({ root: web, configFile: false, cacheDir: join(here, '.vite'), logLevel: 'warn',
    // No HMR or file watching: other agents keep editing ../web, and a hot update mid-take can break the page.
    server: { port: 5199, strictPort: true, host: 'localhost', hmr: false, watch: null } })
  await server.listen()
  base = 'http://localhost:5199'
}
console.log(`web ${base}  api ${api || '(set by the dev server)'}`)

const videoDir = join(here, '.video')
rmSync(videoDir, { recursive: true, force: true })
mkdirSync(videoDir, { recursive: true })

const t0 = Date.now()
const log = (...a) => console.log(`${((Date.now() - t0) / 1000).toFixed(1).padStart(6)}s`, ...a)
const pause = ms => new Promise(r => setTimeout(r, ms))
let page
const failures = []
async function step(name, fn) {
  log(name)
  try { await fn() } catch (e) {
    failures.push(name)
    log(`  ! ${name} skipped: ${String(e.message || e).split('\n')[0]}`)
    if (process.env.DEBUG_SHOTS) await page?.screenshot({ path: join(here, '.debug', `fail-${name.replace(/\W+/g, '_')}.png`) }).catch(() => {})
  }
}

const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'] })
let saved = false
try {
  const context = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: videoDir, size: { width: W, height: H } } })
  // Videos have no cursor; draw one so viewers can follow the clicks and the drag.
  await context.addInitScript(() => {
    addEventListener('DOMContentLoaded', () => {
      const c = document.createElement('div')
      c.style.cssText = 'position:fixed;z-index:2147483647;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;' +
        'border:2px solid #fff;background:rgba(220,255,59,.55);box-shadow:0 0 0 2px rgba(0,0,0,.35);pointer-events:none;transition:transform .12s'
      document.body.appendChild(c)
      const at = e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px' }
      addEventListener('pointermove', at, true)
      addEventListener('pointerdown', e => { at(e); c.style.transform = 'scale(.7)' }, true)
      addEventListener('pointerup', () => { c.style.transform = '' }, true)
    })
  })
  page = await context.newPage()
  page.setDefaultTimeout(15000)
  page.on('pageerror', e => { failures.push('pageerror'); log('  pageerror:', e.message) })
  const glide = async (locator, click = true) => {
    const b = await locator.boundingBox()
    if (!b) throw new Error('not visible')
    await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 18 })
    await pause(250)
    if (click) await locator.click()
  }
  let moment

  await step('landing', async () => {
    await page.goto(base + '/', { waitUntil: 'domcontentloaded' })
    await page.mouse.move(W / 2, H / 2)
    await pause(4500)
    await page.mouse.wheel(0, 900); await pause(2000)
    await page.mouse.wheel(0, 900); await pause(2000)
    await page.mouse.wheel(0, -1800); await pause(1200)
  })

  await step('enter the live match', async () => {
    const enter = page.locator('a.lp-btn:not(.small)', { hasText: 'Enter the live match' }).first()
    await glide(enter)
    const kickoff = page.getByRole('button', { name: /Kick off/ })
    await kickoff.waitFor({ timeout: 10000 }).then(async () => { await pause(1500); await glide(kickoff) }).catch(() => {})
    await page.locator('[data-player]').first().waitFor({ timeout: 30000 })
    await pause(6000)
  })

  await step('moment freeze with drawings', async () => {
    const res = page.waitForResponse(r => r.url().includes('/api/moment/'), { timeout: 60000 })
    // Open the moments index and pick a back-line gap (the clearest drag-a-defender story); else "Next moment".
    try {
      await glide(page.getByRole('button', { name: 'Moments', exact: true }))
      const gap = page.locator('dialog[open] button.jump', { hasText: /gap/i }).first()
      await gap.waitFor({ timeout: 4000 })
      await pause(1200)
      await glide(gap)
    } catch {
      await page.keyboard.press('Escape')
      await glide(page.getByRole('button', { name: /Next moment/ }))
    }
    moment = await (await res).json()
    log('  moment', moment.moment_id, '-', moment.title)
    await page.locator('.beat-dots, .beats').first().waitFor({ timeout: 30000 })
    await pause(10000)
  })

  await step('why drawer', async () => {
    const why = page.locator('.caption').getByRole('button', { name: /Why\?/ })
    await glide(why)
    await page.locator('dialog[open]').waitFor()
    await page.locator('dialog[open] pre').first().waitFor({ timeout: 4000 }).catch(() => {})
    await pause(5500)
    const close = page.getByRole('button', { name: 'Close evidence' })
    if (await close.isVisible().catch(() => false)) await glide(close)
    else await page.keyboard.press('Escape')
    await pause(800)
  })

  await step('switch to 2D for the drag', async () => {
    if (await page.locator('canvas.broadcast').isVisible()) {
      await page.keyboard.press('t')
      await page.locator('canvas.broadcast').waitFor({ state: 'hidden', timeout: 5000 })
    }
    await pause(1500)
  })

  await step('drag a defender -> what-if', async () => {
    const f = moment?.facts || {}
    const players = moment?.freeze_frame?.players || []
    const team = id => players.find(p => p.id === id)?.team
    const refs = [...new Set((moment?.beats || []).flatMap(b => b.draw || []).flatMap(d => d.refs || []))].filter(id => id !== '#B')
    // Defending side: from the moment facts, else the team without the ball (nearest player to the ball attacks).
    const ball = moment?.freeze_frame?.ball || { x: 52.5, y: 34 }
    const dist = (p, q) => Math.hypot(p.x - q.x, p.y - q.y)
    const carrier = [...players].sort((a, b) => dist(a, ball) - dist(b, ball))[0]
    // The story's refs mostly name the out-of-possession side (the split back line, the pressers).
    const count = t => refs.filter(id => team(id) === t).length
    const byRefs = count('home') === count('away') ? null : count('home') > count('away') ? 'home' : 'away'
    const defending = f.defending || f.losing || f.pressing || byRefs || (carrier ? (carrier.team === 'home' ? 'away' : 'home') : 'away')
    log(`  ball ${ball.x},${ball.y} carrier ${carrier?.id}/${carrier?.team} refs ${refs.join(' ')} defending ${defending}`)
    const near = (team, from, skip) => players.filter(p => p.team === team && p.id !== skip && !/GK|keeper/i.test(p.position || ''))
      .sort((a, b) => dist(a, from) - dist(b, from))[0]?.id
    // Prefer a drawing that links two defenders (the split pair): drag one toward the other to close the gap.
    const pair = (moment?.beats || []).flatMap(b => b.draw || []).map(d => (d.refs || []).filter(id => team(id) === defending)).find(r => r.length >= 2)
    const defenders = pair || refs.filter(id => team(id) === defending)
    const mover = defenders[0] || near(defending, ball)
    const moverP = players.find(p => p.id === mover) || ball
    const toward = defenders[1] || refs.find(id => team(id) !== defending) || near(defending, moverP, mover)
    const a = await page.locator(`[data-player="${mover}"] .disc`).boundingBox()
    const b = toward ? await page.locator(`[data-player="${toward}"] .disc`).boundingBox() : null
    const ax = a.x + a.width / 2, ay = a.y + a.height / 2
    const [bx, by] = b ? [b.x + b.width / 2, b.y + b.height / 2] : [ax, ay + 60]
    const k = Math.min(0.45, 90 / Math.max(1, Math.hypot(bx - ax, by - ay)))
    log(`  moving ${mover} toward ${toward || 'centre'}`)
    await page.mouse.move(ax, ay, { steps: 20 }); await pause(500)
    await page.mouse.down()
    await page.mouse.move(ax + (bx - ax) * k, ay + (by - ay) * k, { steps: 30 }); await pause(300)
    await page.mouse.up()
    await page.locator('progress[aria-label="Simulating futures"]').waitFor({ timeout: 5000 }).catch(() => {})
    await page.locator('.compare').waitFor({ timeout: 75000 })
    await pause(3500)
    const compare = page.locator('.compare button')
    await glide(compare.first()); await pause(2500)
    await glide(compare.last()); await pause(3500)
    await glide(page.getByRole('button', { name: /Reset move/ }))
    await pause(1200)
  })

  await step('tap a player -> Player Monitor + forecast', async () => {
    const players = moment?.freeze_frame?.players || []
    const refs = [...new Set((moment?.beats || []).flatMap(b => b.draw || []).flatMap(d => d.refs || []))]
    // Prefer the attacker in the story (e.g. the runner), falling back to any referenced player.
    const first = players.find(p => p.id === refs[0])?.team
    const pick = refs.find(id => /^#P/.test(id) && players.find(p => p.id === id)?.team !== first) || refs.find(id => /^#P/.test(id)) || players[0]?.id
    await glide(page.locator(`[data-player="${pick}"] .disc`), false)
    await page.mouse.down(); await pause(80); await page.mouse.up()
    const monitor = page.locator('section.monitor, [aria-label="Player monitor"]').first()
    await monitor.waitFor()
    await monitor.locator('.gauge, .stats').first().waitFor({ timeout: 30000 }).catch(() => {})
    await pause(4000)
    const scroller = page.locator('aside .scroll')
    for (let i = 0; i < 6; i++) { await scroller.evaluate(el => el.scrollBy({ top: 140, behavior: 'smooth' })); await pause(900) }
    const forecast = page.locator('svg.forecast')
    if (await forecast.count()) { await forecast.scrollIntoViewIfNeeded(); await glide(forecast, false) }
    await pause(3000)
  })

  const closeMonitor = async () => {
    for (const name of ['Close answer', 'Close player monitor']) {
      const b = page.getByRole('button', { name })
      if (await b.isVisible().catch(() => false)) { await glide(b); await pause(500) }
    }
  }

  await step('ask a question', async () => {
    // 1) With PLAYER_ASK=1: the Player Monitor's own "Ask about <player>" box (needs /api/player/{id}/ask).
    let answered = false
    const box = page.locator('section.ask input').first()
    if (process.env.PLAYER_ASK && await box.isVisible().catch(() => false)) {
      await box.scrollIntoViewIfNeeded()
      await glide(box)
      await box.pressSequentially(PLAYER_QUESTION, { delay: 35 })
      await pause(400)
      await page.keyboard.press('Enter')
      const done = page.locator('.ask-sheet .ask-say, .ask-sheet .ask-answer, .ask-sheet .ask-error').first()
      answered = await done.waitFor({ timeout: 45000 }).then(async () => !(await page.locator('.ask-sheet .ask-error').count()) &&
        !(await page.locator('.ask-sheet .ask-badge', { hasText: /synthetic/i }).count())).catch(() => false)
      log(`  player ask answered: ${answered}`)
      if (answered) await pause(9000)
    }
    await closeMonitor()
    if (answered) return
    // 2) The "Ask the gaffer" tab: question -> code in a Modal Sandbox -> answer.
    await glide(page.locator('nav.tabs').getByRole('button', { name: /Ask/ }).first())
    const input = page.getByRole('textbox', { name: 'Ask the gaffer' })
    await glide(input)
    await input.pressSequentially(QUESTION, { delay: 35 })
    await pause(400)
    await glide(page.getByRole('button', { name: 'Send question' }))
    await page.locator('aside .answer, aside [role="alert"]').first().waitFor({ timeout: 90000 })
    await pause(4000)
    const code = page.locator('aside summary', { hasText: /code/i }).first()
    if (await code.count()) { await glide(code); await pause(4000) }
  })

  await step('video view', async () => {
    await closeMonitor()
    // The Video switch has lived in the side tabs and in the header nav; take whichever is visible.
    const videoButton = page.getByRole('button', { name: 'Video', exact: true })
    const n = await videoButton.count()
    let target = null
    for (let i = 0; i < n && !target; i++) if (await videoButton.nth(i).isVisible()) target = videoButton.nth(i)
    await glide(target || page.locator('a, button', { hasText: /^Video$/ }).first())
    await page.waitForFunction(() => document.querySelector('.film video')?.readyState >= 2, null, { timeout: 10000 }).catch(() => {})
    const play = page.getByRole('button', { name: 'Play clip' })
    if (await play.isVisible().catch(() => false)) await glide(play)
    await pause(11000)
  })

  const video = page.video()
  await context.close()
  // Only a clean take replaces demo.webm; a take with skipped steps or page errors goes to demo-partial.webm.
  const out = join(here, failures.length ? 'demo-partial.webm' : 'demo.webm')
  rmSync(out, { force: true })
  renameSync(await video.path(), out)
  saved = true
  log(`saved ${out}${failures.length ? `  (issues: ${[...new Set(failures)].join(', ')})` : ''}`)
  process.exitCode = failures.length ? 1 : 0
} finally {
  await browser.close()
  if (server) await server.close()
  if (saved) rmSync(videoDir, { recursive: true, force: true })
  else if (existsSync(videoDir)) console.log('partial recording left in', videoDir, readdirSync(videoDir))
}
