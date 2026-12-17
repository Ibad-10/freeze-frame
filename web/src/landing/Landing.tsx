import { useEffect, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import '@fontsource/barlow-condensed/latin-600.css'
import '@fontsource/barlow-condensed/latin-800.css'
import '@fontsource/barlow-condensed/latin-800-italic.css'
import '@fontsource-variable/geist'
import './landing.css'
import still from './hero-still.jpg'
import { frames, mock, TEAM } from './data'
import type { Mock } from './data'
import type { Hero as Scene } from './HeroScene'
import { playChapter, reduced, useProgress } from './scroll'
import { Story } from './Story'
import { go } from '../router'

const APP = '/app?view=live'
const VIDEO = '/app?view=video'
const CALL = '/app?view=live&call=1'
const open = (to: string) => (e: MouseEvent) => {
  if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  e.preventDefault()
  go(to)
}
const enter = open(APP)

function Arrow() {
  return <svg className="lp-arrow" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M3 10h13M11 4.5 16.5 10 11 15.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="square"/></svg>
}

function Brand() {
  return <a className="lp-brand" href="/" aria-label="Freeze Frame home"><i aria-hidden="true"/>Freeze<span>Frame</span></a>
}

function Nav() {
  return <nav className="lp-nav" aria-label="Main">
    <Brand/>
    <div className="lp-links">
      <a href={APP} onClick={enter}>Live match</a>
      <a href={VIDEO} onClick={open(VIDEO)}>Video</a>
      <a className="lp-how" href="#story" aria-current="page">How it works</a>
      <a href="/how.html">Under the hood</a>
    </div>
    <a className="lp-call" href={CALL} onClick={open(CALL)} aria-label="Call the Gaffer">
      <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg>
      <span>Call the Gaffer</span>
    </a>
  </nav>
}

function Hero({ data }: { data?: Mock }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const label = useRef<HTMLDivElement>(null)
  const clock = useRef<HTMLSpanElement>(null)
  const scene = useRef<Scene | null>(null)
  const [mode, setMode] = useState<'loading' | 'live' | 'still'>('loading')
  const [feed, setFeed] = useState<{ players: number; hz: number }>()
  const hero = useProgress<HTMLElement>('exit', p => scene.current?.scroll(p))
  const head = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (!data) return
    if (reduced()) { setMode('still'); return }
    let dead = false
    Promise.all([frames(), import('./HeroScene')]).then(([list, three]) => {
      if (dead || !canvas.current) return
      const link = data.moment.beats.flatMap(b => b.draw).find(d => d.type === 'link')?.refs ?? []
      scene.current = three.createHero(canvas.current, list, TEAM, link, {
        label(x, y, text, show) {
          const el = label.current
          if (!el) return
          el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%)`
          const r = head.current?.getBoundingClientRect()
          el.style.opacity = show && !(r && x > r.left - 40 && x < r.right + 40 && y > r.top - 44 && y < r.bottom + 16) ? '1' : '0'
          if (el.textContent !== text) el.textContent = text
        },
        clock(text) { if (clock.current) clock.current.textContent = text },
        ready() { setMode('live') },
        weak() { scene.current?.dispose(); scene.current = null; setMode('still') }
      })
      ;(window as unknown as { __lpTier?: () => number }).__lpTier = () => scene.current?.tier() ?? 3
      setFeed({ players: list[0].players.length, hz: Math.round(1 / (list[1].t - list[0].t)) })
    }).catch(() => setMode('still'))
    return () => { dead = true; scene.current?.dispose(); scene.current = null }
  }, [data])
  const watch = () => {
    const el = document.getElementById('moment')
    if (el) playChapter(el)
  }
  return <header className={'lp-hero ' + mode} ref={hero}>
    <div className="lp-scene" aria-hidden="true">
      <img className="lp-still" src={still} alt=""/>
      {mode !== 'still' && <canvas ref={canvas}/>}
      {mode === 'live' && <div className="lp-measure" ref={label}/>}
      <div className="lp-scrim"/>
    </div>
    <div className="lp-hero-copy">
      <p className="lp-eyebrow"><i/> Matchday · live models on Modal GPUs</p>
      <h1 ref={head}>
        <span><b>Insight at the</b></span>
        <span><b><em>speed</em> of the match.</b></span>
      </h1>
      <p className="lp-sub">Live models on Modal GPUs read every frame, freeze the moment that matters, and explain it while the game is still on.</p>
      <div className="lp-cta">
        <a className="lp-btn" href={APP} onClick={enter}>Enter the live match <Arrow/></a>
        <button className="lp-btn ghost" onClick={watch}><svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M5 3.5v13l11-6.5z" fill="currentColor"/></svg> Watch a moment</button>
      </div>
    </div>
    {mode === 'live' && feed && <p className="lp-feed">
      <b><span ref={clock}>00:00</span></b>
      <span>Replay · {feed.players} players at {feed.hz} Hz · gap measured live in metres</span>
      <em>synthetic tracking data</em>
    </p>}
    <a className="lp-scroll" href="#story" aria-label="Scroll to how it works"><i/></a>
  </header>
}

const PITCH = 'A real match plays through the pipeline. Freeze Frame spots the moment that matters, stops play, draws it on the grass in real metres and explains it while the game is still on. Then you take over as manager.'

function Manifesto() {
  const ref = useProgress<HTMLElement>('through')
  const words = PITCH.split(' ')
  return <section className="lp-manifesto" ref={ref} aria-label="What Freeze Frame does">
    <p className="lp-kicker">A live second screen for fans</p>
    <p className="lp-words">{words.map((w, i) => <span key={i} style={{ '--w': i / words.length } as React.CSSProperties}>{w} </span>)}</p>
  </section>
}

const STACK = [
  ['Modal GPUs', 'Pitch control and what-if rollouts, fanned out with .map()'],
  ['Modal Sandboxes', 'Runs model-written analysis code in isolation'],
  ['ClickHouse', 'Every player-frame; metrics and verifier checks in SQL'],
  ['Langfuse', 'One trace per moment behind the Why card'],
  ['ElevenLabs', 'The pundit\u2019s voice']
]

function Stack() {
  return <section className="lp-stack" id="stack" aria-label="Stack">
    <p className="lp-kicker">Built on</p>
    <ul>
      {STACK.map(([name, job]) => <li key={name}><b>{name}</b><span>{job}</span></li>)}
    </ul>
  </section>
}

function Finale() {
  return <section className="lp-finale">
    <p className="lp-kicker">Kick-off</p>
    <h2>The match is on.<br/><em>Take the touchline.</em></h2>
    <a className="lp-btn" href={APP} onClick={enter}>Enter the live match <Arrow/></a>
    <p className="lp-note">No sign-in needed. Opens the replay with the live pipeline.</p>
  </section>
}

function Footer() {
  return <footer className="lp-footer">
    <Brand/>
    <p>Video: SoccerTrack v2 (Scott et al.), CC BY 4.0 · Events: StatsBomb open data · Tracking: Metrica sample data</p>
    <p>Scenes on this page are drawn from synthetic mock data. Figures marked “example” are illustrations, not results.</p>
    <p className="lp-built">Built at Craven Cottage · Cottage Clásico ’26 · Built for The Moment Machine challenge (Modal)</p>
  </footer>
}

export default function Landing() {
  const [data, setData] = useState<Mock>()
  useEffect(() => {
    const root = document.documentElement
    const title = document.title
    root.classList.add('lp-page')
    root.classList.toggle('lp-capture', location.search.includes('capture'))
    document.title = 'Freeze Frame | Insight at the speed of the match'
    mock().then(setData).catch(() => {})
    return () => { root.classList.remove('lp-page', 'lp-capture'); document.title = title }
  }, [])
  useEffect(() => {
    if (!data || !/^#[a-z]+$/.test(location.hash)) return
    const id = requestAnimationFrame(() => document.querySelector(location.hash)?.scrollIntoView({ behavior: 'instant' }))
    return () => cancelAnimationFrame(id)
  }, [data])
  return <div className="lp">
    <Nav/>
    <Hero data={data}/>
    <main>
      <Manifesto/>
      {data && <Story data={data}/>}
      <Stack/>
      <Finale/>
    </main>
    <Footer/>
    <div className="lp-grain" aria-hidden="true"/>
  </div>
}
