// Hand-drawn primitives, ported from the Alfrd overlay geometry: seeded RNG,
// bowed lines, a loop that doesn't quite close, bent curves and open arrowheads.
// Every shape is one continuous subpath so stroke-dashoffset draws it in pen order.

export type Pt = [number, number]

export class Rng {
  private s: number
  constructor(seed: number) { this.s = seed >>> 0 }
  unit() {
    let t = (this.s += 0x6d2b79f5)
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
  range(a: number, b: number) { return a + (b - a) * this.unit() }
  jitter(m: number) { return this.range(-m, m) }
  sign() { return this.unit() < 0.5 ? -1 : 1 }
}

export function hash(s: string) {
  let h = 2166136261
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619)
  return h >>> 0
}

export const passSeed = (seed: number, pass: number) => (seed + Math.imul(pass + 1, 0x2545f491)) >>> 0

const f = (n: number) => (Math.round(n * 10) / 10).toString()

export class Path {
  private parts: string[] = []
  pts: Pt[] = []
  private last: Pt = [0, 0]
  get empty() { return !this.parts.length }
  get d() { return this.parts.join('') }
  M(x: number, y: number) { this.parts.push(`M${f(x)} ${f(y)}`); this.add(x, y) }
  L(x: number, y: number) {
    if (this.empty) return this.M(x, y)
    this.parts.push(`L${f(x)} ${f(y)}`); this.add(x, y)
  }
  Q(cx: number, cy: number, x: number, y: number) {
    const [ax, ay] = this.last
    for (const t of [0.25, 0.5, 0.75]) {
      const u = 1 - t
      this.pts.push([u * u * ax + 2 * u * t * cx + t * t * x, u * u * ay + 2 * u * t * cy + t * t * y])
    }
    this.parts.push(`Q${f(cx)} ${f(cy)} ${f(x)} ${f(y)}`); this.add(x, y)
  }
  private add(x: number, y: number) { this.last = [x, y]; this.pts.push(this.last) }
}

/** A jittered, slightly overshooting, bowed line from a to b. */
export function line(p: Path, a: Pt, b: Pt, rng: Rng, overshoot = 4, j = 1.6, move = true, bowMax = 6) {
  const dx = b[0] - a[0], dy = b[1] - a[1]
  const len = Math.max(Math.hypot(dx, dy), 0.001)
  const ux = dx / len, uy = dy / len
  const pre = rng.range(0, overshoot * 0.5), post = rng.range(overshoot * 0.4, overshoot)
  const s: Pt = [a[0] - ux * pre + rng.jitter(j), a[1] - uy * pre + rng.jitter(j)]
  const e: Pt = [b[0] + ux * post + rng.jitter(j), b[1] + uy * post + rng.jitter(j)]
  const bow = rng.jitter(Math.min(len * 0.04, bowMax) * 2) * 0.5
  if (move) p.M(s[0], s[1]); else p.L(s[0], s[1])
  p.Q((s[0] + e[0]) / 2 - uy * bow, (s[1] + e[1]) / 2 + ux * bow, e[0], e[1])
}

/** One wobbly loop that doesn't quite close. */
export function ellipse(p: Path, cx0: number, cy0: number, rx: number, ry: number, rng: Rng) {
  const steps = 48
  const sweep = Math.PI * 2 + rng.range(0.3, 0.6)
  const start = rng.range(0, Math.PI * 2)
  const a1 = rng.range(0.015, 0.035), a2 = rng.range(0.008, 0.02), grow = rng.range(0.03, 0.07)
  const p1 = rng.range(0, Math.PI * 2), p2 = rng.range(0, Math.PI * 2)
  const cx = cx0 + rng.jitter(2), cy = cy0 + rng.jitter(2)
  for (let i = 0; i <= steps; i++) {
    const u = i / steps, th = start + sweep * u
    const k = 1 + a1 * Math.sin(2 * th + p1) + a2 * Math.sin(3 * th + p2) + grow * (u - 0.5)
    const x = cx + Math.cos(th) * rx * k, y = cy + Math.sin(th) * ry * k
    if (i) p.L(x, y); else p.M(x, y)
  }
}

/** Closed polygon, each edge its own bowed line, pen never lifted. */
export function polygon(p: Path, pts: Pt[], rng: Rng, overshoot = 3) {
  for (let i = 0; i < pts.length; i++) line(p, pts[i], pts[(i + 1) % pts.length], rng, overshoot, 1.4, i === 0)
}

/** Quadratic curve whose bend is a fraction of its length. Returns the control point. */
export function bentCurve(p: Path, a: Pt, b: Pt, bend: number, rng: Rng): Pt {
  const dx = b[0] - a[0], dy = b[1] - a[1]
  const len = Math.max(Math.hypot(dx, dy), 0.001)
  const off = len * bend
  const c: Pt = [(a[0] + b[0]) / 2 + (-dy / len) * off + rng.jitter(1.5), (a[1] + b[1]) / 2 + (dx / len) * off + rng.jitter(1.5)]
  p.M(a[0] + rng.jitter(1.2), a[1] + rng.jitter(1.2))
  p.Q(c[0], c[1], b[0], b[1])
  return c
}

/** Open arrowhead at tip, pointing away from `from`. Continues the current subpath. */
export function arrowHead(p: Path, tip: Pt, from: Pt, length: number, rng: Rng) {
  const ang = Math.atan2(from[1] - tip[1], from[0] - tip[0])
  for (const s of [-1, 1]) {
    const a = ang + s * (0.45 + rng.jitter(0.1))
    line(p, tip, [tip[0] + Math.cos(a) * length, tip[1] + Math.sin(a) * length], rng, 1.5, 0.8, false)
    if (s < 0) p.L(tip[0], tip[1])
  }
}

export function bounds(pts: Pt[]): [number, number, number, number] | null {
  if (!pts.length) return null
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const [x, y] of pts) { if (x < x0) x0 = x; if (y < y0) y0 = y; if (x > x1) x1 = x; if (y > y1) y1 = y }
  return [x0, y0, x1, y1]
}
