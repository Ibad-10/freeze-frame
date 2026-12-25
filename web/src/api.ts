export type Side = 'home' | 'away'
export type Team = {name:string; short:string; color:string}
export type XY = {x:number; y:number}
export type Move = XY & {id:string}
export type Player = Move & {name:string; short_name?:string; country?:string; position?:string; num:number; team:Side; visible:boolean; speed:number;load_risk?:{level:string};track_id?:number}
export const displayPlayer=(p:Player)=>`${p.num?`${p.num} · `:''}${p.short_name||p.name}`
export function named(text:string,players:Player[]) {
  return text.replace(/#P\d+\b/g,id=>{
    const p=players.find(q=>q.id===id)
    return p?.short_name||p?.name||'the player'
  }).replace(/#B\b/g,'the ball')
}
export type Frame = {t:number; clock:string; score:Record<Side,number>; period:number; players:Player[]; ball:XY}
export type Mark = {moment_id:string; title:string; kind:string; kind_label?:string;side?:string;t:number}
export type NetworkNode=XY & {name:string;num:number;team:string;actions:number}
export type Edge={from:string;to:string;passes:number;explain:string}
export type PlayEvent={id:string;t:number;kind:string;points:number[][]}
export type Area={x0:number;x1:number;y0:number;y1:number}
export async function plays():Promise<PlayEvent[]> {
  const res=await fetch('/plays_3943043.json',{signal:AbortSignal.timeout(4000)})
  if(!res.ok)throw Error('Events missing')
  return res.json()
}
export type Network={source:string;sql:string;buckets:{until_min:number;nodes:Record<string,NetworkNode>;edges:Edge[]}[]}
export async function network(video:boolean):Promise<Network> {
  const r=await fetch(video?'/video/support_network.json':'/players/network_3943043.json',{signal:AbortSignal.timeout(4500)})
  if(!r.ok)throw Error('Missing network')
  return r.json()
}
export type Match = Record<Side,Team> & {match_id:string;title:string; source:string; t0?:number; duration_s:number; moments_index:Mark[]; _synthetic?:boolean;roster?:Player[]|Record<string,Player>;excerpt?:{frames:Frame[];events:PlayEvent[]}}
export async function metricaExcerpt():Promise<Match>{
  const response=await fetch('/metrica_game1.json',{signal:AbortSignal.timeout(6000)})
  if(!response.ok)throw Error('Tracking unavailable')
  const {frames,events}=await response.json() as {frames:Pick<Frame,'t'|'players'|'ball'>[];events:PlayEvent[]}
  // First continuous passage from kick-off, before the first gap in ball tracking.
  const replay=frames.map(f=>({...f,period:1,clock:`00:${String(Math.floor(f.t)).padStart(2,'0')}`,score:{home:0,away:0}}))
  return {match_id:'metrica_game1',source:'metrica',title:'Metrica Sample Game 1',
    home:{name:'Home',short:'HOM',color:'#ffffff'},away:{name:'Away',short:'AWY',color:'#b3122e'},
    t0:replay[0].t,duration_s:replay.at(-1)!.t,moments_index:[],excerpt:{frames:replay,events}}
}
export async function playerPhotos(match:Match):Promise<Record<string,{photo:string}>> {
  if(match.match_id!=='3943043'||match._synthetic)return {}
  const response=await fetch('/players/players_3943043.json')
  return response.ok?response.json():{}
}
export type Draw = {type:string; refs:string[]; points?:number[][]; label?:string; color?:string; why_id:string;at_word?:number}
export type Beat = {say:string; draw:Draw[]; audio_url?:string; word_times?:{word:string; start_s:number}[]}
export type Line=Beat & {t:number;refs?:string[];kind?:string}
const speech=new Map<string,Promise<Beat>>()
export function spokenBeat(beat:Beat) {
  if(mock || beat.audio_url || !beat.say)return Promise.resolve(beat)
  if(!speech.has(beat.say)) {
    const voice=request<{audio_url?:string;words?:{w:string;start:number}[]}>('ask/speak',{text:beat.say})
      .then(d=>({...beat,audio_url:d.audio_url,word_times:d.words?.map(w=>({word:w.w,start_s:w.start}))}))
      .catch(()=>beat)
    speech.set(beat.say,voice)
  }
  return speech.get(beat.say)!.then(({audio_url,word_times})=>({...beat,audio_url,word_times}))
}
export type Fixture={match_id:string;title:string;competition?:string;sources:string[]}
export type LiveItem={kind:'tactics'|'fatigue'|'load';text:string;value?:number;player_id?:string;moment_id?:string;at_t?:number}
export async function commentary(id:string,start:number){
  const data=await request<Line[]|{lines:Line[]}>(`commentary?match_id=${encodeURIComponent(id)}&from_t=${start}&to_t=${start+60}`)
  return (Array.isArray(data)?data:data.lines).filter(l=>l.say && Number.isFinite(l.t)).map(l=>({...l,draw:l.draw??[]}))
}
export async function selectFixture(id:string) {
  const match=await request<Match>(`match?match_id=${encodeURIComponent(id)}`)
  if(match.match_id!==id || !match.home || !match.away || !Array.isArray(match.moments_index))throw Error('Match not ready')
  selectedMatch=id
  return match
}
export type Moment = Mark & {freeze_frame:Frame; beats:Beat[]; chips:string[]; verified:boolean; trace_url:string}
export type Insight = {t:number; text:string; refs:string[]}
export type Control = {w:number;h:number;cells:number[]}
type Outcome = {p_concede:number;control:Control;ci95?:number[]}
export type Simulation = {before:Outcome;after:Outcome;say:string;n_rollouts:number;containers:number;gpu:string;ms:number;trace_url?:string;_synthetic?:boolean;baseline?:{p_concede:number};delta?:{p_concede:number;ci95?:number[]}
  defending?:Side;space_won_m2?:number;headline?:{metric:string;before:number;after:number;delta:number;text:string}}
export type Evidence = {why_id:string;claim:string;refs:string[];sql:string;computed:number|null;claimed:number|null;tolerance:number|null;verified:boolean;model:string;langfuse_url?:string;trace_url?:string;_synthetic?:boolean;corrected?:boolean;engine?:string}
export type LoadRow = {id:string;name:string;series:number[];team:string;pct_change:number;red_zone:boolean;note:string;baseline:number;load_risk?:{level:string}}
export type Load = {players:LoadRow[];metric:string;window_min:number;source?:string;_synthetic?:boolean}
export type Answer = {answer:string;code:string;sandbox?:{ms:number;exit_code:number};trace_url?:string;draw:Draw[];_synthetic?:boolean}
export type Track = XY & {px:number;py:number;track_id:number;team:Side;id?:string;jersey?:number}
export type Overlay = {frame:number;players:Track[];ball?:XY & {px:number;py:number}}
export type VideoMoment=Mark & {beats:Beat[];trace_url?:string}
export async function videoMoments(video:Video):Promise<VideoMoment[]> {
  if(!mock && !video.clip_url.startsWith('/video/')) {
    try {
      const response=await request<VideoMoment[]|{moments:VideoMoment[]}>('moments?source=video')
      const moments=(Array.isArray(response)?response:response.moments).filter(m=>m.beats?.length)
      if(moments.length)return moments
    }catch{ /* Standalone clips can still show their measured freeze. */ }
  }
  if(!/2e57b9_0|sample_overlay/.test(video.clip_url))return []
  // The cached line-gap detection is at 9.5 s. The clip uses camera track
  // numbers, not the match store's renumbered #P ids.
  const t=9.5
  const tracks=video.overlay_frames.find(f=>f.frame===Math.round(t*video.fps))?.players
  const a=tracks?.find(p=>p.track_id===24), b=tracks?.find(p=>p.track_id===9)
  const runner=tracks?.find(p=>p.track_id===23)
  if(!a || !b || !runner)return []
  const gap=Math.hypot(a.x-b.x,a.y-b.y).toFixed(1)
  const refs=[`#P${a.track_id}`,`#P${b.track_id}`]
  const why_id='clip-distance'
  const built:VideoMoment[]=[{moment_id:'m_line_gap_95',kind:'line_gap',t,title:`${gap} m between defenders`,beats:[
    {say:'Stop it there! Watch these two defenders... look at the space between them.',draw:[
      {type:'ring',refs,why_id,at_word:1},
      {type:'line',refs:[...refs,'#P14','#P13'],why_id,at_word:6}]},
    {say:`That gap is ${gap} metres. ${gap} metres! And the runner is already level. That's a goal waiting to happen.`,draw:[
      {type:'link',refs,why_id,label:`${gap} m`,at_word:1,color:'danger'},
      {type:'run_arrow',refs:[`#P${runner.track_id}`],points:[[a.x-8,runner.y]],at_word:6,why_id}]}
  ]}]
  // FeedVideo prewarms these through spokenBeat only after sound is enabled.
  try{
    const extra=await fetch('/video/moments.json').then(r=>r.json()) as VideoMoment[]
    built.push(...extra); built.sort((a,b)=>a.t-b.t)
  }catch{ /* only the line-gap moment */ }
  return built
}
export type Video = {clip?:string;clip_url:string;fps:number;gpu?:string;gpu_containers:number;frames_processed:number;ms:number;status:string;overlay_frames:Overlay[];width?:number;height?:number;_synthetic?:boolean;team_colors?:Record<Side,string>;label?:string;timings?:{chunks?:{chunk:number;frames:number;total_s:number}[]}}
export type Forecast = {
  horizon_min:number;metric:string;p10:number[];p50:number[];p90:number[]
  below_80pct_at_min:number|null;n_sims:number;gpu?:{containers:number;ms:number};method:string
}
export type Profile = {
  id:string;name:string;short_name?:string;country?:string;num:number;team:Side;position:string;minutes_on:number;t:number;_synthetic?:boolean
  live:{speed_kmh:number;top_speed_kmh:number;distance_m:number;hsr_m:number;sprints:number}
  series:{minute_start:number;hsr_m:number;load_index:number}[]
  fatigue:{index:number|null;baseline_first15:number|null;pct_vs_first15:number|null;trend:string;explain:string};data_note?:string
  load_risk:{level:string;reasons:string[];label:string}
  forecast?:Forecast;suggestion?:string;why_id:string;trace_url?:string
}
export function playable(video?:Video) {
  return !!video?.clip_url && video.status!=='running'
}
export function credit(video:Video) {
  return /soccertrack/i.test(`${video.clip_url} ${video.label}`)?'Video: SoccerTrack v2 (Scott et al.), CC BY 4.0':'Video: research sample clip'
}

// The site plays saved answers from /snapshot (made by deploy/snapshot.py), so it needs no server and no GPU.
// Set VITE_LIVE_API to a running API to switch the live features back on.
const base = (import.meta.env.VITE_LIVE_API ?? '').replace(/\/+$/, '')
export let mock = base === 'mock' || new URLSearchParams(location.search).get('source')==='mock'
export const saved = !base && !mock
export let offline=false
let selectedMatch=''
const files=new Map<string,Promise<unknown>>()
function savedFile<T>(name:string):Promise<T> {
  if(!files.has(name))files.set(name,fetch(`/snapshot/${name}.json`,{signal:AbortSignal.timeout(20000)}).then(r=>{
    if(!r.ok)throw Error(`${name} was not saved`)
    return r.json()
  }).catch(e=>{files.delete(name);throw e}))
  return files.get(name) as Promise<T>
}
// One file per match minute, ten rows a second, distances in cm. deploy/snapshot.py documents the row.
async function savedFrame(t:number):Promise<Frame> {
  const tick=Math.max(0,Math.round(t*10))
  const [rows,who]=await Promise.all([savedFile<number[][]>(`frames/${Math.floor(tick/600)}`),
    savedFile<Pick<Player,'id'|'name'|'num'|'team'>[]>('players')])
  const row=rows[Math.min(tick%600,rows.length-1)]
  const [period,home,away,bx,by]=row
  const players:Player[]=[]
  for(let i=5;i<row.length;i+=5)players.push({...who[row[i]],x:row[i+1]/100,y:row[i+2]/100,speed:row[i+3]/100,visible:!!row[i+4]})
  const s=Math.floor(tick/10)
  return {t:tick/10,clock:`${String(Math.floor(s/60)).padStart(2,'0')}:${String(s%60).padStart(2,'0')}`,
    period,score:{home,away},ball:{x:bx/100,y:by/100},players}
}
async function savedAnswer(path:string,body?:unknown):Promise<unknown> {
  const [route,query]=path.split('?')
  const [kind,id='']=route.split('/').map(decodeURIComponent)
  const q=new URLSearchParams(query)
  if(kind==='match' || kind==='load')return savedFile(kind)
  if(kind==='moment')return savedFile(`moments/${id}`)
  if(kind==='why')return (await savedFile<Record<string,unknown>>('why'))[id]
  if(kind==='player'){
    // The latest saved minute at or before t, so the numbers never look ahead.
    const profiles=await savedFile<Record<string,Profile>>(`player/${id.replace('#','')}`)
    const minute=Math.max(...Object.keys(profiles).map(Number).filter(m=>m*60<=Number(q.get('t'))))
    return profiles[minute]
  }
  if(kind==='commentary')return (await savedFile<Line[]>(`commentary/${q.get('match_id')}`))
    .filter(l=>l.t>=Number(q.get('from_t')) && l.t<Number(q.get('to_t')))
  if(route==='ask/speak'){
    const line=(await savedFile<Record<string,Beat>>('speech'))[(body as {text:string}).text]
    return line && {audio_url:line.audio_url,words:line.word_times?.map(w=>({w:w.word,start:w.start_s}))}
  }
}
export async function savedWhatIf(moment_id:string) {
  return (await savedFile<Record<string,{move:Move;result:Simulation}>>('whatif'))[moment_id]
}
export async function savedAsks<T extends {t:number}>(id:string,t:number):Promise<T[]> {
  const all=(await savedFile<Record<string,T[]>>('player_asks'))[id]??[]
  // Same rule as the API: an answer holds for two minutes and never uses later data.
  return all.filter(a=>a.t<=t+.5 && t-a.t<=120).sort((a,b)=>b.t-a.t)
}
export function media(path:string) {
  const url=new URL(path, new URL((mock ? '' : base)+'/', location.origin))
  if(selectedMatch && /^\/api\/(player|ask)\//.test(path))url.searchParams.set('match_id',selectedMatch)
  return url.href
}
export function clipUrl(path:string) {
  if(path.startsWith('/video/')) return path
  return media(path.includes('/')?path:`/api/media/video/${encodeURIComponent(path)}`)
}
async function staticVideo():Promise<Video> {
  const response=await fetch('/video/video.json',{signal:AbortSignal.timeout(6000)})
  if(!response.ok)throw Error('Tracking not ready')
  return {...await response.json(),clip_url:'/video/sample_overlay.mp4'}
}
export async function trackingVideo(localOnly=false) {
  if(localOnly || mock || saved) return staticVideo()
  try {
    const data=await request<Video>('video')
    if(!data._synthetic)return data
  } catch { /* The bundled clip works without the match API. */ }
  return staticVideo()
}
export async function soccerTrack(){
  const response=await fetch('/video/soccertrack_118577_video.json',{signal:AbortSignal.timeout(3500)})
  if(!response.ok)throw Error('Tracking unavailable')
  return {...await response.json(),clip_url:'/video/soccertrack_118577_web.mp4'} as Video
}
const audioFiles=new Map<string,Promise<string>>()
export function narration(path:string) {
  const url=media(path)
  if(!audioFiles.has(url)) audioFiles.set(url,fetch(url,{signal:AbortSignal.timeout(9000)}).then(async response=>{
    if(!response.ok) throw Error('Audio unavailable')
    return URL.createObjectURL(await response.blob())
  }))
  return audioFiles.get(url)!
}
export async function request<T>(path:string, body?:unknown, useMock=mock):Promise<T> {
  if(saved && !useMock){
    const answer=await savedAnswer(path,body)
    if(!answer)throw Error(`${path.split(/[/?]/)[0]} needs the live API`)
    return answer as T
  }
  const scope=selectedMatch && !/[?&]match_id=/.test(path) && path!=='matches'
    ?`${path.includes('?')?'&':'?'}match_id=${encodeURIComponent(selectedMatch)}`:''
  const url = useMock ? `/mock/${path.split(/[/?]/)[0]}.json` : `${base}/api/${path}${scope}`
  const response = await fetch(url, {
    signal:AbortSignal.timeout(/^(match|video|live_insights|live\/start|moments\?)/.test(path)?2500:path==='ask/speak'?4000:body?50000:30000),
    ...(!useMock && body ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)} : {})
  })
  if (!response.ok) throw Error(`${path.split('/')[0]} unavailable (${response.status})`)
  const data = await response.json()
  if (!data || data.error) throw Error(`${path.split('/')[0]} unavailable`)
  return data
}
let frames:Frame[] = []
export async function frameAt(t:number) {
  if(mock)return frames[Math.min(frames.length-1,Math.max(0,Math.round((t-frames[0].t)*10)))]
  return saved?savedFrame(t):request<Frame>(`frame?t=${t.toFixed(1)}`)
}
export async function reconnect() {
  const match=await request<Match>('match',undefined,false)
  if(!match.home || !match.away || !Array.isArray(match.moments_index))throw Error('Match not ready')
  mock=false
  offline=false
  return match
}
export async function matchInfo() {
  const match = await request<Match>('match').catch(error=>{
    if(mock) throw error
    mock=true
    offline=true
    return request<Match>('match')
  })
  const sample = mock ? await request<Frame[]>('frames') : null
  if (sample) {
    frames = sample
    match.t0 = frames[0].t
    match.duration_s = frames[frames.length-1].t
    match._synthetic = true
  }
  return match
}

const momentRequests=new Map<string,Promise<Moment>>()
export function momentById(id:string) {
  const key=`${mock}:${selectedMatch}:${id}`
  const existing=momentRequests.get(key)
  if(existing)return existing
  const pending=request<Moment>(`moment/${encodeURIComponent(id)}`).catch(e=>{momentRequests.delete(key);throw e})
  momentRequests.set(key,pending)
  return pending
}

type Feed = {frame:(f:Frame)=>void; moment:(m:Moment)=>void; insight:(i:Insight)=>void; end:()=>void; error:()=>void}
export function stream(match:Match, from:number, speed:number, feed:Feed) {
  if (saved && !mock && !match.excerpt) {
    let active=true,busy=false,t=from
    const next=match.moments_index.filter(m=>m.t>=from).sort((a,b)=>a.t-b.t)[0]
    const timer=setInterval(async()=>{
      if(busy)return
      busy=true
      try {
        if(next && t>=next.t){
          clearInterval(timer)
          const moment=await momentById(next.moment_id)
          if(active)feed.moment(moment)
        }else if(t>match.duration_s){
          clearInterval(timer)
          if(active)feed.end()
        }else{
          const frame=await savedFrame(t)
          if(active)feed.frame(frame)
          t=+(t+speed/10).toFixed(2)
          savedFrame(Math.min(match.duration_s,t+20*speed)).catch(()=>{})
        }
      }catch{
        clearInterval(timer)
        if(active)feed.error()
      }finally{busy=false}
    },100)
    return ()=>{active=false;clearInterval(timer)}
  }
  if (mock || match.excerpt) {
    const localFrames=match.excerpt?.frames??frames
    let active = true
    let t = from
    const next = match.moments_index.find(m=>m.t>=from)
    const tick = () => {
      if (next && t>=next.t) {
        clearInterval(timer)
        momentById(next.moment_id).then(m=>active && feed.moment(m)).catch(()=>active && feed.error())
      } else if (t>match.duration_s) {
        clearInterval(timer)
        feed.end()
      } else {
        feed.frame(localFrames[Math.round((t-localFrames[0].t)*10)])
        t = +(t+speed/10).toFixed(2)
      }
    }
    const timer = setInterval(tick,100)
    tick()
    return ()=>{active=false; clearInterval(timer)}
  }
  const src = new EventSource(`${base}/api/stream?from=${from}&speed=${speed}${selectedMatch?`&match_id=${encodeURIComponent(selectedMatch)}`:''}`)
  let watchdog = setTimeout(fail,30000)
  function close() {clearTimeout(watchdog); src.close()}
  function fail() {close(); feed.error()}
  for (const type of ['frame','moment','insight','end'] as const) {
    src.addEventListener(type, e=>{
      clearTimeout(watchdog)
      if (type==='moment' || type==='end') close()
      else watchdog = setTimeout(fail,30000)
      try { feed[type](JSON.parse((e as MessageEvent).data)) }
      catch { fail() }
    })
  }
  src.onerror = fail
  return close
}
