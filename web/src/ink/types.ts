export type InkKind = 'ring' | 'arrow' | 'line' | 'gap' | 'zone' | 'spotlight' | 'badge' | 'check' | 'cross'
export type InkTone = 'neutral' | 'good' | 'bad' | 'key'

/**
 * A draw object. Takes the telestrator fields (`kind`, `tone`, `at_word`) and also the
 * contract's draw objects as they are (`type`, `color`), so a beat's `draw` array can be
 * passed straight in.
 */
export type DrawObject = {
  id?: string
  kind?: InkKind | string
  type?: string
  refs?: string[]
  points?: number[][]
  label?: string
  tone?: InkTone | string
  color?: string
  at_word?: number
  number?: number
  why_id?: string
}

export type InkWord = { w?: string; word?: string; start?: number; start_s?: number }

export type InkLayerProps = {
  marks: DrawObject[]
  /** Pitch metres to pixels inside this layer's box. */
  toScreen: (x_m: number, y_m: number) => [number, number] | number[]
  playerPos: (id: string) => [number, number] | number[] | null | undefined
  words?: InkWord[] | null
  audio?: HTMLAudioElement | null
  playing?: boolean
  onMarkClick?: (mark: DrawObject) => void
  penEnabled?: boolean
  /** Index of the word being spoken, on the same clock the marks use. For captions. */
  onWord?: (index: number) => void
  /** False during live play: the layer draws nothing, and marks on screen fade out once. Default true. */
  frozen?: boolean
  /** Identity of the beat, e.g. `${moment_id}:${beatIndex}`. Marks drawn under a key are never replayed on a remount. */
  beatKey?: string
  /** Ring radius in pitch metres. 2.5 suits player discs; about 1.2 suits players in footage. */
  ringMetres?: number
  className?: string
}

const kinds: Record<string, InkKind> = {
  ring: 'ring', circle: 'ring', what_if: 'ring',
  arrow: 'arrow', run_arrow: 'arrow', pass_arrow: 'arrow', ghost_run: 'arrow',
  line: 'line', gap: 'gap', link: 'gap', bracket: 'gap',
  zone: 'zone', spotlight: 'spotlight', badge: 'badge', countdown: 'badge',
  check: 'check', cross: 'cross',
}
const tones: Record<string, InkTone> = {
  neutral: 'neutral', good: 'good', bad: 'bad', key: 'key',
  safe: 'good', danger: 'bad', accent: 'key', warn: 'key',
}

export function kindOf(m: DrawObject): InkKind { return kinds[m.kind ?? m.type ?? ''] ?? 'ring' }
export function toneOf(m: DrawObject): InkTone {
  const t = tones[m.tone ?? m.color ?? '']
  if (t && t !== 'neutral') return t
  if (!t && (m.kind ?? m.type) === 'what_if') return 'key'
  const k = kindOf(m)
  return k === 'check' ? 'good' : k === 'cross' ? 'bad' : 'neutral'
}
