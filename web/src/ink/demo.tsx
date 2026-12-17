// Demo page for the telestrator: synthetic players on a static pitch, three beats.
// Open /?ink=demo (once mounted by the app) or /src/ink/demo.html in dev.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import '@fontsource/barlow-condensed/latin-800.css'
import { InkLayer } from './InkLayer'
import type { DrawObject } from './types'
import { videoInk } from './video'
import type { VideoFrame, VideoTrack } from './video'
import './demo.css'

type P = { id: string; num: number; team: 'home' | 'away'; x: number; y: number }
// Synthetic positions (the contract's mock freeze frame). Not a real match.
const RAW: [number, number][] = [
  [10.36, 36.83], [25.64, 12.7], [17.32, 25.92], [16.31, 37.06], [23.53, 54.9], [44.1, 21.75], [43.9, 37], [42.28, 49.48], [54.56, 12.61], [54, 31.01], [54.96, 52.16],
  [94.18, 36.74], [75.64, 12.45], [84.11, 25.75], [88.56, 37.12], [84.9, 55.14], [64.73, 21.95], [61.81, 36.97], [59.66, 49.26], [46.42, 12.39], [49.71, 31], [52.67, 52.37],
]
const NUMS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
const PLAYERS: P[] = RAW.map(([x, y], i) => ({ id: `#P${i + 1}`, num: NUMS[i % 11], team: i < 11 ? 'home' : 'away', x, y }))

type Beat = { say: string; draw: DrawObject[] }
const BEATS: Beat[] = [
  {
    say: 'Watch the two centre-backs. Look at the gap between them, and their nine has already seen it.',
    draw: [
      { kind: 'spotlight', refs: ['#P3', '#P4', '#P21'], at_word: 0, why_id: 'w_demo_spot' },
      { kind: 'ring', refs: ['#P3'], at_word: 2, why_id: 'w_demo_cb1' },
      { kind: 'ring', refs: ['#P4'], at_word: 3, why_id: 'w_demo_cb2' },
      { kind: 'gap', refs: ['#P3', '#P4'], tone: 'bad', at_word: 7, why_id: 'w_demo_gap' },
      { kind: 'ring', refs: ['#P21'], tone: 'key', label: 'their nine', at_word: 12, why_id: 'w_demo_nine' },
      { kind: 'arrow', refs: ['#P21'], points: [[27, 32]], tone: 'bad', at_word: 15, why_id: 'w_demo_run' },
    ],
  },
  {
    say: 'First, the full-back is tight. Second, the holder steps out. Third, nobody tracks the runner. Good line, wrong choice.',
    draw: [
      { kind: 'badge', refs: ['#P2'], number: 1, at_word: 0, why_id: 'w_demo_1' },
      { kind: 'badge', refs: ['#P7'], number: 2, at_word: 5, why_id: 'w_demo_2' },
      { kind: 'badge', refs: ['#P21'], number: 3, tone: 'key', at_word: 10, why_id: 'w_demo_3' },
      { kind: 'zone', points: [[24, 27], [40, 43]], tone: 'key', label: 'free space', at_word: 11, why_id: 'w_demo_zone' },
      { kind: 'line', refs: ['#P2', '#P3', '#P4', '#P5'], label: 'back four', at_word: 15, why_id: 'w_demo_line' },
      { kind: 'check', refs: ['#P5'], at_word: 16, why_id: 'w_demo_ok' },
      { kind: 'cross', refs: ['#P7'], at_word: 17, why_id: 'w_demo_no' },
    ],
  },
  {
    // Contract-shaped draw objects, passed as they come (no at_word: they fire as the beat starts).
    say: 'Their nine attacks it, and he is onside. Three against two.',
    draw: [
      { type: 'run_arrow', refs: ['#P21'], points: [[45, 34], [30, 33]], color: 'danger', why_id: 'w_2' },
      { type: 'line', refs: ['#P3'], points: [[22, 0], [22, 68]], label: 'offside line', color: 'neutral', why_id: 'w_3' },
      { type: 'badge', refs: ['#P21'], label: '3 v 2', color: 'danger', why_id: 'w_4' },
      { type: 'ring', refs: ['#P3', '#P4'], color: 'safe', why_id: 'w_4' },
    ],
  },
]

// Video mode (?video=1): marks worked out from the tracked frame itself, nothing typed in by hand.
type Clip = { width: number; height: number; fps: number; frames: Map<number, VideoFrame & { frame: number }> }
const FREEZE_FRAME = 238
function videoBeats(frame: VideoFrame | undefined): Beat[] {
  const team = (t: string) => (frame?.players ?? []).filter(p => (p as VideoTrack & { team?: string }).team === t)
  const line = team('home').sort((a, b) => a.x - b.x).slice(0, 4).sort((a, b) => a.y - b.y)
  if (line.length < 4) return [{ say: 'Waiting for the tracked frame.', draw: [] }]
  const id = (p: VideoTrack) => `#P${p.track_id}`
  let k = 0
  for (let i = 1; i < 3; i++) if (line[i + 1].y - line[i].y > line[k + 1].y - line[k].y) k = i
  const a = line[k], b = line[k + 1], mid = [(a.x + b.x) / 2, (a.y + b.y) / 2]
  const runner = team('away').sort((p, q) => Math.hypot(p.x - mid[0], p.y - mid[1]) - Math.hypot(q.x - mid[0], q.y - mid[1]))[0]
  return [
    {
      say: 'Freeze it there. Four across the back, and look how they are spaced.',
      draw: [
        { kind: 'spotlight', refs: line.map(id), at_word: 0, why_id: 'w_video_line' },
        ...line.map((p, i) => ({ kind: 'ring', refs: [id(p)], at_word: 3 + i, why_id: 'w_video_line' })),
        { kind: 'line', refs: line.map(id), label: 'back line', at_word: 7, why_id: 'w_video_line' },
      ],
    },
    {
      say: 'This is the widest gap in that line, and the nearest runner is already looking at it.',
      draw: [
        { kind: 'ring', refs: [id(a)], at_word: 1, why_id: 'w_video_gap' },
        { kind: 'ring', refs: [id(b)], at_word: 2, why_id: 'w_video_gap' },
        { kind: 'gap', refs: [id(a), id(b)], tone: 'bad', at_word: 4, why_id: 'w_video_gap' },
        ...(runner ? [
          { kind: 'ring', refs: [id(runner)], tone: 'key', label: 'runner', at_word: 11, why_id: 'w_video_run' },
          { kind: 'arrow', refs: [id(runner)], points: [mid], tone: 'bad', at_word: 15, why_id: 'w_video_run' },
        ] : []),
      ],
    },
  ]
}

type Proj = (x: number, y: number) => [number, number]
function projection(w: number, h: number, tilt: boolean): Proj {
  const phone = w < 600
  const box = { x: phone ? 10 : 28, y: phone ? 64 : 76, w: w - (phone ? 20 : 56), h: h - (phone ? 64 : 76) - (phone ? 200 : 150) }
  if (!tilt) {
    const s = Math.min(box.w / 105, box.h / 68), ox = box.x + (box.w - 105 * s) / 2, oy = box.y + (box.h - 68 * s) / 2
    return (x, y) => [ox + x * s, oy + y * s]
  }
  // Pinhole camera behind the near touchline, like a broadcast gantry.
  const ey = 124, ez = 50, fy = -0.8829, fz = -0.4696
  const raw = (x: number, y: number): [number, number] => {
    const vy = y - ey, cz = vy * fy - ez * fz, cy = vy * fz + ez * fy
    return [(x - 52.5) / cz, -cy / cz]
  }
  const c = [raw(0, 0), raw(105, 0), raw(105, 68), raw(0, 68)]
  const x0 = Math.min(...c.map(p => p[0])), x1 = Math.max(...c.map(p => p[0])), y0 = Math.min(...c.map(p => p[1])), y1 = Math.max(...c.map(p => p[1]))
  const s = Math.min(box.w / (x1 - x0), box.h / (y1 - y0)), ox = box.x + (box.w - (x1 - x0) * s) / 2, oy = box.y + (box.h - (y1 - y0) * s) / 2
  return (x, y) => { const p = raw(x, y); return [ox + (p[0] - x0) * s, oy + (p[1] - y0) * s] }
}

function Pitch({ to }: { to: Proj }) {
  const poly = (pts: [number, number][]) => pts.map(p => to(p[0], p[1]).map(v => v.toFixed(1)).join(',')).join(' ')
  const rect = (x: number, y: number, w: number, h: number) => poly([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])
  const circle = Array.from({ length: 49 }, (_, i) => [52.5 + Math.cos(i / 48 * Math.PI * 2) * 9.15, 34 + Math.sin(i / 48 * Math.PI * 2) * 9.15] as [number, number])
  return <svg className="inkd-pitch" aria-hidden="true">
    <polygon points={rect(-4, -4, 113, 76)} fill="#0e3d24"/>
    {Array.from({ length: 14 }, (_, i) => <polygon key={i} points={rect(i * 7.5, 0, 7.5, 68)} fill={i % 2 ? '#14532f' : '#17603a'}/>)}
    <g fill="none" stroke="rgba(255,255,255,.62)" strokeWidth={1.6} strokeLinejoin="round">
      <polygon points={rect(0, 0, 105, 68)}/>
      <polyline points={poly([[52.5, 0], [52.5, 68]])}/>
      <polyline points={poly(circle)}/>
      <polygon points={rect(0, 13.84, 16.5, 40.32)}/><polygon points={rect(88.5, 13.84, 16.5, 40.32)}/>
      <polygon points={rect(0, 24.84, 5.5, 18.32)}/><polygon points={rect(99.5, 24.84, 5.5, 18.32)}/>
    </g>
  </svg>
}

export function InkDemo() {
  const q = useMemo(() => new URLSearchParams(location.search), [])
  const video = q.get('video') === '1'
  const [clip, setClip] = useState<Clip>()
  const film = useRef<HTMLVideoElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })
  const [tilt, setTilt] = useState(q.get('tilt') === '1')
  const [moving, setMoving] = useState(q.get('move') === '1')
  const [pen, setPen] = useState(q.get('pen') === '1')
  const [beat, setBeat] = useState(Math.min(Math.max(Number(q.get('beat')) || 0, 0), video ? 1 : BEATS.length - 1))
  const [playing, setPlaying] = useState(q.get('auto') !== '0')
  const [word, setWord] = useState(-1)
  const [run, setRun] = useState(0)
  const [picked, setPicked] = useState('')
  const [fps, setFps] = useState(0)
  const [, frame] = useState(0)
  const [frozen, setFrozen] = useState(true)
  const [mount, setMount] = useState(0)
  const pos = useRef(new Map(PLAYERS.map(p => [p.id, [p.x, p.y] as [number, number]])))

  useEffect(() => {
    const el = stage.current!
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  useEffect(() => {
    let raf = 0, n = 0, t0 = performance.now()
    const loop = (now: number) => {
      raf = requestAnimationFrame(loop)
      n++
      if (now - t0 >= 1000) { const v = Math.round(n * 1000 / (now - t0)); setFps(v); (window as unknown as { __inkFps: number }).__inkFps = v; n = 0; t0 = now }
      if (!moving) return
      const t = now / 1000
      PLAYERS.forEach((p, i) => pos.current.set(p.id, [p.x + Math.sin(t * 0.9 + i) * 1.6, p.y + Math.cos(t * 0.7 + i * 2) * 1.1]))
      frame(v => v + 1)
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [moving])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === 'p' || e.key === 'P') setPen(v => !v)
      if (e.key === 't' || e.key === 'T') setTilt(v => !v)
      if (e.key === 'n' || e.key === 'N') next()
      if (e.key === 'm' || e.key === 'M') setMount(v => v + 1)   // remount the layer: drawn marks must not replay
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  })

  useEffect(() => {
    if (!video) return
    let on = true
    fetch('/video/video.json').then(r => r.json()).then(v => {
      if (on) setClip({ width: v.width || 1920, height: v.height || 1080, fps: v.fps || 25, frames: new Map(v.overlay_frames.map((f: { frame: number }) => [f.frame, f])) })
    }).catch(() => {})
    return () => { on = false }
  }, [video])
  const shot = clip?.frames.get(FREEZE_FRAME)
  const stageBox = useMemo(() => {
    // The film sits above the caption; the ink layer covers exactly the same box.
    const top = size.w < 600 ? 60 : 64, bottom = size.w < 600 ? 230 : 176
    return { left: 0, top, width: size.w, height: Math.max(size.h - top - bottom, 0) }
  }, [size])
  const proj = useMemo(() => videoInk(shot, clip ?? { width: 1920, height: 1080 }, stageBox, 'contain'), [shot, clip, stageBox])
  const flat = useMemo(() => projection(size.w, size.h, tilt), [size, tilt])
  const to = video ? proj.toScreen : flat
  const onPitch = useCallback((id: string) => pos.current.get(id) ?? null, [])
  const playerPos = video ? proj.playerPos : onPitch
  const beats = useMemo(() => video ? videoBeats(shot) : BEATS, [video, shot])
  const current = beats[Math.min(beat, beats.length - 1)]
  const words = useMemo(() => current.say.split(/\s+/), [current])
  const onWord = useCallback((i: number) => { setWord(i); if (i > words.length + 3) setPlaying(false) }, [words])
  function next() { setBeat(b => (b + 1) % beats.length); setWord(-1); setPlaying(true); setRun(r => r + 1); setFrozen(true) }
  function replay() { setWord(-1); setRun(r => r + 1); setPlaying(true); setFrozen(true) }
  // `run` re-keys the marks so "Replay" rubs them out and draws them again.
  const marks = useMemo(() => current.draw.map((d, i) => ({ ...d, id: `${video ? 'v' : 'p'}${beat}-${run}-${i}` })), [current, beat, run, video])
  const sx = size.w ? Math.hypot(to(53.5, 34)[0] - to(52.5, 34)[0], to(53.5, 34)[1] - to(52.5, 34)[1]) : 1

  return <main className="inkd">
    <div className="inkd-stage" ref={stage}>
      {size.w > 0 && video && <div className="inkd-film" style={stageBox}>
        <video ref={film} src="/video/sample_overlay.mp4" muted playsInline preload="auto" onLoadedMetadata={e => { e.currentTarget.currentTime = FREEZE_FRAME / (clip?.fps ?? 25) }}/>
        {shot && <InkLayer key={mount} frozen={frozen} beatKey={`demo:${beat}`} marks={marks} toScreen={to} playerPos={playerPos} ringMetres={proj.ringMetres} words={words.map(w => ({ w }))} audio={null} playing={playing}
          onWord={onWord} onMarkClick={m => setPicked(`${m.kind ?? m.type} · ${m.why_id ?? 'no why_id'}`)} penEnabled={pen}/>}
        <small>Video: research sample clip · frame {FREEZE_FRAME}{proj.fitted ? ` · projection fitted from ${proj.fitted} tracked players` : ''}</small>
      </div>}
      {size.w > 0 && !video && <>
        <Pitch to={to}/>
        <svg className="inkd-players" aria-hidden="true">
          {PLAYERS.map(p => {
            const m = pos.current.get(p.id)!, [x, y] = to(m[0], m[1])
            const k = Math.hypot(to(m[0] + 1, m[1])[0] - x, to(m[0] + 1, m[1])[1] - y) / sx
            const r = Math.max(7, Math.min(1.7 * sx * k, 17))
            return <g key={p.id} transform={`translate(${x.toFixed(1)} ${y.toFixed(1)})`}>
              <ellipse cy={r * 0.35} rx={r} ry={r * 0.45} fill="rgba(0,0,0,.3)"/>
              <circle r={r} fill={p.team === 'home' ? '#b3122e' : '#f4f4f1'} stroke={p.team === 'home' ? 'rgba(255,255,255,.85)' : '#1d2a5a'} strokeWidth={1.4}/>
              {r > 8 && <text y={r * 0.36} fontSize={r * 1.02} fill={p.team === 'home' ? '#fff' : '#1d2a5a'}>{p.num}</text>}
            </g>
          })}
        </svg>
        <InkLayer key={mount} frozen={frozen} beatKey={`demo:${beat}`} marks={marks} toScreen={to} playerPos={playerPos} words={words.map(w => ({ w }))} audio={null} playing={playing}
          onWord={onWord} onMarkClick={m => setPicked(`${m.kind ?? m.type} · ${m.why_id ?? 'no why_id'}`)} penEnabled={pen}/>
      </>}
    </div>
    <header className="inkd-top">
      <strong>TELESTRATOR <em>INK</em></strong>
      <span className="inkd-tag">{video ? 'Tracked clip · marks computed from the frame' : 'Synthetic demo data'}</span>
      <span className="inkd-fps" data-fps={fps}>{fps || '–'} fps</span>
    </header>
    <footer className="inkd-bottom">
      <p className="inkd-say" aria-live="off">{words.map((w, i) => <span key={i} className={i === word ? 'now' : i < word ? 'said' : ''}>{w} </span>)}</p>
      <div className="inkd-bar">
        <button type="button" onClick={replay} data-act="replay">Replay</button>
        <button type="button" onClick={next} data-act="next">Next beat <kbd>N</kbd></button>
        <button type="button" onClick={() => { setWord(-1); setPlaying(!frozen); setFrozen(!frozen) }} data-act="continue">{frozen ? 'Continue' : 'Freeze'}</button>
        {!video && <button type="button" aria-pressed={tilt} onClick={() => setTilt(v => !v)} data-act="tilt">Broadcast tilt <kbd>T</kbd></button>}
        {!video && <button type="button" aria-pressed={moving} onClick={() => setMoving(v => !v)} data-act="move">Players move</button>}
        <a className="inkd-link" href={video ? '?ink=demo' : '?ink=demo&video=1'} data-act="mode">{video ? 'Pitch demo' : 'Video demo'}</a>
        <button type="button" aria-pressed={pen} onClick={() => setPen(v => !v)} data-act="pen">Pen <kbd>P</kbd></button>
        <output className="inkd-picked">{picked ? `Why drawer would open: ${picked}` : `Beat ${beat + 1} of ${beats.length}. Tap any mark.`}</output>
      </div>
    </footer>
  </main>
}
