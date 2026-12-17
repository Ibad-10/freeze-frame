import { useEffect, useRef } from 'react'

export const reduced = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
export const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v))
export const span = (p: number, from: number, to: number) => clamp((p - from) / (to - from))
export const ease = (t: number) => t * t * (3 - 2 * t)

type Fn = (p: number, el: HTMLElement) => void
export type Mode = 'pin' | 'exit' | 'through'
type Item = { fn?: Fn; mode: Mode; last: number }
const items = new Map<HTMLElement, Item>()
let raf = 0

function measure() {
  raf = 0
  const vh = innerHeight
  const still = reduced()
  for (const [el, item] of items) {
    const r = el.getBoundingClientRect()
    const travel = r.height - vh
    const p = item.mode === 'through' ? (still ? 1 : clamp((vh - r.top) / (vh + r.height)))
      : item.mode === 'exit' ? clamp(-r.top / (r.height || 1))
      : still ? 1 : travel > 8 ? clamp(-r.top / travel) : clamp(-r.top / (r.height || 1))
    if (Math.abs(p - item.last) < .0004) continue
    item.last = p
    el.style.setProperty('--p', p.toFixed(4))
    item.fn?.(p, el)
  }
}
const request = () => { if (!raf) raf = requestAnimationFrame(measure) }

export function track(el: HTMLElement, mode: Mode, fn?: Fn) {
  if (!items.size) {
    addEventListener('scroll', request, { passive: true })
    addEventListener('resize', request)
  }
  items.set(el, { fn, mode, last: -1 })
  request()
  return () => {
    items.delete(el)
    if (!items.size) {
      removeEventListener('scroll', request)
      removeEventListener('resize', request)
    }
  }
}

export function useProgress<T extends HTMLElement>(mode: Mode, fn?: Fn) {
  const ref = useRef<T>(null)
  const latest = useRef(fn)
  latest.current = fn
  useEffect(() => ref.current ? track(ref.current, mode, (p, el) => latest.current?.(p, el)) : undefined, [mode])
  return ref
}

let playing = 0
export function playChapter(el: HTMLElement, ms = 7000) {
  const id = ++playing
  const top = el.getBoundingClientRect().top + scrollY
  const travel = Math.max(0, el.offsetHeight - innerHeight)
  if (reduced() || !travel) { scrollTo({ top, behavior: 'instant' }); return }
  const from = scrollY
  const lead = 700
  const start = performance.now()
  const stop = () => { playing++; ['wheel', 'touchstart', 'keydown', 'pointerdown'].forEach(n => removeEventListener(n, stop)) }
  ;['wheel', 'touchstart', 'keydown', 'pointerdown'].forEach(n => addEventListener(n, stop, { passive: true }))
  function step(now: number) {
    if (id !== playing) return
    const t = now - start
    scrollTo({ top: t < lead ? from + (top - from) * ease(t / lead) : top + travel * .96 * clamp((t - lead) / ms), behavior: 'instant' })
    if (t < lead + ms) requestAnimationFrame(step)
    else stop()
  }
  requestAnimationFrame(step)
}
