import { chromium, devices } from 'playwright'
import fs from 'node:fs'
import path from 'node:path'

export const BASE = process.env.APP_URL || 'http://localhost:5173'
export const LAUNCH = { headless: true, args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] }
export const VIEWPORTS = {
  '1440x900': { viewport: { width: 1440, height: 900 } },
  '1280x720': { viewport: { width: 1280, height: 720 } },
  '390x844': { ...devices['iPhone 13'], viewport: { width: 390, height: 844 } },
  '844x390': { ...devices['iPhone 13 landscape'], viewport: { width: 844, height: 390 } },
}
fs.mkdirSync('shots', { recursive: true })
fs.mkdirSync('results', { recursive: true })

export async function launch() { return chromium.launch(LAUNCH) }

// Attach listeners that record console errors, failed requests and request counts.
export function instrument(page) {
  const log = { console: [], pageerrors: [], failed: [], bad: [], counts: {}, requests: [] }
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') log.console.push(`[${m.type()}] ${m.text()}`.slice(0, 300)) })
  page.on('pageerror', e => log.pageerrors.push(String(e.stack || e.message).split(/\r?\n/).slice(0, 5).join(' | ').slice(0, 600)))
  page.on('requestfailed', r => log.failed.push(`${r.method()} ${r.url().slice(0, 160)} ${r.failure()?.errorText}`))
  page.on('response', r => { if (r.status() >= 400) log.bad.push(`${r.status()} ${r.request().method()} ${r.url().slice(0, 160)}`) })
  log.slow = []
  log.navs = []
  page.on('framenavigated', f => { if (f === page.mainFrame()) log.navs.push(new Date().toISOString().slice(11, 19) + ' ' + f.url().slice(0, 80)) })
  page.on('requestfinished', r => {
    const u = new URL(r.url()); if (!/^\/api\//.test(u.pathname) || u.pathname.includes('stream')) return
    const t = r.timing(); const ms = Math.round(t.responseEnd)
    if (ms > 1500) log.slow.push(`${ms} ms ${r.method()} ${u.pathname}`)
  })
  page.on('request', r => {
    const u = new URL(r.url())
    if (/^\/(api|mock)\//.test(u.pathname) || /speak|tts|elevenlabs|audio/i.test(u.pathname) || u.host.includes('modal.run')) {
      const key = u.pathname.replace(/\/(m|w)_[^/]+$/, '/:id').replace(/\/moment\/[^/]+$/, '/moment/:id').replace(/\/why\/[^/]+$/, '/why/:id')
      log.counts[key] = (log.counts[key] || 0) + 1
      log.requests.push(`${(performance.now() / 1000).toFixed(1)}s ${r.method()} ${u.pathname}${u.search}`.slice(0, 200))
    }
  })
  return log
}

export function stepper(name, page) {
  const steps = []
  let n = 0
  async function step(label, fn, { shot = true, timeout = 15000 } = {}) {
    const id = String(++n).padStart(2, '0')
    const file = `shots/${name}-${id}-${label.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}.png`
    const t0 = Date.now()
    let ok = true, note = ''
    try {
      note = (await Promise.race([fn(), new Promise((_, rej) => setTimeout(() => rej(Error('step timeout ' + timeout + 'ms')), timeout))])) ?? ''
    } catch (e) { ok = false; note = String(e.message).split('\n')[0].slice(0, 300) }
    if (shot) await page.screenshot({ path: file }).catch(() => {})
    const r = { id, label, ok, ms: Date.now() - t0, note: typeof note === 'string' ? note : JSON.stringify(note), shot: shot ? file : '' }
    steps.push(r)
    console.log(`${ok ? 'PASS' : 'FAIL'} ${id} ${label} (${r.ms} ms) ${r.note}`)
    return ok
  }
  return { step, steps }
}

// Measure frames per second and long frames over a window using rAF.
export async function fps(page, ms = 3000) {
  return page.evaluate(ms => new Promise(res => {
    const times = []
    const start = performance.now()
    function tick(t) { times.push(t); if (t - start < ms) requestAnimationFrame(tick); else done() }
    function done() {
      const d = times.slice(1).map((t, i) => t - times[i])
      const avg = d.reduce((a, b) => a + b, 0) / (d.length || 1)
      res({ fps: +(1000 / avg).toFixed(1), worst_ms: +Math.max(...d).toFixed(1), jank_frames: d.filter(x => x > 50).length, frames: d.length })
    }
    requestAnimationFrame(tick)
  }), ms)
}

// Layout audit: horizontal overflow, clipped text, elements off-screen, small touch targets, overlapping buttons.
export async function audit(page, { touch = false } = {}) {
  return page.evaluate(touch => {
    const out = { overflowX: document.documentElement.scrollWidth > innerWidth + 1, scrollW: document.documentElement.scrollWidth, innerW: innerWidth, clipped: [], offscreen: [], small: [], overlaps: [], lowContrast: [] }
    const vis = el => { const s = getComputedStyle(el); const r = el.getBoundingClientRect(); return s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05 && r.width > 0 && r.height > 0 }
    const desc = el => `${el.tagName.toLowerCase()}${el.className && typeof el.className === 'string' ? '.' + el.className.split(' ').filter(Boolean).join('.') : ''} "${(el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 40)}"`
    const controls = [...document.querySelectorAll('button, a, input, [role=button], [role=tab]')].filter(vis)
    for (const el of document.querySelectorAll('body *')) {
      if (!vis(el) || el.closest('svg') || el.tagName === 'CANVAS') continue
      const s = getComputedStyle(el)
      const hasText = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())
      if (hasText && (s.overflow === 'hidden' || s.overflowX === 'hidden' || s.textOverflow === 'ellipsis') && el.scrollWidth > el.clientWidth + 2) out.clipped.push(desc(el))
      const r = el.getBoundingClientRect()
      if (hasText && (r.right > innerWidth + 2 || r.left < -2) && s.position !== 'fixed') out.offscreen.push(desc(el) + ` x=${Math.round(r.left)}..${Math.round(r.right)}`)
    }
    for (const el of controls) {
      const r = el.getBoundingClientRect()
      if (touch && (r.width < 44 || r.height < 44) && el.type !== 'range') out.small.push(desc(el) + ` ${Math.round(r.width)}x${Math.round(r.height)}`)
    }
    for (let i = 0; i < controls.length; i++) for (let j = i + 1; j < controls.length; j++) {
      const a = controls[i].getBoundingClientRect(), b = controls[j].getBoundingClientRect()
      if (controls[i].contains(controls[j]) || controls[j].contains(controls[i])) continue
      const ix = Math.min(a.right, b.right) - Math.max(a.left, b.left), iy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)
      if (ix > 4 && iy > 4) {
        // only report if top-most at the overlap centre is one of them hiding the other
        const cx = Math.max(a.left, b.left) + ix / 2, cy = Math.max(a.top, b.top) + iy / 2
        const top = document.elementFromPoint(cx, cy)
        out.overlaps.push(`${desc(controls[i])} <> ${desc(controls[j])} (${Math.round(ix)}x${Math.round(iy)}; top=${top ? desc(top) : 'none'})`)
      }
    }
    // contrast of text vs. its first opaque background ancestor
    const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p[3] ?? 1 } }
    const lum = ({ r, g, b }) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b) }
    for (const el of document.querySelectorAll('body *')) {
      if (!vis(el) || el.closest('svg')) continue
      if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1)) continue
      const s = getComputedStyle(el); const fg = parse(s.color); if (!fg) continue
      let bg = null, p = el
      while (p && p !== document.documentElement) { const c = parse(getComputedStyle(p).backgroundColor); if (c && c.a > 0.6) { bg = c; break } p = p.parentElement }
      if (!bg) continue // over canvas / transparent: skip
      const op = +s.opacity
      const L1 = lum(fg), L2 = lum(bg); const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05)
      const size = parseFloat(s.fontSize)
      const need = size >= 18.66 || (size >= 14 && +s.fontWeight >= 700) ? 3 : 4.5
      if (ratio * Math.min(1, op * fg.a + 0.0001) < need && ratio < need + 0.01 || fg.a * op < 0.5) out.lowContrast.push(desc(el) + ` ratio=${ratio.toFixed(2)} alpha=${(fg.a * op).toFixed(2)} size=${size}`)
    }
    for (const k of ['clipped', 'offscreen', 'small', 'overlaps', 'lowContrast']) out[k] = [...new Set(out[k])].slice(0, 25)
    return out
  }, touch)
}

export async function text(page) { return page.evaluate(() => document.body.innerText) }

export function save(name, data) { fs.writeFileSync(path.join('results', name + '.json'), JSON.stringify(data, null, 2)) }
