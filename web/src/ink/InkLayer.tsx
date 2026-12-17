import { memo, useEffect, useLayoutEffect, useReducer, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { CSSProperties, PointerEvent as RPointerEvent } from 'react'
import { Eraser as EraserIcon, Pencil, Trash2 } from 'lucide-react'
import '@fontsource/caveat/latin-700.css'
import './ink.css'
import { along, build, zig } from './geometry'
import { applyH, fitH, invertH } from './homography'
import type { Anchor, Box, Geo } from './geometry'
import { Rng, bounds, hash, passSeed } from './rough'
import type { Pt } from './rough'
import { kindOf, toneOf } from './types'
import type { DrawObject, InkKind, InkLayerProps, InkTone, InkWord } from './types'

const WORD_S = 0.28      // silent pace: seconds per word
const SWEEP_MS = 450     // one eraser pass over one mark
const AUDIO_WAIT_MS = 1500
const FONT = '700 19px Caveat, Kalam, cursive'

// ---- label measuring -------------------------------------------------------
let ctx: CanvasRenderingContext2D | null | undefined
const widths = new Map<string, number>()
let fontRev = 0
function measure(s: string) {
  let v = widths.get(s)
  if (v == null) {
    if (ctx === undefined) ctx = document.createElement('canvas').getContext('2d')
    if (ctx) { ctx.font = FONT; v = ctx.measureText(s).width } else v = s.length * 8
    widths.set(s, v)
  }
  return v
}

// ---- model -----------------------------------------------------------------
type Item = {
  uid: number; key: string; raw: DrawObject; kind: InkKind; tone: InkTone; seed: number
  at: number | null; num?: number
  status: 'pending' | 'drawn' | 'erasing' | 'fading'
  geo: Geo | null; sig: string; delay: number; eraseAt: number; ep: number; settled?: boolean
  render?: () => void
}
type Stroke = { id: number; px: Pt[]; m: Pt[] | null; tone: InkTone; seed: number }
type Wipe = { start: number; box: Box; u: number }
type State = {
  items: Item[]; w: number; h: number; uid: number
  t: number; last: number; begin: number; wi: number; breathUntil: number; beat: string
  strokes: Stroke[]; live: Stroke | null; wipe: Wipe | null
  H: number[] | null; Hinv: number[] | null; hsig: string
}

// Identity of a mark. Labels and points are left out on purpose: they may be recomputed
// while play runs, and a changed label must update the mark, not rub it out and redraw it.
function keyOf(m: DrawObject) {
  return m.id ?? [m.kind ?? m.type, m.refs?.join(','), m.why_id, m.at_word].join(';')
}

// Survives remounts: marks that are already on screen, and where each beat's silent clock got to.
// A layer that is unmounted and mounted again within a few seconds shows its marks as they were,
// without replaying them. After that the beat counts as a new viewing and draws again.
const SETTLED_MS = 5000
const settled = new Map<string, number>()
const clocks = new Map<string, { t: number; wall: number }>()

function metres(it: Item, p: InkLayerProps): { pts: Pt[]; ref: boolean[] } {
  const raw = it.raw, pts: Pt[] = [], ref: boolean[] = []
  const points = (raw.points ?? []).filter(q => q.length >= 2 && isFinite(q[0]) && isFinite(q[1])).map(q => [q[0], q[1]] as Pt)
  const free = (list: Pt[]) => { for (const q of list) { pts.push(q); ref.push(false) } }
  if (it.kind === 'line' && points.length >= 2) free(points)
  else if (it.kind === 'zone' && points.length === 2) {
    const [a, b] = points
    free([a, [b[0], a[1]], b, [a[0], b[1]]])
  } else if (it.kind === 'zone' && points.length > 2) free(points)
  else {
    for (const id of raw.refs ?? []) {
      const q = p.playerPos(id)
      if (q && isFinite(q[0]) && isFinite(q[1])) { pts.push([q[0], q[1]]); ref.push(true) }
    }
    free(points)
  }
  return { pts, ref }
}

function project(it: Item, p: InkLayerProps, S: State): { A: Anchor[]; sig: string; label?: string } | null {
  const { pts, ref } = metres(it, p)
  if (!pts.length) return null
  const A: Anchor[] = []
  let sig = `${S.w}x${S.h}f${fontRev}r${p.ringMetres ?? ''}l${it.raw.label ?? ''}`
  for (let i = 0; i < pts.length; i++) {
    const [mx, my] = pts[i]
    const o = p.toScreen(mx, my), ax = p.toScreen(mx + 1, my), ay = p.toScreen(mx, my + 1)
    if (!isFinite(o[0]) || !isFinite(o[1])) continue
    const sx = Math.hypot(ax[0] - o[0], ax[1] - o[1]) || 1, sy = Math.hypot(ay[0] - o[0], ay[1] - o[1]) || 1
    A.push({ x: o[0], y: o[1], sx, sy, ref: ref[i] })
    sig += `;${o[0].toFixed(1)},${o[1].toFixed(1)},${sx.toFixed(2)},${sy.toFixed(2)}`
  }
  let label = it.raw.label
  if (it.kind === 'gap' && !label?.trim() && pts.length >= 2) {
    label = `${Math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]).toFixed(1)} m`
    sig += label
  }
  return A.length ? { A, sig, label } : null
}

// ---- homography (keeps fan ink on the grass when the camera moves) ----------
const CORNERS: Pt[] = [[0, 0], [105, 0], [105, 68], [0, 68]]
const PROBES: Pt[] = [[52.5, 34], [22, 50], [84, 15]]

function fanPath(pts: Pt[], seed: number, pass: number) {
  if (!pts.length) return ''
  const rng = new Rng(passSeed(seed, pass)), j = pass ? 1.1 : 0
  const q = pts.map(p => [p[0] + (j && rng.jitter(j)), p[1] + (j && rng.jitter(j))])
  const n = (v: number) => v.toFixed(1)
  if (q.length === 1) return `M${n(q[0][0])} ${n(q[0][1])}l0.1 0`
  let d = `M${n(q[0][0])} ${n(q[0][1])}`
  for (let i = 1; i < q.length - 1; i++) d += `Q${n(q[i][0])} ${n(q[i][1])} ${n((q[i][0] + q[i + 1][0]) / 2)} ${n((q[i][1] + q[i + 1][1]) / 2)}`
  const e = q[q.length - 1]
  return d + `L${n(e[0])} ${n(e[1])}`
}

// ---- views -----------------------------------------------------------------
function EraserGlyph({ pts, u }: { pts: Pt[]; u: number }) {
  if (u <= 0.001 || u >= 0.999 || pts.length < 2) return null
  const { p, dx } = along(pts, u)
  const lean = dx >= 0 ? 8 : -8, jig = Math.sin(u * 90) * 1.4
  return <g className="ink-eraser" opacity={Math.min(1, u * 14, (1 - u) * 14)}>
    {[0, 1, 2].map(k => {
      const q = along(pts, Math.max(0, u - (k + 1) * 0.035)).p
      return <circle key={k} cx={q[0] + k * 1.5} cy={q[1] + 5 + k * 2.5} r={1.6 - k * 0.3} fill="#e76a8c" opacity={0.55 - k * 0.15}/>
    })}
    <g transform={`translate(${(p[0] + 15.6).toFixed(1)} ${(p[1] - 9 + jig).toFixed(1)}) rotate(${-30 + lean})`}>
      <rect x={-18} y={-9} width={36} height={18} rx={5} fill="#ff8fab"/>
      <path d="M2 -9h11a5 5 0 0 1 5 5v8a5 5 0 0 1 -5 5h-11z" fill="#f4f7ff"/>
      <rect x={2} y={-2} width={16} height={4} fill="#4f7df3"/>
      <rect x={-18} y={-9} width={36} height={18} rx={5} fill="none" stroke="#000" strokeOpacity={0.3}/>
    </g>
  </g>
}

function ZigMask({ id, box, u, w, h }: { id: string; box: Box; u: number; w: number; h: number }) {
  const z = zig(box)
  // The mask only covers the mark's own box, so a wipe never rasterises the whole layer.
  const x = Math.max(box[0] - 16, 0), y = Math.max(box[1] - 16, 0)
  const mw = Math.max(Math.min(box[2] + 16, w) - x, 1), mh = Math.max(Math.min(box[3] + 16, h) - y, 1)
  return <mask id={id} maskUnits="userSpaceOnUse" x={x} y={y} width={mw} height={mh}>
    <rect x={x} y={y} width={mw} height={mh} fill="#fff"/>
    <polyline points={z.pts.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')} fill="none" stroke="#000" strokeWidth={z.width}
      strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray="1 2" strokeDashoffset={1 - u}/>
  </mask>
}

type MarkProps = { it: Item; status: Item['status']; w: number; h: number; uidBase: string; dim: HTMLElement | null; live: boolean; onPick: (it: Item) => void }
const MarkView = memo(function MarkView({ it, status, w, h, uidBase, dim, live, onPick }: MarkProps) {
  const [, force] = useReducer((x: number) => x + 1, 0)
  useLayoutEffect(() => { it.render = force; return () => { it.render = undefined } }, [it])
  const g = it.geo
  if (!g) return null
  const id = `${uidBase}-${it.uid}`
  const erasing = status === 'erasing'
  const masked = erasing && it.ep > 0   // each mark gets its mask only when its own wipe starts
  const breathes = it.kind !== 'spotlight' && it.kind !== 'badge' && (it.kind === 'ring' || it.tone === 'key')
  const tilt = new Rng(it.seed + 7).range(-2, 2)
  const style = { '--d': `${it.delay}s`, '--ox': `${g.cx.toFixed(1)}px`, '--oy': `${g.cy.toFixed(1)}px`, '--ph': `${-(it.seed % 7) * 0.37}s` } as CSSProperties
  const name = [it.kind, it.raw.label, it.raw.refs?.join(' ')].filter(Boolean).join(' ')
  return <g className={`ink-mark ink-${it.kind} ink-t-${it.tone}${breathes ? ' ink-breathes' : ''}${status === 'fading' ? ' ink-fading' : ''}${erasing ? ' ink-erasing' : ''}${it.settled ? ' ink-settled' : ''}`}
    style={style} data-ink={it.kind} data-why={it.raw.why_id} role={live ? 'button' : undefined} tabIndex={live && !erasing ? 0 : undefined} aria-label={live ? `Why: ${name}` : undefined}
    onClick={e => { e.stopPropagation(); onPick(it) }}
    onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); onPick(it) } }}>
    {masked && <ZigMask id={id} box={g.box} u={it.ep} w={w} h={h}/>}
    <g mask={masked ? `url(#${id})` : undefined}>
      {/* The dim is its own HTML layer, so the strokes above it repaint without it. */}
      {g.spot && dim && createPortal(<div className={`ink-dim${status === 'fading' ? ' ink-fading' : ''}${it.settled ? ' ink-settled' : ''}`} style={{
        background: `radial-gradient(${(g.spot.rx * 1.3).toFixed(1)}px ${(g.spot.ry * 1.3).toFixed(1)}px at ${g.spot.cx.toFixed(1)}px ${g.spot.cy.toFixed(1)}px, rgba(2,6,13,0) 60%, rgba(2,6,13,.58) 100%)`,
      }}/>, dim)}
      {g.spot && <ellipse className="ink-spot-rim" cx={g.spot.cx} cy={g.spot.cy} rx={g.spot.rx} ry={g.spot.ry}/>}
      {g.hatch && <path className="ink-hatch" d={g.hatch}/>}
      {g.p0 && <g className="ink-strokes">
        <path className="ink-glow" d={g.p0}/>
        <path className="ink-under" d={g.p0} pathLength={1}/>
        <path className="ink-p0" d={g.p0} pathLength={1}/>
        <path className="ink-p1" d={g.p1} pathLength={1}/>
      </g>}
      {g.p0 && g.start && <circle className="ink-dot" cx={g.start[0]} cy={g.start[1]} r={4.5}/>}
      {g.badge && <g transform={`translate(${g.badge.x.toFixed(1)} ${g.badge.y.toFixed(1)}) scale(${g.badge.s})`}>
        <g className="ink-badge ink-pop"><circle r={12}/><text y={5}>{g.badge.text}</text></g>
      </g>}
      {g.label && <g transform={`translate(${g.label.x.toFixed(1)} ${g.label.y.toFixed(1)}) rotate(${tilt.toFixed(2)}) scale(${g.label.s})`}>
        <g className="ink-pill ink-pop">
          <rect x={-g.label.w / g.label.s / 2} y={-12.5} width={g.label.w / g.label.s} height={25} rx={9}/>
          <text y={6}>{g.label.text}</text>
        </g>
      </g>}
    </g>
    {!erasing && g.hit && <path className="ink-hit" d={g.hit}/>}
    {erasing && <EraserGlyph pts={zig(g.box).pts} u={it.ep}/>}
  </g>
})

const PEN_TONES: InkTone[] = ['key', 'bad', 'good']
let layers = 0

export function InkLayer(props: InkLayerProps) {
  const { marks, penEnabled, onMarkClick, className } = props
  const root = useRef<HTMLDivElement>(null)
  const svg = useRef<SVGSVGElement>(null)
  const [dim, setDim] = useState<HTMLDivElement | null>(null)
  const livePath = useRef<SVGGElement>(null)
  const cursor = useRef<SVGCircleElement>(null)
  const latest = useRef(props)
  latest.current = props
  const [, bump] = useReducer((x: number) => x + 1, 0)
  const [base] = useState(() => `ink${++layers}`)
  const [tool, setTool] = useState<'pen' | 'eraser'>('pen')
  const [penTone, setPenTone] = useState<InkTone>('key')
  const S = useRef<State>({
    items: [], w: 0, h: 0, uid: 0, t: 0, last: 0, begin: 0, wi: -2, breathUntil: 0, beat: '',
    strokes: [], live: null, wipe: null, H: null, Hinv: null, hsig: '',
  }).current

  // Size of the box we draw in.
  useLayoutEffect(() => {
    const el = root.current!
    const read = () => {
      const r = el.getBoundingClientRect()
      if (Math.abs(r.width - S.w) > 0.5 || Math.abs(r.height - S.h) > 0.5) { S.w = r.width; S.h = r.height; bump() }
    }
    read()
    const ro = new ResizeObserver(read)
    ro.observe(el)
    return () => ro.disconnect()
  }, [S])

  useEffect(() => {
    let on = true
    document.fonts?.load(FONT).then(() => { if (on) { widths.clear(); fontRev++; bump() } }).catch(() => {})
    return () => { on = false }
  }, [])

  // A new set of marks: the old ones are rubbed out, the new ones wait for their word.
  const frozen = props.frozen !== false
  const beatKey = props.beatKey ?? ''
  const sig = `${frozen ? 1 : 0}|${beatKey}|${marks.map(keyOf).join('|')}`
  const wsig = props.words?.map(w => w.w ?? w.word ?? '').join(' ') ?? ''
  const prev = useRef({ sig: '', wsig: '' })
  useLayoutEffect(() => {
    const now = performance.now()
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches
    const seen = new Map<string, number>()
    let badges = 0
    // Nothing is drawn during live play: marks exist only while the picture is frozen.
    const next = (frozen ? latest.current.marks : []).map(m => {
      let key = keyOf(m)
      const n = seen.get(key) ?? 0
      seen.set(key, n + 1)
      if (n) key += `#${n}`
      if (beatKey) key = `${beatKey}|${key}`
      const kind = kindOf(m)
      if (kind === 'badge') badges++
      return { key, m, kind, num: kind === 'badge' && m.number == null && !m.label?.trim() ? badges : m.number }
    })
    const keys = new Set(next.map(n => n.key))
    const old = new Map(S.items.filter(i => i.status === 'pending' || i.status === 'drawn').map(i => [i.key, i]))
    const leaving = S.items.filter(i => i.status === 'drawn' && !keys.has(i.key))
    const step = Math.min(140, 600 / Math.max(leaving.length, 1))
    let k = 0
    for (const it of leaving) {
      settled.delete(it.key)
      // On Continue the ink fades out once; between beats the eraser rubs it out.
      if (!frozen || it.kind === 'spotlight' || reduce || !it.geo) { it.status = 'fading'; it.eraseAt = now }
      else { it.status = 'erasing'; it.eraseAt = now + 30 + k++ * step; it.ep = 0 }
    }
    // A mark that comes straight back (a flicker in the parent's list) is kept, not redrawn.
    for (const it of S.items) if ((it.status === 'erasing' || it.status === 'fading') && keys.has(it.key) && !old.has(it.key) && it.geo) {
      it.status = 'drawn'; it.ep = 0; it.settled = true; settled.set(it.key, now); old.set(it.key, it)
    }
    const fresh = !next.some(n => old.has(n.key))
    S.items = [
      ...S.items.filter(i => i.status === 'erasing' || i.status === 'fading'),
      ...next.map(n => {
        const had = old.get(n.key)
        if (had) { had.raw = n.m; return had }
        const it: Item = {
          uid: ++S.uid, key: n.key, raw: n.m, kind: n.kind, tone: toneOf(n.m), seed: hash(n.key),
          at: typeof n.m.at_word === 'number' && isFinite(n.m.at_word) ? n.m.at_word : null, num: n.num,
          status: 'pending', geo: null, sig: '', delay: 0, eraseAt: 0, ep: 0,
        }
        // Already drawn before a remount: show it as it was, never replay it.
        if (now - (settled.get(n.key) ?? -Infinity) < SETTLED_MS) { it.status = 'drawn'; it.settled = true }
        return it
      }),
    ]
    if (fresh || prev.current.wsig !== wsig) {
      S.beat = `${sig}~${wsig}`
      // The same beat seen a moment ago (a remount) carries on from where its clock was.
      const was = frozen ? clocks.get(S.beat) : undefined
      S.t = was && now - was.wall < 3000 ? was.t : 0
      S.begin = now; S.wi = -2
      if (!frozen) clocks.clear()
    }
    prev.current = { sig, wsig }
    bump()
  }, [sig, wsig, frozen, beatKey, S])

  // One loop: the word clock, marks firing, players followed, erasers moved.
  useEffect(() => {
    let raf = 0, cost = 0, frames = 0, stamp = 0
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick)
      const t0 = performance.now()
      work(now)
      // Average cost of one ink frame in ms, for profiling: read it from data-ink-ms.
      cost += performance.now() - t0
      if (++frames >= 60 || now - stamp > 1000) { if (root.current) root.current.dataset.inkMs = (cost / frames).toFixed(2); cost = 0; frames = 0; stamp = now }
    }
    const work = (now: number) => {
      const p = latest.current
      const dt = Math.min((now - (S.last || now)) / 1000, 0.1)
      S.last = now
      if (!S.w || !S.h) return
      const audio = p.audio ?? null
      const words: InkWord[] | null = p.words?.length ? p.words : null
      const still = !audio && !words && !p.playing
      const heard = !!audio && (!audio.paused || audio.currentTime > 0)
      let wi = -1, started = still
      if (still) wi = Infinity
      else {
        let t = S.t
        if (heard) t = audio!.currentTime
        else if (p.playing && (!audio || now - S.begin > AUDIO_WAIT_MS)) t = S.t += dt
        started = heard || S.t > 0
        if (started) {
          const timed = heard && words && words.every(w => typeof (w.start ?? w.start_s) === 'number')
          if (timed) { for (let i = 0; i < words!.length; i++) { if ((words![i].start ?? words![i].start_s)! <= t + 0.03) wi = i; else break } }
          else wi = Math.floor(t / WORD_S)
        }
      }
      if (S.t > 0 && S.beat) clocks.set(S.beat, { t: S.t, wall: now })
      if (wi !== S.wi) { S.wi = wi; if (wi >= 0 && isFinite(wi)) p.onWord?.(wi) }

      let changed = false, n = 0
      for (const it of S.items) {
        if (it.status !== 'pending') continue
        if (it.at == null ? !started : wi < it.at) continue
        it.status = 'drawn'; it.delay = n++ * 0.12; changed = true
        settled.set(it.key, now)
        S.breathUntil = now + 12000
      }
      // Marks breathe while the pundit talks, and for a few seconds after each new mark.
      root.current?.classList.toggle('ink-talking', !!p.playing || (!!audio && !audio.paused && !audio.ended) || now < S.breathUntil)
      const env = { w: S.w, h: S.h, k: S.w < 520 ? 0.85 : S.w > 1800 ? 1.15 : 1, fs: S.w < 520 ? 0.8 : 1, ring: p.ringMetres && p.ringMetres > 0 ? p.ringMetres : 2.5, measure }
      // Where the beat's ink is, so brackets and line labels open away from it.
      const shown = S.items.filter(it => it.status === 'pending' || it.status === 'drawn').map(it => ({ it, r: project(it, p, S) }))
      let tx = 0, ty = 0, tn = 0
      for (const { it, r } of shown) if (r && it.kind !== 'spotlight') for (const a of r.A) { tx += a.x; ty += a.y; tn++ }
      for (const { it, r } of shown) {
        if (it.status === 'pending' || !r) continue
        let avoid: Pt | null = null
        if (it.kind === 'gap' || it.kind === 'line') {
          const own = r.A.length, n = tn - own
          if (n > 0) avoid = [(tx - r.A.reduce((s, a) => s + a.x, 0)) / n, (ty - r.A.reduce((s, a) => s + a.y, 0)) / n]
        }
        const sig = avoid ? `${r.sig}a${Math.round(avoid[0] / 40)},${Math.round(avoid[1] / 40)}` : r.sig
        if (sig === it.sig) continue
        const g = build(it.kind, r.A, it.seed, env, { label: r.label, number: it.num, avoid })
        if (!g) continue
        it.sig = sig; it.geo = g; it.render?.()
      }
      for (const it of S.items) {
        if (it.status !== 'erasing' && it.status !== 'fading') continue
        const r = project(it, p, S)
        if (!r || r.sig === it.sig || it.kind === 'gap' || it.kind === 'line') continue
        const g = build(it.kind, r.A, it.seed, env, { label: r.label, number: it.num })
        if (g) { it.sig = r.sig; it.geo = g; it.render?.() }
      }
      for (const it of S.items) {
        if (it.status === 'erasing') {
          const u = (now - it.eraseAt) / SWEEP_MS
          if (u >= 1) { it.status = 'fading'; it.eraseAt = -1e9; changed = true }
          else { const e = u <= 0 ? 0 : u < 0.5 ? 2 * u * u : 1 - 2 * (1 - u) * (1 - u); if (e !== it.ep) { it.ep = e; it.render?.() } }
        }
      }
      const keep = S.items.filter(it => !(it.status === 'fading' && now - it.eraseAt > 380))
      if (keep.length !== S.items.length) { S.items = keep; changed = true }

      // Fan ink: keep it on the grass, and run the clear sweep.
      if (S.strokes.length || p.penEnabled) {
        const c = CORNERS.map(q => { const s = p.toScreen(q[0], q[1]); return [s[0], s[1]] as Pt })
        const hs = c.map(q => `${q[0].toFixed(1)},${q[1].toFixed(1)}`).join(';')
        if (hs !== S.hsig) {
          S.hsig = hs
          let H = c.every(q => isFinite(q[0]) && isFinite(q[1])) ? fitH(CORNERS, c) : null
          if (H && !PROBES.every(q => { const a = applyH(H!, q), b = p.toScreen(q[0], q[1]); return Math.hypot(a[0] - b[0], a[1] - b[1]) < 1.5 })) H = null
          S.H = H; S.Hinv = H && invertH(H)
          if (H) for (const s of S.strokes) if (s.m) s.px = s.m.map(q => applyH(H!, q))
          changed = true
        }
      }
      if (S.wipe) {
        const u = (now - S.wipe.start) / 620
        if (u >= 1) { S.wipe = null; S.strokes = [] } else S.wipe.u = u < 0.5 ? 2 * u * u : 1 - 2 * (1 - u) * (1 - u)
        changed = true
      }
      if (changed) bump()
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [S])
  // On unmount, note what was on screen. A layout cleanup runs before a replacement layer mounts,
  // so the new one sees these marks as already drawn.
  useLayoutEffect(() => () => {
    const now = performance.now()
    for (const it of S.items) if (it.status === 'drawn') settled.set(it.key, now)
  }, [S])

  // ---- fan pen ----
  const local = (e: RPointerEvent): Pt => { const r = svg.current!.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
  const drawLive = () => {
    const s = S.live, g = livePath.current
    if (!g) return
    const d0 = s ? fanPath(s.px, s.seed, 0) : '', d1 = s ? fanPath(s.px, s.seed, 1) : ''
    g.children[0].setAttribute('d', d0); g.children[1].setAttribute('d', d0); g.children[2].setAttribute('d', d1)
    g.setAttribute('class', `ink-mark ink-static ink-t-${s?.tone ?? penTone}`)
  }
  const rub = (q: Pt) => {
    const hit = (s: Stroke) => s.px.some((a, i) => {
      if (Math.hypot(a[0] - q[0], a[1] - q[1]) < 16) return true
      const b = s.px[i + 1]
      if (!b) return false
      const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy
      const t = l ? Math.min(Math.max(((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / l, 0), 1) : 0
      return Math.hypot(a[0] + dx * t - q[0], a[1] + dy * t - q[1]) < 16
    })
    const left = S.strokes.filter(s => !hit(s))
    if (left.length !== S.strokes.length) { S.strokes = left; bump() }
  }
  const down = (e: RPointerEvent<SVGSVGElement>) => {
    if (!penEnabled || S.wipe || (e.pointerType === 'mouse' && e.button !== 0)) return
    e.preventDefault()
    e.currentTarget.setPointerCapture(e.pointerId)
    const q = local(e)
    if (tool === 'eraser') { S.live = { id: -1, px: [q], m: null, tone: penTone, seed: 0 }; rub(q) }
    else { S.live = { id: ++S.uid, px: [q], m: null, tone: penTone, seed: hash(`fan${S.uid}`) }; drawLive() }
  }
  const move = (e: RPointerEvent<SVGSVGElement>) => {
    if (!penEnabled) return
    const q = local(e)
    if (cursor.current) { cursor.current.setAttribute('cx', String(q[0])); cursor.current.setAttribute('cy', String(q[1])); cursor.current.style.opacity = e.pointerType === 'mouse' || S.live ? '1' : '0' }
    const s = S.live
    if (!s) return
    if (s.id < 0) return rub(q)
    const batch = e.nativeEvent.getCoalescedEvents?.() ?? []
    const r = svg.current!.getBoundingClientRect()
    for (const c of batch.length ? batch : [e.nativeEvent]) {
      const pt: Pt = [c.clientX - r.left, c.clientY - r.top], lastPt = s.px[s.px.length - 1]
      if (Math.hypot(pt[0] - lastPt[0], pt[1] - lastPt[1]) >= 3) s.px.push(pt)
    }
    drawLive()
  }
  const up = (e: RPointerEvent<SVGSVGElement>) => {
    const s = S.live
    if (!s) return
    S.live = null
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId)
    if (s.id >= 0) {
      if (S.Hinv) s.m = s.px.map(q => applyH(S.Hinv!, q))
      S.strokes = [...S.strokes, s]
    }
    drawLive()
    bump()
  }
  const clear = () => {
    const b = bounds(S.strokes.flatMap(s => s.px))
    if (!b) return
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { S.strokes = []; bump(); return }
    S.wipe = { start: performance.now(), box: [b[0] - 8, b[1] - 8, b[2] + 8, b[3] + 8], u: 0 }
    bump()
  }
  useEffect(() => { if (!penEnabled) { S.live = null; setTool('pen') } }, [penEnabled, S])

  const pick = useRef((it: Item) => latest.current.onMarkClick?.(it.raw)).current
  const { w, h } = S
  const k = w < 520 ? 0.85 : w > 1800 ? 1.15 : 1
  const wipe = S.wipe
  return <div ref={root} className={`ink-root${penEnabled ? ` ink-pen ink-tool-${tool}` : ''}${onMarkClick ? ' ink-clickable' : ''}${className ? ` ${className}` : ''}`}
    style={{ '--sw': `${(3.2 * k).toFixed(2)}px` } as CSSProperties}>
    <div ref={setDim} className="ink-dims"/>
    <svg ref={svg} className="ink-svg" width={w} height={h} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
      onPointerLeave={() => { if (cursor.current && !S.live) cursor.current.style.opacity = '0' }}>
      {w > 0 && S.items.filter(it => it.status !== 'pending' && it.kind === 'spotlight').map(it =>
        <MarkView key={it.uid} it={it} status={it.status} w={w} h={h} uidBase={base} dim={dim} live={!!onMarkClick && !penEnabled} onPick={pick}/>)}
      {w > 0 && S.items.filter(it => it.status !== 'pending' && it.kind !== 'spotlight').map(it =>
        <MarkView key={it.uid} it={it} status={it.status} w={w} h={h} uidBase={base} dim={dim} live={!!onMarkClick && !penEnabled} onPick={pick}/>)}
      {wipe && <ZigMask id={`${base}-wipe`} box={wipe.box} u={wipe.u} w={w} h={h}/>}
      <g className="ink-fan" mask={wipe ? `url(#${base}-wipe)` : undefined}>
        {S.strokes.map(s => {
          const d0 = fanPath(s.px, s.seed, 0)
          return <g key={s.id} className={`ink-mark ink-static ink-t-${s.tone}`}>
            <path className="ink-under" d={d0}/><path className="ink-p0" d={d0}/><path className="ink-p1" d={fanPath(s.px, s.seed, 1)}/>
          </g>
        })}
        <g ref={livePath} className={`ink-mark ink-static ink-t-${penTone}`}><path className="ink-under"/><path className="ink-p0"/><path className="ink-p1"/></g>
      </g>
      {wipe && <EraserGlyph pts={zig(wipe.box).pts} u={wipe.u}/>}
      {penEnabled && tool === 'eraser' && <circle ref={cursor} className="ink-rubber" r={16} cx={-99} cy={-99}/>}
    </svg>
    {penEnabled && <div className="ink-tools" role="toolbar" aria-label="Telestrator pen">
      <button type="button" aria-pressed={tool === 'pen'} aria-label="Pen" title="Pen" onClick={() => setTool('pen')}><Pencil size={18}/></button>
      <button type="button" aria-pressed={tool === 'eraser'} aria-label="Eraser" title="Eraser" onClick={() => setTool('eraser')}><EraserIcon size={18}/></button>
      <span className="ink-sep"/>
      {PEN_TONES.map(t => <button key={t} type="button" className={`ink-swatch ink-t-${t}`} aria-pressed={penTone === t} aria-label={`${t === 'key' ? 'White' : t === 'bad' ? 'Amber' : 'Green'} ink`}
        onClick={() => { setPenTone(t); setTool('pen') }}><i/></button>)}
      <span className="ink-sep"/>
      <button type="button" aria-label="Clear my drawing" title="Clear" disabled={!S.strokes.length || !!wipe} onClick={clear}><Trash2 size={18}/></button>
    </div>}
  </div>
}
