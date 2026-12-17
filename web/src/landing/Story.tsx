import { useEffect, useMemo, useRef, useState } from 'react'
import type { PointerEvent, ReactNode } from 'react'
import { frames, TEAM } from './data'
import type { Frame, Mock } from './data'
import { clamp, ease, span, useProgress } from './scroll'

const W = 105, H = 68
const lerp = (a: number, b: number, t: number) => a + (b - a) * t
const tone = (c?: string) => c === 'danger' ? 'var(--danger)' : c === 'safe' ? 'var(--safe)' : '#fff'

function Lines() {
  return <g className="lp-lines" fill="none">
    <path d={`M0 0H${W}V${H}H0Z M${W / 2} 0V${H}`}/>
    <circle cx={W / 2} cy={H / 2} r="9.15"/>
    {[0, 1].map(i => <path key={i} transform={i ? `translate(${W} 0) scale(-1 1)` : undefined} d="M0 13.84H16.5V54.16H0 M0 24.84H5.5V43.16H0 M16.5 26.69A9.15 9.15 0 0 1 16.5 41.31"/>)}
  </g>
}

function Chapter({ id, n, title, body, visual }: { id: string; n: number; title: ReactNode; body: string; visual: (p: number) => ReactNode }) {
  const [p, set] = useState(0)
  const ref = useProgress<HTMLElement>('pin', set)
  const fit = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = fit.current, box = el?.parentElement
    if (!el || !box) return
    const measure = () => {
      const need = el.offsetHeight, have = box.clientHeight
      el.style.transform = need > have + 1 ? `scale(${Math.max(.55, have / need).toFixed(3)})` : ''
    }
    const watch = new ResizeObserver(measure)
    watch.observe(box)
    watch.observe(el)
    return () => watch.disconnect()
  }, [])
  return <section className="lp-chapter" id={id} ref={ref}>
    <div className="lp-pin">
      <div className="lp-copy">
        <p className="lp-kicker"><span>0{n}</span><i/><span>04</span></p>
        <h2>{title}</h2>
        <p className="lp-body">{body}</p>
      </div>
      <div className="lp-visual"><div className="lp-fit" ref={fit}>{visual(p)}</div></div>
    </div>
  </section>
}

/* 1. Every frame, tracked */
const cam = (x: number, y: number) => {
  const s = 70 / (70 + H - y)
  return [W / 2 + (x - W / 2) * s, -45.5 + 109.5 * s, s]
}
const SHAPES: number[][][] = (() => {
  const arc = (cx: number, cy: number, r: number, a: number, b: number) => Array.from({ length: 33 }, (_, i) => [cx + r * Math.cos(lerp(a, b, i / 32)), cy + r * Math.sin(lerp(a, b, i / 32))])
  const box = (x: number, y0: number, y1: number) => [[0, y0], [x, y0], [x, y1], [0, y1]]
  const left = [box(16.5, 13.84, 54.16), box(5.5, 24.84, 43.16), arc(11, 34, 9.15, -.93, .93)]
  return [[[0, 0], [W, 0], [W, H], [0, H], [0, 0]], [[W / 2, 0], [W / 2, H]], arc(W / 2, H / 2, 9.15, 0, Math.PI * 2), ...left, ...left.map(s => s.map(([x, y]) => [W - x, y]))]
})()

function Track({ data, p }: { data: Mock; p: number }) {
  const frame = data.moment.freeze_frame
  const m = ease(span(p, .56, .82))
  const at = (x: number, y: number) => { const c = cam(x, y); return [lerp(c[0], x, m), lerp(c[1], y, m), lerp(c[2], 1, m)] }
  const order = useMemo(() => frame.players.map((_, i) => i).sort((a, b) => frame.players[a].x - frame.players[b].x), [frame])
  const rank = useMemo(() => order.reduce<number[]>((r, i, k) => { r[i] = k; return r }, []), [order])
  const tiles = Math.min(20, data.video.gpu_containers)
  const done = span(p, .16, .55)
  const star = frame.players.find(q => q.id === '#P10') ?? frame.players[0]
  const metres = span(p, .8, .92)
  const stage = p < .14 ? 0 : p < .56 ? 1 : 2
  return <div className="lp-track">
    <ol className="lp-steps">{['Video', 'Players', 'Metres'].map((s, i) => <li key={s} className={i === stage ? 'on' : i < stage ? 'done' : ''}>{s}</li>)}</ol>
    <div className="lp-frame" style={{ '--m': m } as React.CSSProperties}>
      <svg viewBox={`-5 -4 ${W + 8} ${H + 8}`} role="img" aria-label="A video frame turning into player positions in pitch metres">
        <defs><linearGradient id="lp-stand" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#050506"/><stop offset=".75" stopColor="#0b0b0c"/><stop offset="1" stopColor="#0b0b0c" stopOpacity="0"/></linearGradient></defs>
        <rect x="-5" y="-4" width={W + 8} height="16" fill="url(#lp-stand)" opacity={1 - m}/>
        <path className="lp-finder" opacity={(1 - m) * .9} d={`M-3 2V-2H1 M${W - 3} -2H${W + 1}V2 M${W + 1} ${H - 2}V${H + 2}H${W - 3} M1 ${H + 2}H-3V${H - 2}`}/>
        <g className="lp-lines" fill="none">{SHAPES.map((s, i) => <path key={i} d={'M' + s.map(([x, y]) => { const q = at(x, y); return q[0].toFixed(2) + ' ' + q[1].toFixed(2) }).join('L')}/>)}</g>
        {p < .34 && <rect className="lp-scan" x={lerp(-3, W + 3, span(p, .02, .3)) - .4} y="-4" width=".8" height={H + 8}/>}
        {frame.players.map((q, i) => {
          const [x, y, s] = at(q.x, q.y)
          const seen = span(p, .14 + rank[i] * .014, .19 + rank[i] * .014)
          const h = 6.4 * s, w = 2 * s
          const color = TEAM[q.team]
          return <g key={q.id}>
            <rect x={x - w / 2} y={y - h} width={w} height={h} rx={w / 2} fill={color} opacity={(1 - m) * .95}/>
            <circle cx={x} cy={y} r={1.25 * m} fill={color}/>
            <rect className="lp-box" x={x - w * 1.15} y={y - h * 1.18} width={w * 2.3} height={h * 1.36} opacity={seen * (1 - m)} strokeDasharray={`${w * .8} ${w * 1.5}`}/>
            {q === star && <g opacity={metres} className="lp-readout" transform={`translate(${x} ${y})`}>
              <circle r="2.6" fill="none"/>
              <path d="M2 -2L6 -6H9" fill="none"/>
              <text x="9.8" y="-6.9">x {q.x.toFixed(1)} m</text>
              <text x="9.8" y="-3.9">y {q.y.toFixed(1)} m</text>
            </g>}
          </g>
        })}
        <g className="lp-axis" opacity={metres}>
          <path d={`M0 ${H + 2.2}H${W} M0 ${H + 1.4}v1.6 M${W} ${H + 1.4}v1.6`} fill="none"/>
          <text x={W / 2} y={H + 1.6} textAnchor="middle">{W} m</text>
          <path d={`M-2.4 0V${H} M-3.2 0h1.6 M-3.2 ${H}h1.6`} fill="none"/>
          <text x="-3.3" y={H / 2} textAnchor="middle" transform={`rotate(-90 -3.3 ${H / 2})`}>{H} m</text>
        </g>
      </svg>
    </div>
    <div className="lp-gpus">
      <div className="lp-tiles" style={{ gridTemplateColumns: `repeat(${tiles},1fr)` }}>
        {Array.from({ length: tiles }, (_, i) => <i key={i} style={{ '--on': span(p, .16 + i * .036, .2 + i * .036) } as React.CSSProperties}><b>{data.video.gpu_containers > 20 ? '' : 'L4'}</b></i>)}
      </div>
      <p><b>{Math.round(data.video.frames_processed * done).toLocaleString('en-GB')}</b> / {data.video.frames_processed.toLocaleString('en-GB')} frames across {tiles} Modal GPU containers <span className="lp-tag">example</span></p>
    </div>
  </div>
}

/* 2. The moment, frozen */
function Freeze({ data, p, live }: { data: Mock; p: number; live?: Frame[] }) {
  const moment = data.moment
  const frozen = p >= .22
  const frame = useMemo(() => {
    if (frozen || !live) return moment.freeze_frame
    const t = moment.t - 3 * (1 - p / .22)
    return live.reduce((best, f) => Math.abs(f.t - t) < Math.abs(best.t - t) ? f : best, live[0])
  }, [frozen, live, moment, frozen ? 0 : Math.round(p * 140)])
  const by = (id: string) => moment.freeze_frame.players.find(q => q.id === id)
  const link = moment.beats[0]?.draw.find(d => d.type === 'link')
  const a = link && by(link.refs[0]), b = link && by(link.refs[1])
  const run = moment.beats[1]?.draw.find(d => d.type === 'run_arrow')
  const runner = run && by(run.refs[0])
  const line = moment.beats[1]?.draw.find(d => d.type === 'line')
  const drawn = span(p, .34, .52)
  const second = p > .64
  const ran = span(p, .68, .84)
  const say = second ? moment.beats[1].say : moment.beats[0]?.say ?? ''
  const typed = second ? span(p, .66, .84) : span(p, .38, .58)
  const zoom = ease(span(p, .24, .5)) - ease(span(p, .62, .74)) * .45
  const focus = a && b ? [(a.x + b.x) / 2 + 9, (a.y + b.y) / 2] : [W / 2, H / 2]
  const bars = ease(span(p, .22, .32))
  const flash = frozen ? 1 - span(p, .22, .3) : 0
  const length = a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0
  const pts = run && runner ? [[runner.x, runner.y], ...(run.points ?? [])] : []
  return <div className={'lp-freeze' + (frozen ? ' frozen' : '')}>
    <div className="lp-stagebar">
      <b>{frame.clock}</b>
      <span className={frozen ? 'hot' : ''}>{frozen ? 'Moment freeze' : 'Replay running'}</span>
      <em>{moment.title}</em>
    </div>
    <div className="lp-frame tilt">
      <div className="lp-zoom" style={{ transform: `scale(${1 + zoom * .75})`, transformOrigin: `${focus[0] / W * 100}% ${focus[1] / H * 100}%` }}>
        <svg viewBox={`-3 -3 ${W + 6} ${H + 6}`} role="img" aria-label="A frozen match moment with the gap between two defenders measured">
          <Lines/>
          {line?.points && <g opacity={span(p, .7, .78)}><path className="lp-dash" d={`M${line.points[0]}L${line.points[1]}`} stroke={tone(line.color)}/><text className="lp-mini" x={line.points[0][0] + 1} y="3.4" fill={tone(line.color)}>{line.label}</text></g>}
          {frame.players.map(q => <circle key={q.id} className="lp-dot" cx={q.x} cy={q.y} r="1.3" fill={TEAM[q.team]}/>)}
          <circle cx={frame.ball.x} cy={frame.ball.y} r=".8" fill="#fff" stroke="#0b0b0c" strokeWidth=".25"/>
          {a && b && link && <g stroke={tone(link.color)} fill="none">
            {[a, b].map((q, i) => <circle key={i} cx={q.x} cy={q.y} r="2.5" strokeWidth=".5" opacity={span(p, .28, .34)}/>)}
            <path d={`M${a.x} ${a.y}L${b.x} ${b.y}`} strokeWidth=".7" strokeDasharray={length} strokeDashoffset={length * (1 - drawn)}/>
            <g transform={`translate(${(a.x + b.x) / 2 + 6.4} ${(a.y + b.y) / 2})`} opacity={span(p, .5, .55)} stroke="none">
              <rect x="-4.6" y="-2" width="9.2" height="4" rx=".6" fill={tone(link.color)}/>
              <text className="lp-chip" y=".85" textAnchor="middle">{link.label ?? length.toFixed(1) + ' m'}</text>
            </g>
          </g>}
          {pts.length > 2 && <g stroke={tone(run?.color)} fill="none" opacity={ran ? 1 : 0}>
            <path d={`M${pts[0]}Q${pts[1]} ${pts[2]}`} strokeWidth=".7" pathLength="1" strokeDasharray="1" strokeDashoffset={1 - ran}/>
            {ran > .96 && <path d="M0 0L-3 -1.5L-2.3 0L-3 1.5Z" fill={tone(run?.color)} stroke="none" transform={`translate(${pts[2][0]} ${pts[2][1]}) rotate(${Math.atan2(pts[2][1] - pts[1][1], pts[2][0] - pts[1][0]) * 180 / Math.PI})`}/>}
          </g>}
        </svg>
      </div>
      <i className="lp-bar top" style={{ transform: `scaleY(${bars})` }}/>
      <i className="lp-bar bottom" style={{ transform: `scaleY(${bars})` }}/>
      <i className="lp-flash" style={{ opacity: flash }}/>
    </div>
    <p className="lp-caption" aria-label={say}><svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M3 8v4M7 5v10M11 3v14M15 7v6M19 9v2" stroke="currentColor" strokeWidth="2" fill="none"/></svg>
      <span>{say.slice(0, Math.round(say.length * typed))}<i className="lp-caret"/></span>
      <span className="lp-tag">example · synthetic match</span>
    </p>
  </div>
}

/* 3. You're the manager */
function Manager({ data, p }: { data: Mock; p: number }) {
  const { whatif, moment } = data
  const frame = moment.freeze_frame
  const link = moment.beats[0]?.draw.find(d => d.type === 'link')
  const mover = frame.players.find(q => q.id === link?.refs[1]) ?? frame.players[3]
  const anchor = frame.players.find(q => q.id === link?.refs[0]) ?? frame.players[2]
  const gap = Math.hypot(anchor.x - mover.x, anchor.y - mover.y) || 1
  const dir = [(anchor.x - mover.x) / gap, (anchor.y - mover.y) / gap]
  const STEP = 4
  const [held, setHeld] = useState<{ x: number; y: number } | null>(null)
  const [dragging, setDragging] = useState(false)
  const active = useRef(false)
  const svg = useRef<SVGSVGElement>(null)
  const auto = ease(span(p, .3, .68))
  const pos = held ?? { x: mover.x + dir[0] * STEP * auto, y: mover.y + dir[1] * STEP * auto }
  const f = clamp(((pos.x - mover.x) * dir[0] + (pos.y - mover.y) * dir[1]) / STEP)
  const { w, h } = whatif.before.control
  const chance = lerp(whatif.before.p_concede, whatif.after.p_concede, f) * 100
  const heat = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const g = heat.current?.getContext('2d')
    if (!g) return
    const image = g.createImageData(w, h)
    whatif.before.control.cells.forEach((v, i) => {
      const c = lerp(v, whatif.after.control.cells[i] ?? v, f), a = Math.abs(c - .5) * 2 * 215
      image.data.set(c < .5 ? [255, 176, 32, a * .72] : [255, 255, 255, a * .42], i * 4)
    })
    g.putImageData(image, 0, 0)
  }, [f, whatif, w, h])
  const point = (e: PointerEvent) => {
    const m = svg.current?.getScreenCTM()
    if (!m) return null
    return { x: (e.clientX - m.e) / m.a, y: (e.clientY - m.f) / m.d }
  }
  const drag = (e: PointerEvent) => {
    const q = point(e)
    if (!q) return
    const dx = q.x - mover.x, dy = q.y - mover.y, d = Math.hypot(dx, dy), k = d > 9 ? 9 / d : 1
    setHeld({ x: clamp(mover.x + dx * k, 1, W - 1), y: clamp(mover.y + dy * k, 1, H - 1) })
  }
  const others = frame.players.filter(q => q !== mover)
  return <div className="lp-manager">
    <div className="lp-frame">
      <canvas ref={heat} className="lp-heat" width={w} height={h} aria-hidden="true"/>
      <svg ref={svg} viewBox={`-3 -3 ${W + 6} ${H + 6}`} role="img" aria-label="Pitch control map that changes as a defender is dragged">
        <Lines/>
        {others.map(q => <circle key={q.id} className="lp-dot" cx={q.x} cy={q.y} r="1.3" fill={TEAM[q.team]}/>)}
        <circle cx={mover.x} cy={mover.y} r="1.8" fill="none" stroke="#fff" strokeWidth=".3" strokeDasharray=".8 .8" opacity=".7"/>
        <path d={`M${mover.x} ${mover.y}L${pos.x} ${pos.y}`} stroke="#fff" strokeWidth=".45" strokeDasharray="1 1"/>
        <circle cx={mover.x + dir[0] * STEP} cy={mover.y + dir[1] * STEP} r="2.6" fill="none" stroke="var(--safe)" strokeWidth=".35" opacity={f > .97 ? 0 : .8}/>
        <g className={'lp-grab' + (dragging ? ' held' : '')} transform={`translate(${pos.x} ${pos.y})`}
          onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); active.current = true; setDragging(true); drag(e) }}
          onPointerMove={e => active.current && drag(e)}
          onPointerUp={() => { active.current = false; setDragging(false) }} onPointerCancel={() => { active.current = false; setDragging(false) }}>
          <circle r="6" fill="transparent"/>
          {!held && <circle className="lp-ping" r="2.2" fill="none" stroke="#fff" strokeWidth=".4"/>}
          <circle r="3.1" fill="none" stroke="#fff" strokeWidth=".35"/>
          <circle r="2.2" fill={TEAM[mover.team]} stroke="#0b0b0c" strokeWidth=".45"/>
          <text className="lp-num" y=".95" textAnchor="middle">{mover.num}</text>
        </g>
      </svg>
      <p className="lp-hint">{held ? <button onClick={() => setHeld(null)}>Reset</button> : <>Drag number {mover.num}</>}</p>
    </div>
    <div className="lp-result">
      <div className="lp-chance" style={{ '--f': f } as React.CSSProperties}>
        <small>Chance of conceding, next 10 s</small>
        <b>{Math.round(chance)}<sup>%</sup></b>
        <i><u style={{ width: chance / (whatif.before.p_concede * 100) * 100 + '%' }}/></i>
        <span>{Math.round(whatif.before.p_concede * 100)}% → {Math.round(whatif.after.p_concede * 100)}% <span className="lp-tag">example</span></span>
      </div>
      <p className={'lp-say' + (f > .97 ? ' on' : '')}>“{whatif.say}”</p>
      <p className="lp-run">{whatif.n_rollouts.toLocaleString('en-GB')} rollouts · Modal {whatif.gpu} GPUs · {(whatif.ms / 1000).toFixed(2)} s <span className="lp-tag">example</span></p>
    </div>
  </div>
}

/* 4. Every line is proven */
function Proof({ data, p }: { data: Mock; p: number }) {
  const why = data.why
  const typed = span(p, .08, .42)
  const numbers = span(p, .42, .56)
  const tick = span(p, .58, .7)
  const error = Math.abs(why.computed - why.claimed)
  const spans = ['Replay feed', 'ClickHouse SQL', why.model, 'Claude pundit', 'Verifier']
  return <div className="lp-proof">
    <div className="lp-card">
      <header><span>Why this line?</span><b>{why.claim}</b></header>
      <pre aria-label={why.sql}><code>{why.sql.slice(0, Math.round(why.sql.length * typed))}</code><i className="lp-caret"/></pre>
      <dl style={{ opacity: .2 + numbers * .8 }}>
        <div><dt>Recomputed in ClickHouse</dt><dd>{(why.computed * ease(numbers)).toFixed(2)}</dd></div>
        <div><dt>Said on screen</dt><dd>{why.claimed}</dd></div>
        <div><dt>Tolerance</dt><dd>±{why.tolerance}</dd></div>
      </dl>
      <div className={'lp-verify' + (tick >= 1 && why.verified ? ' ok' : '')}>
        <svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true">
          <circle cx="24" cy="24" r="21" pathLength="1" strokeDasharray="1" strokeDashoffset={1 - span(tick, 0, .6)}/>
          <path d="M14 25l7 7 14-15" pathLength="1" strokeDasharray="1" strokeDashoffset={1 - span(tick, .5, 1)}/>
        </svg>
        <p><b>{tick < 1 ? 'Checking' : why.verified ? 'Verified' : 'Not verified'}</b><span style={{ opacity: tick }}>|{why.computed} − {why.claimed}| = {error.toFixed(2)}, inside ±{why.tolerance}</span></p>
      </div>
    </div>
    <div className="lp-trace">
      <p><b>Langfuse trace</b><span className="lp-tag">example · timings not to scale</span></p>
      <ol>{spans.map((s, i) => <li key={s} style={{ '--on': span(p, .7 + i * .045, .76 + i * .045), '--i': i } as React.CSSProperties}><span>{s}</span><i/></li>)}</ol>
    </div>
  </div>
}

export function Story({ data }: { data: Mock }) {
  const [live, setLive] = useState<Frame[]>()
  useEffect(() => { frames().then(setLive).catch(() => {}) }, [])
  return <div id="story" className="lp-story">
    <Chapter id="track" n={1} title={<>Every frame, <em>tracked.</em></>}
      body="The match video goes to Modal. GPUs find every player in every frame and turn pixels into pitch metres, so the models reason about real distances."
      visual={p => <Track data={data} p={p}/>}/>
    <Chapter id="moment" n={2} title={<>The moment, <em>frozen.</em></>}
      body="When the shape breaks, play stops by itself. The gap is drawn on the grass in metres, and the pundit tells you what you are looking at."
      visual={p => <Freeze data={data} p={p} live={live}/>}/>
    <Chapter id="manager" n={3} title={<>You’re the <em>manager.</em></>}
      body="Drag a defender. Modal GPUs play out thousands of futures, and the pitch-control map redraws with the new chance of conceding."
      visual={p => <Manager data={data} p={p}/>}/>
    <Chapter id="proof" n={4} title={<>Every line is <em>proven.</em></>}
      body="Tap any drawing to see the query behind it. A verifier recomputes the number in ClickHouse before it reaches the screen, and the whole trace is kept in Langfuse."
      visual={p => <Proof data={data} p={p}/>}/>
  </div>
}
