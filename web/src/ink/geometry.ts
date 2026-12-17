import rough from 'roughjs'
import { Path, Rng, arrowHead, bentCurve, bounds, ellipse, line, passSeed, polygon } from './rough'
import type { Pt } from './rough'
import type { InkKind } from './types'

/** A projected point: pixels, plus pixels per pitch metre along x and y at that spot. */
export type Anchor = { x: number; y: number; sx: number; sy: number; ref: boolean }
export type Env = { w: number; h: number; k: number; fs: number; ring: number; measure: (s: string) => number }
export type Box = [number, number, number, number]
export type Geo = {
  p0: string; p1: string; hit: string
  box: Box; cx: number; cy: number
  start?: Pt
  label?: { x: number; y: number; w: number; s: number; text: string }
  spot?: { cx: number; cy: number; rx: number; ry: number }
  badge?: { x: number; y: number; s: number; text: string }
  hatch?: string
}

const gen = rough.generator()
const clamp = (v: number, a: number, b: number) => Math.min(Math.max(v, a), Math.max(a, b))

/** Ring radii round a player, flattened by the projection so it sits on the grass. */
export function ringR(a: Anchor, env: Env): [number, number] {
  const k = env.k
  const rx = clamp(env.ring * a.sx, Math.min(13, env.ring * 5.2) * k, 44 * k)
  return [rx, clamp(env.ring * a.sy, rx * 0.36, rx)]
}

function toward(a: Pt, b: Pt, d: number): Pt {
  const len = Math.hypot(b[0] - a[0], b[1] - a[1])
  if (len < 0.001 || d <= 0) return a
  const t = Math.min(d / len, 0.4)
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
}

function hull(pts: Pt[]): Pt[] {
  const s = [...pts].sort((a, b) => a[0] - b[0] || a[1] - b[1])
  const cross = (o: Pt, a: Pt, b: Pt) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
  const half = (list: Pt[]) => {
    const out: Pt[] = []
    for (const p of list) {
      while (out.length > 1 && cross(out[out.length - 2], out[out.length - 1], p) <= 0) out.pop()
      out.push(p)
    }
    out.pop()
    return out
  }
  return [...half(s), ...half(s.reverse())]
}

function ellipsePath(cx: number, cy: number, rx: number, ry: number) {
  const n = (v: number) => v.toFixed(1)
  return `M${n(cx - rx)} ${n(cy)}A${n(rx)} ${n(ry)} 0 1 0 ${n(cx + rx)} ${n(cy)}A${n(rx)} ${n(ry)} 0 1 0 ${n(cx - rx)} ${n(cy)}`
}

export function build(kind: InkKind, A: Anchor[], seed: number, env: Env, opt: { label?: string; number?: number; avoid?: Pt | null }): Geo | null {
  if (!A.length) return null
  const { w, h, k, fs } = env
  const pillW = (s: string) => (env.measure(s) + 20) * fs, pillH = 13 * fs
  const a0 = new Path(), a1 = new Path()
  const r0 = new Rng(passSeed(seed, 0)), r1 = new Rng(passSeed(seed, 1)), r = new Rng(seed)
  const both = (fn: (p: Path, rng: Rng) => void) => { fn(a0, r0); fn(a1, r1) }
  const P = A.map(a => [a.x, a.y] as Pt)
  const geo: Geo = { p0: '', p1: '', hit: '', box: [0, 0, 0, 0], cx: 0, cy: 0 }
  let text = opt.label?.trim() || ''
  let anchor: Box | null = null
  let at: Pt | null = null
  let extra: Box | null = null

  switch (kind) {
    case 'ring':
      for (const a of A) {
        const [rx, ry] = ringR(a, env)
        both((p, rng) => ellipse(p, a.x, a.y, rx, ry, rng))
      }
      break
    case 'arrow': {
      if (P.length < 2) return null
      const n = P.length
      const [rs] = ringR(A[0], env), [re] = ringR(A[n - 1], env)
      const s = A[0].ref ? toward(P[0], P[1], rs * 1.15) : P[0]
      const e = A[n - 1].ref ? toward(P[n - 1], P[n - 2], re * 1.25) : P[n - 1]
      const len = Math.hypot(e[0] - s[0], e[1] - s[1])
      const head = Math.min(18 * k, Math.max(len * 0.35, 6))
      if (n === 2) {
        const bend = r.range(0.1, 0.2) * r.sign()
        let c: Pt = s
        both((p, rng) => { c = bentCurve(p, s, e, bend, rng); arrowHead(p, e, c, head, rng) })
        const mx = (s[0] + 2 * c[0] + e[0]) / 4, my = (s[1] + 2 * c[1] + e[1]) / 4
        const nx = c[0] - (s[0] + e[0]) / 2, ny = c[1] - (s[1] + e[1]) / 2, nl = Math.hypot(nx, ny) || 1
        at = [mx + (nx / nl) * 18, my + (ny / nl) * 18]
      } else {
        const via = [s, ...P.slice(1, -1), e]
        both((p, rng) => {
          p.M(via[0][0] + rng.jitter(1.2), via[0][1] + rng.jitter(1.2))
          for (let i = 1; i < n - 1; i++) {
            const c = via[i], nx = via[i + 1]
            const end: Pt = i === n - 2 ? nx : [(c[0] + nx[0]) / 2, (c[1] + nx[1]) / 2]
            p.Q(c[0] + rng.jitter(1.5), c[1] + rng.jitter(1.5), end[0], end[1])
          }
          arrowHead(p, e, via[n - 2], head, rng)
        })
        const m = via[Math.floor(n / 2)]
        at = [m[0], m[1] + 20]
      }
      break
    }
    case 'line':
      if (P.length < 2) return null
      both((p, rng) => { for (let i = 0; i < P.length - 1; i++) line(p, P[i], P[i + 1], rng, 3, 1.4, i === 0, 2.5) })
      if (text) {
        // The label sits beside the middle of the line, not on a player.
        const m = along(P, 0.5), l = Math.hypot(m.dx, m.dy) || 1
        let nx = -m.dy / l, ny = m.dx / l
        if (nx < -0.01 || (Math.abs(nx) <= 0.01 && ny > 0)) { nx = -nx; ny = -ny }
        // Keep clear of the beat's other marks.
        if (opt.avoid && (opt.avoid[0] - m.p[0]) * nx + (opt.avoid[1] - m.p[1]) * ny > 0) { nx = -nx; ny = -ny }
        const reach = 12 + Math.abs(nx) * pillW(text) / 2 + Math.abs(ny) * pillH
        at = [m.p[0] + nx * reach, m.p[1] + ny * reach]
      }
      break
    case 'gap': {
      if (P.length < 2) return null
      const [ra] = ringR(A[0], env), [rb] = ringR(A[1], env)
      const s = A[0].ref ? toward(P[0], P[1], ra * 1.1) : P[0]
      const e = A[1].ref ? toward(P[1], P[0], rb * 1.1) : P[1]
      const len = Math.max(Math.hypot(e[0] - s[0], e[1] - s[1]), 0.001)
      const ux = (e[0] - s[0]) / len, uy = (e[1] - s[1]) / len
      let nx = -uy, ny = ux
      // Open the brace towards the side with more room, so its label stays on the pitch.
      const mid: Pt = [(s[0] + e[0]) / 2, (s[1] + e[1]) / 2]
      const room = (sx: number, sy: number) => Math.min(mid[0] + sx * 70, w - (mid[0] + sx * 70), mid[1] + sy * 44, h - (mid[1] + sy * 44))
      if (ny > 0.01 || (Math.abs(ny) <= 0.01 && nx < 0)) { nx = -nx; ny = -ny }
      if (opt.avoid && (opt.avoid[0] - mid[0]) * nx + (opt.avoid[1] - mid[1]) * ny > 0) { nx = -nx; ny = -ny }
      if (room(nx, ny) < 24 && room(-nx, -ny) > room(nx, ny)) { nx = -nx; ny = -ny }
      const off = 7 * k, fr = Math.min(0.12, (14 * k) / len)
      const depth = 10 * k
      both((p, rng) => {
        const dd = depth + rng.jitter(1)
        const q = (t: number, d: number, j = 0): Pt => [s[0] + ux * len * t + nx * (off + d) + (j && rng.jitter(j)), s[1] + uy * len * t + ny * (off + d) + (j && rng.jitter(j))]
        const m = (pt: Pt) => p.M(pt[0], pt[1]), l = (pt: Pt) => p.L(pt[0], pt[1])
        const c = (ctrl: Pt, pt: Pt) => p.Q(ctrl[0], ctrl[1], pt[0], pt[1])
        m(q(0, 0, 0.8))
        c(q(0, dd / 2, 0.8), q(fr, dd / 2))
        l(q(0.5 - fr, dd / 2, 0.8))
        c(q(0.5, dd / 2), q(0.5, dd))
        c(q(0.5, dd / 2), q(0.5 + fr, dd / 2))
        l(q(1 - fr, dd / 2, 0.8))
        c(q(1, dd / 2, 0.8), q(1, 0, 0.8))
      })
      const tw = text ? pillW(text) : 0
      const reach = off + depth + 8 + Math.abs(nx) * tw / 2 + Math.abs(ny) * pillH
      at = [mid[0] + nx * reach, mid[1] + ny * reach]
      break
    }
    case 'zone': {
      let poly = P
      if (poly.length < 3) return null
      if (A.every(a => a.ref)) {
        const cx = poly.reduce((s, p) => s + p[0], 0) / poly.length, cy = poly.reduce((s, p) => s + p[1], 0) / poly.length
        poly = hull(poly.map((p, i) => {
          const d = Math.hypot(p[0] - cx, p[1] - cy) || 1, grow = ringR(A[i], env)[0] * 1.3
          return [p[0] + ((p[0] - cx) / d) * grow, p[1] + ((p[1] - cy) / d) * grow] as Pt
        }))
        if (poly.length < 3) return null
      }
      both((p, rng) => polygon(p, poly, rng))
      const fill = gen.polygon(poly, { seed: (seed % 2147483646) + 1, roughness: 1.1, stroke: 'none', fill: '#000', fillStyle: 'hachure', hachureGap: 10 * k, hachureAngle: -41, fillWeight: 1.4 })
      geo.hatch = gen.toPaths(fill).map(p => p.d).join(' ')
      break
    }
    case 'spotlight': {
      const b = bounds(P)!
      const pad = Math.max(...A.map(a => a.sx)) * 5, padY = Math.max(...A.map(a => a.sy)) * 5
      const rx = Math.max((b[2] - b[0]) / 2 + pad, 64 * k), ry = Math.max((b[3] - b[1]) / 2 + padY, 44 * k)
      geo.spot = { cx: (b[0] + b[2]) / 2, cy: (b[1] + b[3]) / 2, rx, ry }
      geo.hit = ellipsePath(geo.spot.cx, geo.spot.cy, rx, ry)
      extra = anchor = [geo.spot.cx - rx, geo.spot.cy - ry, geo.spot.cx + rx, geo.spot.cy + ry]
      break
    }
    case 'badge': {
      const a = A[0], [rx, ry] = ringR(a, env)
      const numbered = opt.number != null || /^\d+$/.test(text)
      const cx = clamp(a.ref ? a.x - rx * 0.9 : a.x, 14, w - 14), cy = clamp(a.ref ? a.y - ry - 11 * k : a.y, 14, h - 14)
      if (numbered) {
        geo.badge = { x: cx, y: cy, s: k, text: String(opt.number ?? text) }
        if (/^\d+$/.test(text)) text = ''
        geo.hit = ellipsePath(cx, cy, 12 * k, 12 * k)
        extra = [cx - 13 * k, cy - 13 * k, cx + 13 * k, cy + 13 * k]
        anchor = [a.x - rx, a.y - ry, a.x + rx, a.y + ry]
      } else {
        // A text badge is a tag pinned above the player.
        anchor = [a.x - 1, a.y - ry - 46, a.x + 1, a.y - ry - 30]
      }
      break
    }
    case 'check':
    case 'cross': {
      const a = A[0], [rx, ry] = ringR(a, env), g = 26 * k
      let x = a.x + (a.ref ? rx + 5 : -g / 2)
      if (x + g > w - 4) x = a.x - rx - 5 - g
      const y = a.y - g / 2 - (a.ref ? ry * 0.5 : 0)
      if (kind === 'check') both((p, rng) => {
        line(p, [x, y + g * 0.55], [x + g * 0.38, y + g], rng, 1.5)
        line(p, [x + g * 0.38, y + g], [x + g, y], rng, 2, 1.6, false)
      })
      else both((p, rng) => {
        line(p, [x, y], [x + g, y + g], rng, 2)
        line(p, [x + g, y], [x, y + g], rng, 2)
      })
      break
    }
  }

  geo.p0 = a0.d; geo.p1 = a1.d
  if (!geo.hit) geo.hit = geo.p0
  geo.start = a0.pts[0]
  const ink = bounds([...a0.pts, ...a1.pts])
  if (text) {
    const tw = pillW(text)
    let x: number, y: number
    if (at) [x, y] = at
    else {
      const bb = anchor ?? ink
      if (!bb) return null
      x = (bb[0] + bb[2]) / 2
      y = bb[3] + 4 + pillH
      if (y > h - 18) y = bb[1] - 4 - pillH
    }
    geo.label = { x: clamp(x, tw / 2 + 6, w - tw / 2 - 6), y: clamp(y, 18, h - 18), w: tw, s: fs, text }
  }
  const all: Box[] = []
  if (ink) all.push(ink)
  if (extra) all.push(extra)
  if (geo.label) all.push([geo.label.x - geo.label.w / 2, geo.label.y - pillH, geo.label.x + geo.label.w / 2, geo.label.y + pillH])
  if (!all.length) return null
  const box: Box = [Math.min(...all.map(b => b[0])) - 6, Math.min(...all.map(b => b[1])) - 6, Math.max(...all.map(b => b[2])) + 6, Math.max(...all.map(b => b[3])) + 6]
  geo.box = box
  const c = ink ?? extra ?? box
  geo.cx = (c[0] + c[2]) / 2; geo.cy = (c[1] + c[3]) / 2
  return geo
}

/** Zig-zag across a box, row by row from the top, and the stroke width that covers the rows. */
export function zig(b: Box): { pts: Pt[]; width: number } {
  const hgt = Math.max(b[3] - b[1], 1)
  const rows = Math.min(Math.max(2, Math.ceil(hgt / 16)), 12)
  const rowH = hgt / rows
  const pts: Pt[] = [[b[0], b[1]]]
  for (let i = 0; i <= rows; i++) pts.push([i % 2 === 0 ? b[2] : b[0], Math.min(b[1] + rowH * (i + 0.5), b[3])])
  return { pts, width: rowH * 1.7 + 16 }
}

export function along(pts: Pt[], u: number): { p: Pt; dx: number; dy: number } {
  let total = 0
  const seg: number[] = []
  for (let i = 1; i < pts.length; i++) { const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push(l); total += l }
  let left = Math.min(Math.max(u, 0), 1) * total
  for (let i = 0; i < seg.length; i++) {
    if (left <= seg[i] || i === seg.length - 1) {
      const t = seg[i] ? Math.min(left / seg[i], 1) : 0, a = pts[i], b = pts[i + 1]
      return { p: [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], dx: b[0] - a[0], dy: b[1] - a[1] }
    }
    left -= seg[i]
  }
  return { p: pts[0] ?? [0, 0], dx: 1, dy: 0 }
}
