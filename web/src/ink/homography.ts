// Plane-to-plane projection (pitch metres <-> pixels), fitted from point pairs.
type Pt = [number, number]

function normalise(pts: Pt[]) {
  const n = pts.length
  const cx = pts.reduce((s, p) => s + p[0], 0) / n, cy = pts.reduce((s, p) => s + p[1], 0) / n
  const s = pts.reduce((a, p) => a + Math.hypot(p[0] - cx, p[1] - cy), 0) / n / Math.SQRT2 || 1
  return { cx, cy, s, pts: pts.map(p => [(p[0] - cx) / s, (p[1] - cy) / s] as Pt) }
}

function mul(a: number[], b: number[]) {
  const o = new Array<number>(9).fill(0)
  for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) for (let k = 0; k < 3; k++) o[r * 3 + c] += a[r * 3 + k] * b[k * 3 + c]
  return o
}

/** Least-squares homography taking src points to dst points (4 or more pairs). Row-major 3x3, or null. */
export function fitH(src: Pt[], dst: Pt[]): number[] | null {
  const n = Math.min(src.length, dst.length)
  if (n < 4) return null
  const a = normalise(src.slice(0, n)), b = normalise(dst.slice(0, n))
  const N = Array.from({ length: 8 }, () => new Array<number>(9).fill(0))
  for (let i = 0; i < n; i++) {
    const [x, y] = a.pts[i], [u, v] = b.pts[i]
    for (const row of [[x, y, 1, 0, 0, 0, -u * x, -u * y, u], [0, 0, 0, x, y, 1, -v * x, -v * y, v]])
      for (let r = 0; r < 8; r++) if (row[r]) for (let c = 0; c < 9; c++) N[r][c] += row[r] * row[c]
  }
  for (let c = 0; c < 8; c++) {
    let best = c
    for (let r = c + 1; r < 8; r++) if (Math.abs(N[r][c]) > Math.abs(N[best][c])) best = r
    if (Math.abs(N[best][c]) < 1e-10) return null
    const swap = N[c]; N[c] = N[best]; N[best] = swap
    for (let r = 0; r < 8; r++) if (r !== c) {
      const f = N[r][c] / N[c][c]
      if (f) for (let k = c; k < 9; k++) N[r][k] -= f * N[c][k]
    }
  }
  const Hn = [...N.map((row, i) => row[8] / row[i]), 1]
  const Ts = [1 / a.s, 0, -a.cx / a.s, 0, 1 / a.s, -a.cy / a.s, 0, 0, 1]
  const Td = [b.s, 0, b.cx, 0, b.s, b.cy, 0, 0, 1]
  const H = mul(Td, mul(Hn, Ts))
  return H.every(isFinite) ? H : null
}

export function invertH(m: number[]): number[] | null {
  const [a, b, c, d, e, f, g, h, i] = m
  const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g
  const det = a * A + b * B + c * C
  if (Math.abs(det) < 1e-14) return null
  return [A, -(b * i - c * h), b * f - c * e, B, a * i - c * g, -(a * f - c * d), C, -(a * h - b * g), a * e - b * d].map(v => v / det)
}

export function applyH(m: number[], p: Pt | number[]): Pt {
  const z = m[6] * p[0] + m[7] * p[1] + m[8]
  return [(m[0] * p[0] + m[1] * p[1] + m[2]) / z, (m[3] * p[0] + m[4] * p[1] + m[5]) / z]
}
