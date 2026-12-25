import { useEffect, useRef, useState } from 'react'
import { ChevronDown, ExternalLink, Mic, MicOff, Send, Square, Volume2, X } from 'lucide-react'
import { media, mock, saved, savedAsks } from '../api'
import { GpuOff } from '../GpuOff'
import './ask.css'

export type AskMark = {
  type: string; kind?: string; refs: string[]; tone?: string; color?: string; label?: string
  at_word?: number; points?: number[][]; why_id?: string
}
export type AskWord = { w: string; start: number }
export type AskNumber = { label: string; value: number; shown?: string; sql: string; source?: string }
export type AskAnswer = {
  id: string; question: string; t: number; answer: string; say: string; draw: AskMark[]; numbers: AskNumber[]
  verified: boolean; trace_url?: string | null; audio_url?: string; words?: AskWord[]; cached?: boolean; ms?: number
  steps?: { tool: string; ms?: number }[]; _synthetic?: boolean; follow_ups?: string[]
}
export type AskDrawMeta = { say: string; words: AskWord[] | null; audio: HTMLAudioElement | null }
type Props = {
  playerId: string
  t: number
  name?: string
  onDraw?: (marks: AskMark[], meta?: AskDrawMeta) => void
}
type Step = { kind: string; text: string }

const SUGGESTIONS = ['Is he tired?', 'Should he come off?', "Who's he marking?"]
const STEP_LABEL: Record<string, string> = {
  scene: 'ClickHouse', monitor: 'Load card', think: 'Mistral', query: 'ClickHouse', python: 'Modal Sandbox', verify: 'Verifier', voice: 'Voice',
}
const enc = encodeURIComponent
const OFF = 'gpu-off'

function synthetic(id: string, question: string, t: number): AskAnswer {
  return {
    id, question, t, _synthetic: true, verified: true, numbers: [], trace_url: null,
    answer: 'Synthetic example: connect the live backend to ask real questions about this player.',
    say: 'Connect the live backend to ask about this player.',
    draw: [{ type: 'ring', kind: 'ring', refs: [id], tone: 'key', at_word: 0 }],
  }
}

type Recognition = { lang: string; interimResults: boolean; maxAlternatives: number; start(): void; stop(): void
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onend: (() => void) | null; onerror: (() => void) | null }
function recognizer(): Recognition | null {
  const w = window as unknown as Record<string, new () => Recognition>
  const R = w.SpeechRecognition || w.webkitSpeechRecognition
  return R ? new R() : null
}

export function AskPlayer({ playerId, t, name, onDraw }: Props) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [steps, setSteps] = useState<Step[]>([])
  const [result, setResult] = useState<AskAnswer>()
  const [past, setPast] = useState<AskAnswer[]>([])
  const [pending, setPending] = useState('')
  const [error, setError] = useState('')
  const [ready, setReady] = useState<Record<string, boolean>>({})
  const [listening, setListening] = useState(false)
  const [word, setWord] = useState(-1)
  const [open, setOpen] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const time = useRef(t)
  time.current = t
  const stop = useRef<() => void>(() => {})
  const audio = useRef<HTMLAudioElement | null>(null)
  const rec = useRef<Recognition | null>(null)
  const sheet = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (open && !matchMedia('(max-width:720px)').matches)
      sheet.current?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }, [open, result, steps.length])
  const hasMic = typeof window !== 'undefined' && !!((window as unknown as Record<string, unknown>).SpeechRecognition
    || (window as unknown as Record<string, unknown>).webkitSpeechRecognition)
  const who = name || 'this player'
  const bucket = Math.floor(t / (saved ? 1 : 30)) // saved answers expire by the second

  useEffect(() => {
    if (mock) return
    let live = true
    if (saved) {
      savedAsks<AskAnswer>(playerId, time.current)
        .then(all => { if (live) setReady(Object.fromEntries(all.map(a => [a.question, true]))) }).catch(() => {})
      return () => { live = false }
    }
    fetch(media(`/api/player/${enc(playerId)}/ask/suggest?t=${time.current.toFixed(1)}`), { signal: AbortSignal.timeout(6000) })
      .then(r => r.ok ? r.json() : null)
      .then(d => { if (live && d?.suggestions) setReady(Object.fromEntries(d.suggestions.map((s: { question: string; ready: boolean }) => [s.question, s.ready]))) })
      .catch(() => {})
    return () => { live = false }
  }, [playerId, bucket])

  useEffect(() => () => { stop.current(); silence(); onDraw?.([]) }, [playerId])

  const pacer = useRef(0)
  function silence() {
    audio.current?.pause()
    audio.current = null
    clearInterval(pacer.current)
    if ('speechSynthesis' in window) speechSynthesis.cancel()
    setSpeaking(false)
  }
  function pace(n: number) {
    clearInterval(pacer.current)
    let i = 0
    setWord(0)
    pacer.current = window.setInterval(() => {
      i++
      setWord(i)
      if (i >= n) { clearInterval(pacer.current); setSpeaking(false) }
    }, 280)
  }

  async function voice(a: AskAnswer) {
    silence()
    let url = a.audio_url, words = a.words ?? null
    if (!url && !a._synthetic && !mock && !saved) {
      try {
        const r = await fetch(media('/api/ask/speak'), {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: a.say }),
          signal: AbortSignal.timeout(4000),
        })
        const v = r.ok ? await r.json() : null
        if (v?.audio_url) { url = v.audio_url; words = v.words ?? null }
      } catch { /* falls back to the browser voice */ }
    }
    const n = a.say.split(/\s+/).length
    if (url && words?.length) {
      const el = new Audio(media(url))
      audio.current = el
      onDraw?.(a.draw, { say: a.say, words, audio: el })
      const tick = () => {
        if (audio.current !== el) return
        const now = el.currentTime
        let i = 0
        for (let k = 0; k < words.length && words[k].start <= now; k++) i = k
        setWord(i)
        if (!el.paused && !el.ended) requestAnimationFrame(tick)
      }
      el.onplay = () => { setSpeaking(true); requestAnimationFrame(tick) }
      el.onended = () => { setSpeaking(false); setWord(n) }
      el.play().catch(() => { onDraw?.(a.draw, { say: a.say, words: null, audio: null }); setSpeaking(true); pace(n) })
      setWord(0)
      return
    }
    onDraw?.(a.draw, { say: a.say, words: null, audio: null })
    setSpeaking(true)
    pace(n)
    if ('speechSynthesis' in window && a.say) {
      const u = new SpeechSynthesisUtterance(a.say)
      u.lang = 'en-GB'
      u.rate = 1.1
      speechSynthesis.speak(u)
    }
  }

  function finish(a: AskAnswer) {
    setBusy(false)
    if (!a?.answer?.trim() || !a.say) {
      console.warn('ask: empty answer', a)
      setError('No answer came back for that one. Try asking another way.')
      return
    }
    setResult(a)
    voice(a)
  }

  function replay(a: AskAnswer) {
    silence()
    if (!a.audio_url) { voice(a); return }
    const el = new Audio(media(a.audio_url))
    audio.current = el
    onDraw?.(a.draw, { say: a.say, words: a.words ?? null, audio: el })
    el.onplay = () => setSpeaking(true)
    el.onended = () => setSpeaking(false)
    el.play().catch(() => setSpeaking(false))
  }

  async function post(question: string, at: number, history: { q: string; a: string }[]) {
    const r = await fetch(media(`/api/player/${enc(playerId)}/ask`), {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question, t: at, history }),
      signal: AbortSignal.timeout(70000),
    })
    if (!r.ok) throw Error(`ask ${r.status}`)
    return r.json() as Promise<AskAnswer>
  }

  function ask(raw: string) {
    const question = raw.trim()
    if (!question || busy) return
    stop.current()
    silence()
    onDraw?.([])
    const thread = [...past, ...(result ? [result] : [])].filter(r => r.verified && !r._synthetic).slice(-6)
    const history = thread.slice(-4).map(r => ({ q: r.question, a: r.answer }))
    setPast(thread)
    setText('')
    setOpen(true)
    setError('')
    setResult(undefined)
    setSteps([])
    setBusy(true)
    setPending(question)
    const at = +time.current.toFixed(1)
    if (mock) { setTimeout(() => finish(synthetic(playerId, question, at)), 500); return }
    if (saved) {
      let current = true
      stop.current = () => { current = false }
      savedAsks<AskAnswer>(playerId, at).then(all => {
        if (!current) return
        const hit = all.find(a => a.question === question)
        if (hit) finish({ ...hit, cached: true, follow_ups: [] })
        else { setBusy(false); setError(OFF) }
      }).catch(() => { if (current) { setBusy(false); setError('No answer right now. Try again in a moment.') } })
      return
    }
    let done = false
    const h = history.length ? `&h=${enc(JSON.stringify(history))}` : ''
    const src = new EventSource(media(`/api/player/${enc(playerId)}/ask/stream?q=${enc(question)}&t=${at}${h}`))
    const fallback = () => {
      if (done) return
      done = true
      src.close()
      post(question, at, history).then(finish).catch(() => { setBusy(false); setError('No answer right now. Try again in a moment.') })
    }
    const watchdog = setTimeout(fallback, 75000)
    stop.current = () => { done = true; clearTimeout(watchdog); src.close() }
    src.addEventListener('step', e => {
      try { const s = JSON.parse((e as MessageEvent).data) as Step; setSteps(p => [...p, s]) } catch { /* ignore */ }
    })
    src.addEventListener('answer', e => {
      done = true
      clearTimeout(watchdog)
      src.close()
      try { finish(JSON.parse((e as MessageEvent).data)) } catch { setBusy(false); setError('The answer could not be read.') }
    })
    src.addEventListener('error', e => {
      const data = (e as MessageEvent).data
      if (data) { done = true; clearTimeout(watchdog); src.close(); setBusy(false); setError('No answer right now. Try again in a moment.') }
      else { clearTimeout(watchdog); fallback() }
    })
  }

  function listen() {
    if (listening) { rec.current?.stop(); return }
    const r = recognizer()
    if (!r) return
    rec.current = r
    r.lang = 'en-GB'
    r.interimResults = false
    r.maxAlternatives = 1
    r.onresult = e => { const said = e.results[0]?.[0]?.transcript ?? ''; setText(said); if (said) ask(said) }
    r.onend = () => setListening(false)
    r.onerror = () => setListening(false)
    setListening(true)
    r.start()
  }

  function close() {
    stop.current()
    silence()
    onDraw?.([])
    setOpen(false)
    setBusy(false)
  }

  const words = result?.say.split(/\s+/) ?? []
  return <section className="ask" aria-label={`Ask about ${who}`}>
    <div className="ask-head"><b>Ask about {who}</b><small>Answers from tracking data, checked</small></div>
    <div className="ask-chips" role="list">
      {SUGGESTIONS.map(q => <button key={q} role="listitem" className="ask-chip" disabled={busy} onClick={() => ask(q)}>
        {ready[q] && <i className="ask-ready" aria-label="answer ready" />}{q}
      </button>)}
    </div>
    <form className="ask-input" onSubmit={e => { e.preventDefault(); ask(text) }}>
      <input value={text} onChange={e => setText(e.target.value)} placeholder={listening ? 'Listening…' : `Why did he lose the ball there?`}
        aria-label={`Your question about ${who}`} enterKeyHint="send" maxLength={300} />
      {hasMic && <button type="button" className={listening ? 'ask-mic on' : 'ask-mic'} onClick={listen}
        aria-label={listening ? 'Stop listening' : 'Ask by voice'} aria-pressed={listening}>
        {listening ? <MicOff size={20} /> : <Mic size={20} />}
      </button>}
      <button type="submit" aria-label="Ask" disabled={busy || !text.trim()}><Send size={19} /></button>
    </form>
    {open && <div ref={sheet} className="ask-sheet" role="dialog" aria-label="Answer" aria-live="polite">
      <div className="ask-grab" aria-hidden />
      <div className="ask-sheet-head">
        <small>Chat about {who}</small>
        <div>
          {speaking && <button aria-label="Stop voice" onClick={() => { silence(); setWord(1e4) }}><Square size={16} /></button>}
          <button aria-label="Close answer" onClick={close}><X size={20} /></button>
        </div>
      </div>
      {past.map((p, i) => <div className="ask-turn" key={i}>
        <p className="ask-q">{p.question}</p>
        <div className="ask-a"><p>{p.answer}</p>
          <button aria-label="Play this answer" onClick={() => replay(p)}><Volume2 size={17} /></button></div>
      </div>)}
      <p className="ask-q">{result?.question ?? pending}</p>
      {busy && <ol className="ask-steps">
        {steps.length === 0 && <li className="now">Starting…</li>}
        {steps.map((s, i) => <li key={i} className={i === steps.length - 1 ? 'now' : ''}>
          <span>{STEP_LABEL[s.kind] ?? s.kind}</span>{s.text}
        </li>)}
      </ol>}
      {error === OFF ? <GpuOff>New questions need the live server, which is switched off. Questions with a dot have a saved answer.</GpuOff>
        : error && <p className="ask-error" role="alert">{error}</p>}
      {result && <>
        <p className="ask-say" aria-label={result.say}>{words.slice(0, Math.max(0, word + 1)).map((w, i) =>
          <span key={i} aria-hidden className={i === word && speaking ? 'on' : 'past'}>{w} </span>)}</p>
        {word >= words.length && result.answer !== result.say && <p className="ask-answer">
          {result.answer.split(/\s+/).map((w, i) => <span key={i} style={{ animationDelay: `${i * 40}ms` }}>{w} </span>)}
        </p>}
        <div className="ask-meta">
          {result._synthetic ? <span className="ask-badge">Synthetic</span>
            : <span className={result.verified ? 'ask-badge ok' : 'ask-badge'}>{result.verified ? 'Numbers checked' : 'No verified answer'}</span>}
          {result.cached && <span className="ask-badge">Precomputed</span>}
          {!result.cached && result.ms != null && <span>{(result.ms / 1000).toFixed(1)} s</span>}
          {result.trace_url && <a href={result.trace_url} target="_blank" rel="noreferrer">Trace <ExternalLink size={13} /></a>}
          {!speaking && <button className="ask-replay" aria-label="Play this answer" onClick={() => replay(result)}><Volume2 size={17} /></button>}
        </div>
        {!!result.follow_ups?.length && <div className="ask-chips ask-follow">
          {result.follow_ups.map(f => <button key={f} className="ask-chip" disabled={busy} onClick={() => ask(f)}>{f}</button>)}
        </div>}
        {result.numbers.length > 0 && <details className="ask-numbers">
          <summary>Show the numbers <ChevronDown size={16} /></summary>
          <ul>{result.numbers.map((n, i) => <li key={i}>
            <div><span>{n.label}</span><b>{n.shown ?? n.value}</b></div>
            <small>{n.source === 'run_python' ? 'Python in a Modal Sandbox' : n.source === 'player_monitor' ? 'Load card SQL' : 'ClickHouse SQL'}</small>
            <pre>{n.sql}</pre>
          </li>)}</ul>
        </details>}
      </>}
    </div>}
  </section>
}

export default AskPlayer
