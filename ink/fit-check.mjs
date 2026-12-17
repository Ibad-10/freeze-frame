// Checks how well a per-frame homography explains the tracked clip (metres -> pixels).
import { readFileSync } from 'node:fs'
import { fitH, applyH } from '../web/src/ink/homography.ts'
const v = JSON.parse(readFileSync('../web/public/video/video.json', 'utf8'))
let frames = 0, none = 0, worst = 0, sum = 0, n = 0
for (const f of v.overlay_frames) {
  if (f.players.length < 4) { none++; continue }
  const H = fitH(f.players.map(p => [p.x, p.y]), f.players.map(p => [p.px, p.py]))
  if (!H) { none++; continue }
  frames++
  for (const p of f.players) { const q = applyH(H, [p.x, p.y]); const e = Math.hypot(q[0] - p.px, q[1] - p.py); sum += e; n++; if (e > worst) worst = e }
}
console.log({ frames, unfitted: none, mean_px_error: +(sum / n).toFixed(2), worst_px_error: +worst.toFixed(1), clip: `${v.width}x${v.height}` })
