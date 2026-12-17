export type Side = 'home' | 'away'
export const TEAM: Record<Side, string> = { home: '#ffffff', away: '#b3122e' }
export type Player = { id: string; num: number; team: Side; x: number; y: number }
export type Frame = { t: number; clock: string; ball: { x: number; y: number }; players: Player[] }
export type Draw = { type: string; refs: string[]; label?: string; points?: number[][]; color?: string }
export type Moment = { t: number; title: string; freeze_frame: Frame; beats: { say: string; draw: Draw[] }[]; _synthetic?: boolean }
export type Match = { home: { color: string; short: string }; away: { color: string; short: string }; _synthetic?: boolean }
export type Control = { w: number; h: number; cells: number[] }
export type WhatIf = { n_rollouts: number; containers: number; gpu: string; ms: number; before: { p_concede: number; control: Control }; after: { p_concede: number; control: Control }; say: string; _synthetic?: boolean }
export type Why = { claim: string; sql: string; computed: number; claimed: number; tolerance: number; verified: boolean; model: string; _synthetic?: boolean }
export type Video = { fps: number; gpu_containers: number; frames_processed: number; ms: number; _synthetic?: boolean }
export type Mock = { match: Match; moment: Moment; whatif: WhatIf; why: Why; video: Video }

const cache = new Map<string, Promise<unknown>>()
function get<T>(name: string) {
  if (!cache.has(name)) cache.set(name, fetch(`/mock/${name}.json`).then(r => {
    if (!r.ok) throw Error(name + ' unavailable')
    return r.json()
  }))
  return cache.get(name) as Promise<T>
}
export const frames = () => get<Frame[]>('frames')
export async function mock(): Promise<Mock> {
  const [match, moment, whatif, why, video] = await Promise.all([get<Match>('match'), get<Moment>('moment'), get<WhatIf>('whatif'), get<Why>('why'), get<Video>('video')])
  return { match, moment, whatif, why, video }
}
