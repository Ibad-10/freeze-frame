// Ink over the video: builds `toScreen` and `playerPos` for <InkLayer> from one tracked frame.
// The frame's players carry both image pixels (px, py) and pitch metres (x, y); the
// metres-to-pixels projection is fitted from those pairs, so marks land on the footage.
import { applyH, fitH } from './homography'

export type VideoTrack = { track_id: number; px: number; py: number; x: number; y: number; id?: string }
export type VideoFrame = { players: VideoTrack[]; ball?: { px: number; py: number; x: number; y: number } | null }
export type VideoInk = {
  toScreen: (x_m: number, y_m: number) => [number, number]
  playerPos: (id: string) => [number, number] | null
  /** Players the projection was fitted from. Below 4 the marks only anchor to players. */
  fitted: number
  /** Ring radius that suits footage; pass as `ringMetres`. */
  ringMetres: number
}

const digits = (id: string) => id.replace(/\D/g, '')

/**
 * @param frame  the overlay frame being shown (`video.overlay_frames[n]`)
 * @param video  intrinsic clip size in pixels (`video.width`, `video.height`)
 * @param box    size of the layer in CSS pixels (the element the <video> fills)
 * @param fit    the video's object-fit
 */
export function videoInk(frame: VideoFrame | null | undefined, video: { width: number; height: number },
  box: { width: number; height: number }, fit: 'contain' | 'cover' | 'fill' = 'contain'): VideoInk {
  const sx = box.width / (video.width || 1), sy = box.height / (video.height || 1)
  const kx = fit === 'fill' ? sx : fit === 'cover' ? Math.max(sx, sy) : Math.min(sx, sy), ky = fit === 'fill' ? sy : kx
  const ox = (box.width - video.width * kx) / 2, oy = (box.height - video.height * ky) / 2
  const players = (frame?.players ?? []).filter(p => [p.px, p.py, p.x, p.y].every(isFinite))
  const H = fitH(players.map(p => [p.x, p.y]), players.map(p => [p.px, p.py]))
  const fallback = video.width / 105 * 0.6
  const image = (x: number, y: number): [number, number] => {
    let near: VideoTrack | undefined, best = Infinity
    for (const p of players) { const d = Math.hypot(p.x - x, p.y - y); if (d < best) { best = d; near = p } }
    // On a tracked player, use the tracker's own pixel so the ink sits exactly on the ring.
    if (near && best < 0.02) return [near.px, near.py]
    if (H) return applyH(H, [x, y])
    return near ? [near.px + (x - near.x) * fallback, near.py + (y - near.y) * fallback * 0.45] : [NaN, NaN]
  }
  return {
    fitted: H ? players.length : 0,
    ringMetres: 1.2,
    toScreen: (x, y) => { const p = image(x, y); return [ox + p[0] * kx, oy + p[1] * ky] },
    playerPos: id => {
      const n = digits(id)
      const p = players.find(q => q.id === id) ?? (n ? players.find(q => String(q.track_id) === n) : undefined)
      return p ? [p.x, p.y] : null
    },
  }
}
