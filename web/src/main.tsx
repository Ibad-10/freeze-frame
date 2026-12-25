import { Component, lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowRight, CircleHelp, Cpu, Crosshair, Ellipsis, Film, MessageCircle, Pause, Pencil, Phone, Play, Radio, RotateCcw, SkipForward, UserRound, Volume2, VolumeX } from 'lucide-react'
import * as Popover from '@radix-ui/react-popover'
import { motion, MotionConfig } from 'motion/react'
import '@fontsource/barlow-condensed/latin-800.css'
import '@fontsource/barlow-condensed/latin-800-italic.css'
import '@fontsource-variable/geist'
import './style.css'
import { credit, frameAt, matchInfo, named, offline, momentById, playable, playerPhotos, plays, reconnect, saved, stream, request } from './api'
import { CONTACT } from './GpuOff'
import type { Area, PlayEvent } from './api'
import type { AskDrawMeta, AskMark } from './ask/AskPlayer'
import type { Frame, Insight, Mark, Match, Moment, Answer, Load, Profile, Track, VideoMoment } from './api'
import { Pitch } from './Pitch'
import { Result, useTrial, Why } from './Analysis'
import { Ask, FeedVideo, Loads, PlayerInfo, useResource, useVideo } from './Panels'
import { unlockCommentary, useBeats } from './useBeats'
import { clock, Timeline } from './Timeline'
import { ClipMonitor, Monitor } from './Monitor'
import { LiveStrip, MatchPicker, useCommentary } from './Matchday'

const tabs=['Moment','Player','Ask'] as const
const Call=lazy(()=>import('./Call'))
const icons=[Crosshair,UserRound,MessageCircle,Film]
type Tab=typeof tabs[number]|'Video'
class PanelBoundary extends Component<{children:ReactNode;back:()=>void}> {
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  render(){
    return this.state.failed?<button onClick={()=>{this.setState({failed:false});this.props.back()}}>Panel unavailable · Back to pitch</button>:this.props.children
  }
}
export function App() {
  const [match,setMatch] = useState<Match>()
  const [excerpt,setExcerpt]=useState<Match>()
  const [sound,start]=useState<boolean>()
  const [call,phone]=useState(()=>new URLSearchParams(location.search).get('call')==='1')
  const [revision,restart]=useState(0)
  const [error,setError] = useState(false)
  useEffect(()=>{matchInfo().then(setMatch).catch(()=>setError(true))},[])
  useEffect(()=>{
    if(!match || !offline || excerpt)return
    let active=true
    let timer:ReturnType<typeof setTimeout>
    async function retry() {
      try {
        const real=await reconnect()
        if(active)setMatch(real)
      }catch{if(active)timer=setTimeout(retry,6000)}
    }
    timer=setTimeout(retry,5000)
    return ()=>{active=false;clearTimeout(timer)}
  },[match,excerpt])
  if (!match) return <main className="splash">{error?<><p>Could not load the match.</p><button onClick={()=>location.reload()}>Retry</button></>:<><Radio/> Loading match...</>}</main>
  return <MotionConfig reducedMotion="user"><Replay key={`${revision}:${offline}`} match={excerpt??match} primary={match} sound={sound} startMatch={start}
    call={call} phone={phone} fromStart={revision>0} change={m=>{
      setExcerpt(m.excerpt?m:undefined)
      if(!m.excerpt)setMatch(m)
      restart(n=>n+1)
    }}/></MotionConfig>
}

function Replay({match:source,primary,sound,startMatch,change,fromStart,call,phone}:{match:Match;primary:Match;sound?:boolean;startMatch:(sound:boolean)=>void;change:(m:Match)=>void;fromStart:boolean;call:boolean;phone:(open:boolean)=>void}) {
  const local=!!source.excerpt
  const match=useMemo(()=>source.home.short==='ESP'?{...source,home:{...source.home,color:'#B3122E'}}:source,[source])
  const kickoff=sound===undefined
  const [photos,setPhotos]=useState<Record<string,{photo:string}>>({})
  useEffect(()=>{playerPhotos(match).then(setPhotos).catch(()=>setPhotos({}))},[match])
  const [pen,setPen]=useState(false)
  const [area,box]=useState<Area>()
  const [events,setEvents]=useState<PlayEvent[]>(source.excerpt?.events??[])
  const [live,setLive]=useState(false)
  const [liveStatus,setLiveStatus]=useState('')
  useEffect(()=>{
    if(match.match_id==='3943043' && !match._synthetic)plays().then(setEvents).catch(()=>setEvents([]))
  },[match])
  const [questionInk,annotate]=useState<{marks:AskMark[];meta?:AskDrawMeta}>()
  const list = useMemo(()=>[...match.moments_index].sort((a,b)=>a.t-b.t),[match])
  const start = match.t0 ?? 0
  const finish = match.duration_s
  const opener=list.find(m=>m.kind==='line_gap')??list[0]
  const [from,setFrom] = useState(opener && !fromStart && match.source!=='video' ? Math.max(start,opener.t-7) : start)
  const [three,setThree]=useState(()=>!matchMedia('(max-width:760px), (pointer:coarse)').matches)
  const [hovered,hover]=useState('')
  const [tab,setTab]=useState<Tab>(match.source==='video'||(!fromStart && new URLSearchParams(location.search).get('view')==='video')?'Video':'Moment')
  const loads=useResource<Load>('load',!local)
  const separate=!!loads.data?.source && loads.data.source!==match.source
  const [sampleId,setSampleId]=useState('')
  const [soccer,setSoccer]=useState(false)
  const video=useVideo(soccer,!local || tab==='Video')
  const [videoMoment,setVideoMoment]=useState<VideoMoment>()
  const [videoBeat,setVideoBeat]=useState(0)
  function freezeClip(m?:VideoMoment) {
    setVideoMoment(m)
    setVideoBeat(0)
  }
  const [radar,setRadar]=useState<HTMLDivElement|null>(null)
  const [answer,respond]=useState<Answer>()
  const [thread,saveThread]=useState<{question:string;answer:Answer}[]>([])
  const [questionBefore,setQuestion]=useState('')
  const [askState,asking]=useState<'idle'|'busy'|'error'>('idle')
  const touch=useRef<number|null>(null)
  const [expanded,expand]=useState(false)
  const tools=useRef<HTMLDivElement>(null)
  const [rawFrame,setFrame] = useState<Frame|undefined>(source.excerpt?.frames[0])
  const frame=useMemo(()=>{
    if(!rawFrame || !match.roster)return rawFrame
    const roster=match.roster
    return {...rawFrame,players:rawFrame.players.map(p=>{
      const info=Array.isArray(roster)?roster.find(r=>r.id===p.id):roster[p.id]
      return info?{...p,short_name:info.short_name||info.name,country:info.country,position:info.position}:p
    })}
  },[match,rawFrame])
  const [speed,setSpeed] = useState(1)
  const [mode,setMode] = useState<'play'|'pause'|'freeze'|'loading'|'error'|'end'>('play')
  const [insight,setInsight] = useState<Insight>()
  const [moment,setMoment] = useState<Moment>()
  const [index,setIndex] = useState(0)
  const [why,setWhy] = useState('')
  const [selected,select]=useState('')
  const [monitor,inspect]=useState('')
  const [track,setTrack]=useState<number>()
  const [trackTime,setTrackTime]=useState(0)
  const [clipMarks,setClipMarks]=useState<VideoMoment[]>([])
  const [clipRunning,runClip]=useState(false)
  const [pinned,pin]=useState<Profile>()
  const [risks,remember]=useState<Record<string,string>>({})
  const high=useMemo(()=>{
    const ids=new Set<string>()
    if(!separate)loads.data?.players.forEach(p=>{if(p.load_risk?.level==='high')ids.add(p.id)})
    for(const [id,level] of Object.entries(risks))if(level==='high')ids.add(id)
    return ids
  },[risks,loads.data,separate])
  function closeMonitor() {inspect('');select('');setTrack(undefined);expand(false)}
  function viewPlayer(id:string) {
    if(local && tab!=='Video'){select(id);return}
    inspect(id)
    select(id)
    if(id && matchMedia('(max-width:760px) and (orientation:portrait)').matches)expand(true)
  }
  function pick(p:Track,t:number) {
    setTrack(p.track_id)
    setTrackTime(t)
    const candidates=frame?.players.filter(q=>q.team===p.team)??[]
    const distance=(q:typeof candidates[number])=>Math.hypot(q.x-p.x,q.y-p.y)
    const exact=candidates.find(q=>q.track_id===p.track_id)
    const nearest=candidates.sort((a,b)=>distance(a)-distance(b))[0]
    const id=p.id || exact?.id || (nearest && distance(nearest)<2?nearest.id:undefined)
    viewPlayer(match.source==='video' && !video.data?.clip_url.startsWith('/video/') && id?id:'clip')
  }
  const {trial,run,example,clear,after,setAfter}=useTrial()
  const pending = useRef(0)
  const failedJump=useRef<Mark|undefined>(undefined)
  const time = frame?.t ?? from
  const next = list.find(m=>m.t>time) || list[0]
  const playing = !kickoff && mode==='play'
  const clip=tab==='Video'
  const clipRef=useRef<HTMLVideoElement>(null)
  function seekClip(t:number){
    if(videoMoment)freezeClip()
    if(clipRef.current)clipRef.current.currentTime=t
  }
  const players=frame?.players??[]
  const liveLine=useCommentary(clip?video.data?.clip||'':local?'':match.match_id,clip?trackTime:time,
    !kickoff && (clip?clipRunning && !videoMoment && (match.source!=='video'||!moment):playing && tab==='Moment'),events,clip?undefined:frame,clip?video.data:undefined)
  const analysis = useMemo(()=>{
    if(tab==='Video')return videoMoment?.beats[videoBeat]??(match.source==='video'?moment?.beats[index]:undefined)
    if(tab==='Ask')return answer?{...answer,say:answer.answer||'',draw:answer.draw??[]}:undefined
    if(trial)return trial.result?.say?{say:trial.result.say,draw:[]}:undefined
    return moment?.beats[index]
  },[tab,answer,trial,moment,index,videoMoment,videoBeat,match.source])
  const voice=useBeats(analysis??liveLine,!!why || !!monitor || tab==='Player' || call,()=>{
    if(videoMoment && videoBeat<videoMoment.beats.length-1)setVideoBeat(videoBeat+1)
    if((tab==='Moment'||(clip && match.source==='video')) && !trial && moment && index<moment.beats.length-1)setIndex(index+1)
  },!!liveLine && !analysis)
  const beat=voice.beat
  useEffect(()=>{voice.mute(!sound)},[sound])
  function begin(withSound:boolean) {
    if(withSound)unlockCommentary()
    if(clip && match.source!=='video')setMode('pause')
    startMatch(withSound)
  }
  useEffect(()=>{
    if(!kickoff || local)return
    let active=true
    frameAt(from).then(f=>{if(active)setFrame(f)}).catch(()=>{})
    return ()=>{active=false}
  },[kickoff,from])
  const drawings=voice.drawings
  const monitored=frame?.players.find(p=>p.id===monitor)
  const canDraw=clip?!!videoMoment || (match.source==='video' && !!moment):!playing && !kickoff
  const ink={frozen:canDraw,beatKey:videoMoment?`${videoMoment.moment_id}:${videoBeat}`:
    tab==='Moment' && moment?`${match.match_id}:${moment.moment_id}:${index}`:undefined,
    marks:canDraw?questionInk?.marks??(analysis && !voice.live && beat===analysis?drawings:[]):[],
    audio:questionInk?.meta?.audio,words:questionInk?.meta?.words,playing:!!questionInk,penEnabled:canDraw && pen,
    onMarkClick:analysis||questionInk?(m:{why_id?:string;refs?:string[];type?:string;kind?:string})=>{
      if(clip && (m.kind||m.type)==='ring' && m.refs?.length){
        const id=Number(m.refs[0].replace(/\D/g,''))
        const v=video.data
        const p=v?.overlay_frames.find(f=>f.frame===Math.round((videoMoment?.t??trackTime)*v.fps))?.players.find(q=>q.track_id===id)
        if(p){pick(p,trackTime);return}
      }
      if(m.why_id)setWhy(m.why_id)
    }:undefined}
  const player=frame?.players.find(p=>p.id===(hovered || selected))
  const focus=useMemo(()=>{
    if(!moment) return
    const f=moment.freeze_frame
    const ids=new Set(moment.beats[0]?.draw.flatMap(d=>d.refs))
    const refs=f.players.filter(p=>ids.has(p.id))
    if(!refs.length)return f.ball
    return {x:refs.reduce((s,p)=>s+p.x,0)/refs.length,y:refs.reduce((s,p)=>s+p.y,0)/refs.length}
  },[moment])
  function freeze(m:Moment) {
    failedJump.current=undefined
    closeMonitor()
    setTab(match.source==='video'?'Video':'Moment')
    expand(false)
    setMoment(m)
    setIndex(0)
    setFrame(m.freeze_frame)
    setMode('freeze')
  }
  useEffect(()=>{
    if (playing) return stream(match,from,speed,{frame:setFrame,moment:freeze,insight:setInsight,
      end:()=>setMode('end'),error:()=>setMode('error')})
  },[playing,match,speed,from])
  useEffect(()=>{tools.current?.scrollTo(0,0)},[tab,trial?.result,moment,monitor])
  function reset() {clear(); select('');hover('')}
  function switchTab(nextTab:Tab) {
    closeMonitor()
    if(nextTab!=='Ask')box(undefined)
    if(nextTab!=='Video'){freezeClip();runClip(false);setTrackTime(0)}
    setTab(nextTab)
    if(clip && nextTab==='Moment' && !moment && mode==='pause' && !kickoff)play(time)
    if(nextTab==='Video' && playing && match.source!=='video') setMode('pause')
    if(nextTab==='Ask' && playing) setMode('pause')
    if(nextTab!=='Player')select('')
    if(nextTab==='Ask')clear()
  }
  async function ask(question:string) {
    if(askState==='busy')return
    switchTab('Ask')
    const id=++pending.current
    asking('busy')
    const history=answer?[...thread,{question:questionBefore,answer}]:thread
    saveThread(history)
    setQuestion(question)
    respond(undefined)
    try {
      const players_in_area=area?frame?.players.filter(p=>p.x>=area.x0 && p.x<=area.x1 && p.y>=area.y0 && p.y<=area.y1).map(p=>p.id):undefined
      const body={question,t:time,area,players_in_area,
        history:history.slice(-5).map(turn=>({question:turn.question,answer:turn.answer.answer}))}
      const usable=(r:Answer)=>!!r.answer?.trim() && !(r.sandbox && r.sandbox.exit_code!==0) &&
        !/^\s*(llm:|error[: ]|traceback|exception:)/i.test(r.answer) &&
        // a zero distance or speed is a broken query, not an answer
        !/\b0(\.0+)?\s?(km|kilometres|m|metres|km\/h)\b/i.test(r.answer)
      let result:Answer
      // Saved and served player data is for the main match, never the Metrica clip.
      if(!local && /(furthest|farthest|most distance|covered the most|ran the most|most ground)/i.test(question)){
        // Verified path: the same ClickHouse distance the Player Monitor shows.
        const ids=players.filter(p=>!/^GK$|keeper/i.test(p.position||'')).map(p=>p.id)
        const rows=(await Promise.all(ids.map(id=>request<Profile>(`player/${encodeURIComponent(id)}?t=${time}`).catch(()=>undefined))))
          .filter((p):p is Profile=>!!p && p.live?.distance_m>0).sort((a,b)=>b.live.distance_m-a.live.distance_m)
        if(!rows.length)throw Error('No distances')
        const top=rows.slice(0,3).map(p=>`${p.short_name||p.name} ${(p.live.distance_m/1000).toFixed(2)} km`)
        result={answer:`${top[0].split(' ').slice(0,-2).join(' ')} has covered the most ground so far: ${top.join(', ')}.`,code:'GET /api/player/{id}?t= (ClickHouse window query over frames, same as the Player Monitor)',draw:[]}
      } else result=await request<Answer>('ask',body)
      if(!usable(result))result=await request<Answer>('ask',{...body,question:question+' (use the frames table; distance in km from summed position steps)'})
      if(!usable(result))throw Error('No usable answer')
      // A freeze or jump during the question must not leave Ask stuck on "Analysing".
      respond({...result,answer:named(result.answer,players)});asking('idle')
    } catch {asking('error')}
  }
  function leave() {
    setPen(false)
    box(undefined)
    freezeClip()
    closeMonitor()
    reset()
    setWhy('')
    setMoment(undefined)
    saveThread([])
    setQuestion('')
    respond(undefined)
    asking('idle')
    setInsight(undefined)
    expand(false)
    if(tab==='Ask' || (tab==='Video' && match.source!=='video'))setTab('Moment')
  }
  function play(t:number) {
    ++pending.current
    failedJump.current=undefined
    leave()
    setFrom(Math.min(finish,Math.max(start,t)))
    setMode('play')
  }
  function toggle() {
    if(videoMoment){closeMonitor();freezeClip();return}
    if (playing) setMode('pause')
    else play(mode==='end'?start:time+(moment ? .1 : 0))
  }
  async function toggleLive(){
    if(live){setLive(false);setLiveStatus('');return}
    setLiveStatus('Connecting to live feed…')
    try{
      await request('live/start',{t:time,speed:1})
      setLive(true)
      setSpeed(1)
      play(time)
      setLiveStatus('Live feed: Euro 2024 final replayed at real speed')
    }catch{setLiveStatus('Live feed unavailable · using replay')}
  }
  function jump(mark:Mark) {
    if(mode==='loading')return
    failedJump.current=mark
    const id=++pending.current
    leave()
    setTab('Moment')
    setMode('loading')
    frameAt(mark.t).then(f=>{if(id===pending.current && failedJump.current===mark)setFrame(f)}).catch(()=>{})
    momentById(mark.moment_id).then(m=>{if(id===pending.current) freeze(m)})
      .catch(()=>{if(id===pending.current) setMode('error')})
  }
  useEffect(()=>{
    if(mode!=='error')return
    const timer=setTimeout(()=>failedJump.current?jump(failedJump.current):play(time),4500)
    return ()=>clearTimeout(timer)
  },[mode,time])
  useEffect(()=>{
    function keys(e:KeyboardEvent) {
      if(kickoff)return
      if (e.key==='Escape') {
        if(why)setWhy('')
        else if(!document.querySelector('dialog[open]'))closeMonitor()
      }
      if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).matches('input,textarea,select') || why || document.querySelector('dialog[open]')) return
      if (e.code==='Space') { e.preventDefault(); toggle() }
      if (e.key.toLowerCase()==='n' && next) jump(next)
      if (e.key.toLowerCase()==='t') setThree(t=>!t)
      if (e.key.toLowerCase()==='p' && canDraw) setPen(p=>!p)
      if (e.key.toLowerCase()==='w' && moment) {switchTab('Moment');select(beat?.draw[0]?.refs[0]??'')}
    }
    window.addEventListener('keydown',keys)
    return ()=>window.removeEventListener('keydown',keys)
  })
  const featured = moment || failedJump.current
  const slim=kickoff || (tab==='Moment' && !featured && !monitor)
  const words=beat?.say.trim().split(/\s+/)??[]
  const current=voice.word<0?words.length-1:voice.word
  const caption=<span className="spoken">{words.slice(0,current+1).map((w,i)=><span key={i} className={i===current?'now':''}>{named(w,clip?[]:players)} </span>)}</span>
  const whyId=canDraw && !voice.live && (drawings[0]?.why_id || beat?.draw[0]?.why_id)
  // Free questions need the live agent. This one is worked out from the saved player data.
  const chips=saved && !match._synthetic?(local || time<60?[]:['Who has covered the most ground?']):area?["What's happening here?","Who's overloaded?","Is this space dangerous?"]:moment?.chips?.map(q=>named(q,players))??[]
  return <main className={`wrap ${playing?'playing':''} ${featured?'stopped':''} ${three?'cinema':''} ${slim?'slim':''} ${kickoff?'ready':''}`}
    onPointerMove={e=>{
      if(e.pointerType!=='mouse')return
      const button=(e.target as Element).closest<HTMLButtonElement>('.actions button,.tabs button,.speeds button')
      if(button){
        const r=button.getBoundingClientRect()
        button.style.translate=`${(e.clientX-r.x-r.width/2)*.06}px ${(e.clientY-r.y-r.height/2)*.1}px`
      }
    }}
    onPointerOut={e=>{const button=(e.target as Element).closest('button');if(button)button.style.translate=''}}>
    <header>
      <div className="match-menu">
        <a href="/" className="brand" aria-label="Freeze Frame home"><i/>Freeze<span>Frame</span></a>
        <nav aria-label="Match navigation" className="match-nav">
          <button aria-pressed={!clip && tab!=='Ask' && !monitor} onClick={()=>switchTab('Moment')}><Radio size={16}/>Live<span> match</span></button>
          <button aria-pressed={clip} onClick={()=>switchTab('Video')}><Film size={16}/>Video</button>
          {!local && <><button className="mobile-only" aria-pressed={tab==='Player'||!!monitor} onClick={()=>switchTab('Player')}><UserRound size={16}/>Player</button>
          <button className="mobile-only" aria-pressed={tab==='Ask'} onClick={()=>switchTab('Ask')}><MessageCircle size={16}/>Ask</button>
          <button className="mobile-only" onClick={()=>phone(true)}><Phone size={16}/>Gaffer</button></>}
          <a href="/how.html" className="tech-link" style={{display:"inline-flex",alignItems:"center",gap:6}}><Cpu size={16}/>Under the hood</a>
        </nav>
      </div>
      {clip?<div className="score"><strong>Video</strong><time>{clock(trackTime)}</time></div>:<div className="score">
        <strong>{match.home.short}</strong><i style={{background:match.home.color}}/>
        <b>{frame?.score.home??'–'} <small>:</small> {frame?.score.away??'–'}</b>
        <i style={{background:match.away.color}}/><strong>{match.away.short}</strong>
        <time>{frame?.clock ?? clock(time)}</time>
      </div>}
      <div className="header-tools">
      <MatchPicker match={primary} change={m=>{if(!kickoff)startMatch(!voice.muted);change(m)}} watch={soccer=>{freezeClip();setTrackTime(0);setSoccer(soccer);switchTab('Video')}}/>
      {!local && <button className="call-link" aria-label="Call the Gaffer" onClick={()=>phone(true)}><Phone size={16}/><span>Call the Gaffer</span></button>}
      <Popover.Root><Popover.Trigger className="settings" aria-label="Playback settings"><Ellipsis/></Popover.Trigger>
        <Popover.Portal><Popover.Content align="end" sideOffset={8} className="settings-panel">
          <div className="eyebrow">Replay speed</div>
          <div className="speeds">{[1,4,16].map(s=><Popover.Close key={s} aria-pressed={s===speed} onClick={()=>{setLive(false);setLiveStatus('');setSpeed(s);if(playing)setFrom(time)}}>{s}×</Popover.Close>)}</div>
          {!saved && !match._synthetic && match.match_id==='3943043' && <Popover.Close onClick={toggleLive}>{live?'Replay mode':'Live feed'}</Popover.Close>}
          <a href="/#story">How it works</a>
          <Popover.Close onClick={()=>setThree(!three)}>{three?'2D · Top down':'3D · Broadcast'}</Popover.Close>
          <button onClick={voice.toggle}>{voice.muted?<VolumeX size={17}/>:<Volume2 size={17}/>} Commentary {voice.muted?'off':'on'}</button>
        </Popover.Content></Popover.Portal>
      </Popover.Root></div>
    </header>
    <div className={`deck ${clip?'video-open':''}`}>
      <section className="stage">
        <div className="station">
          <span className="live"><i/> {live?'Live feed':'Live · Replay'}</span>
          {liveStatus && <span className="offline">{liveStatus}</span>}
          {match._synthetic && <span className="synthetic">Synthetic</span>}
          {saved && !match._synthetic && <a className="gpu-off" href={CONTACT} target="_blank" rel="noreferrer">GPUs are off · saved replay. To test it live, contact Ibad</a>}
          {local && !clip && <span>Metrica · First 57 seconds</span>}
          {offline && !local && <span role="status" className="offline">Backend offline · retrying</span>}
          {moment && !clip && !monitor && <span className="direction">Drag a player or select an area <ArrowRight size={16}/></span>}
          {canDraw && <button className="pen-toggle" aria-label="Draw on screen" aria-pressed={pen} onClick={()=>setPen(!pen)}><Pencil size={17}/></button>}
        </div>
        {slim && (playing || kickoff) && !clip && frame && <LiveStrip match={match} frame={frame} inspect={viewPlayer} jump={jump} preview={kickoff}/>}
        <div className="surface">
          {clip ? <PanelBoundary back={()=>switchTab('Moment')}>{video.data?<FeedVideo key={video.data.clip_url} video={video.data} match={match} time={time} speed={speed} playing={playing} retry={video.retry} pick={pick} track={track} radar={radar} useLocal={video.useLocal} onTrackTime={setTrackTime} onRunning={runClip} ink={ink} freeze={videoMoment} onFreeze={freezeClip} kickoff={kickoff} sound={!voice.muted} clipRef={clipRef} onMarks={setClipMarks}/>:video.status}</PanelBoundary> :
          frame && <Pitch match={match} frame={frame} frozen={!!moment} ink={ink} area={area} askArea={a=>{box(a);switchTab('Ask');respond(undefined)}} hint={!!moment && !trial && !monitor && tab==='Moment' && !pen} defender={moment?.beats.flatMap(b=>b.draw).find(d=>['link','line','gap'].includes(d.type))?.refs[0]}
            three={three} fallback={()=>setThree(false)} focus={focus} hover={hover}
            trial={trial} after={after} selected={selected} select={select} inspect={viewPlayer} high={high} move={m=>{if(moment){inspect('');expand(false);setTab('Moment');run(moment.moment_id,m)}}}/>}
          {!clip && !monitor && player && (!trial || hovered || tab==='Player') && <PlayerInfo player={player} color={match[player.team].color} photo={photos[player.id]?.photo} row={separate?undefined:loads.data?.players.find(p=>p.id===player.id)} source={loads.data?.source}/>}
          {moment && <div className="flash" key={moment.moment_id}/>}
          {!kickoff && !clip && (!frame||mode==='error') && <div className="status">{mode==='error'?<button onClick={()=>failedJump.current?jump(failedJump.current):play(time)}>Reconnecting… Retry now</button>:'Connecting to replay...'}</div>}
          {kickoff && <div className="kickoff" role="group" aria-label="Choose commentary">
            <motion.div initial={{opacity:0,y:12}} animate={{opacity:1,y:0}}>
              <div className="eyebrow">{clip?'Video · GPU tracking':match.match_id==='3943043'?'Euro 2024 · Final':match._synthetic?'Synthetic replay':'Match replay'}</div>
              <h1>{clip?'Camera replay':<>{match.home.name} <em>v</em> {match.away.name}</>}</h1>
              <button autoFocus className="primary" onClick={()=>begin(true)}><Play size={20} fill="currentColor"/>Kick off, with commentary</button>
              <button onClick={()=>begin(false)}><VolumeX size={16}/>Watch silently</button>
            </motion.div>
          </div>}
        </div>
        {clip && !beat && <div className="caption"><Film/>{video.data && playable(video.data)?credit(video.data):'Video tracking'}</div>}
        {!monitor && beat && tab!=='Player' && <div className="caption">
          <button className={`voice ${voice.speaking && !voice.muted?'speaking':''}`} aria-label={voice.muted?'Enable audio':'Mute audio'} onClick={voice.toggle}>
            <span className="wave">{[1,2,3,4,5].map(i=><i key={i}/>)}</span> {voice.live?'Commentary':'Gaffer'} {voice.muted?<VolumeX size={17}/>:<Volume2 size={17}/>}
            {voice.status && <small>{voice.status}</small>}
          </button>
          {caption}
          {whyId && <button onClick={()=>setWhy(whyId)}><CircleHelp size={18}/> Why?</button>}
        </div>}
      </section>
      {!kickoff && <aside className={expanded?'expanded':''}>
        <nav className="tabs" onTouchStart={e=>touch.current=e.touches[0].clientY} onTouchEnd={e=>{
          if(touch.current===null)return
          const delta=e.changedTouches[0].clientY-touch.current
          if(Math.abs(delta)>25)expand(delta<0)
          touch.current=null
        }}>
          {!local && tabs.map((name,i)=>{const Icon=icons[i];return <button key={name} aria-pressed={(monitor?'Player':tab)===name} onClick={()=>switchTab(name)}><Icon size={16}/>{name}</button>})}
        </nav>
        <div className="scroll" ref={tools}>
        <PanelBoundary key={`${tab}:${monitor}`} back={()=>switchTab('Moment')}>
        {monitor==='clip' && video.data && track!=null?<ClipMonitor video={video.data} track={track} time={trackTime} close={closeMonitor}/>:
        monitor?<Monitor key={monitor} id={monitor} time={time} player={monitored} color={monitored && match[monitored.team].color} photo={photos[monitor]?.photo}
          connections={match.source==='video'?'video':match.match_id==='3943043'?'match':undefined} select={viewPlayer}
          onAskDraw={(marks,meta)=>annotate(marks.length?{marks,meta}:undefined)} close={closeMonitor} why={setWhy} pinned={pinned} pin={pin} risk={(id,level)=>remember(prev=>({...prev,[id]:level}))}/>:
        tab==='Player'?loads.data?<Loads data={loads.data} separate={separate} select={separate?setSampleId:select} selected={separate?sampleId:selected}/>:loads.status:
        tab==='Ask'?<Ask thread={thread} question={questionBefore} answer={answer} busy={askState==='busy'} error={askState==='error'} submit={ask} chips={chips}
          shown={beat && beat.say===answer?.answer?words.slice(0,current+1).join(' '):''} photos={photos} players={players} call={()=>phone(true)}/>:
        tab==='Video'?<div className="tools video-panel"><h2>{videoMoment?.title||'Video tracking'}</h2>
          <div className="radar-slot" ref={setRadar}/>
          {video.data && /soccertrack/i.test(credit(video.data)) && <small>SoccerTrack players are anonymised</small>}
          {video.data && playable(video.data) && <><div className="compute"><Film size={20}/> {video.data._synthetic?'Synthetic · ':''}{video.data.frames_processed.toLocaleString('en-GB')} frames · {video.data.gpu_containers} Modal {video.data.gpu} GPUs · {+(video.data.ms/1000).toFixed(1)} s</div>
          <p>{match.source==='video'?'Match camera':'Separate tracking clip'} · {video.data.fps} fps</p></>}
          </div>:
        trial && moment ? <Result trial={trial} match={match} player={frame?.players.find(p=>p.id===trial.move.id)} after={after} setAfter={setAfter} reset={reset} retry={()=>saved && !match._synthetic?example(moment.moment_id):run(moment.moment_id,trial.move)}/> : <div className="story" key={moment?.moment_id ?? 'play'}>
          {featured?<><div className="eyebrow">Moment freeze <span>/ {clock(featured.t)}</span></div>
            <motion.h1 initial={{opacity:0,y:8}} animate={{opacity:1,y:0}}>{named(featured.title,players)}</motion.h1>
            <span className="kind">{featured.kind_label || featured.kind.replaceAll('_',' ')}</span>
            {moment?<div className="beat-dots">
              <span>{index+1} / {moment.beats.length}</span>
              {moment.beats.map((_,i)=><button key={i} aria-label={`Play beat ${i+1}`} aria-pressed={i===index} onClick={()=>i===index?voice.restart():setIndex(i)}><i/></button>)}
            </div>:<div className="await-line" role="status" aria-label="Preparing commentary"/>}
            {(chips.length>0 || saved) && <div className="chips">{saved && moment && !match._synthetic && <button onClick={()=>example(moment.moment_id)}>What if? See a saved GPU run</button>}{chips.map(q=><button key={q} onClick={()=>ask(q)}>{q}</button>)}</div>}
          </>:next && <button className="upcoming" aria-label="Next moment" onClick={()=>jump(next)}><SkipForward size={16}/>Next moment {next.t>time && `in ${clock(Math.ceil(next.t-time))}`}</button>}
        </div>}
        </PanelBoundary></div>
        <div className="actions">
          {videoMoment?<button className="primary" onClick={toggle}><Play/>Continue</button>:clip && match.source!=='video'?<button onClick={()=>switchTab('Moment')}>Back to pitch <ArrowRight/></button>:<>
            <button className={featured && next?'':'primary'} onClick={toggle}>{playing?<Pause/>:mode==='end'?<RotateCcw/>:<Play/>}{playing?'Pause':featured?'Continue':mode==='end'?'Replay':'Play'}</button>
            {next && !slim && <button className={featured?'primary':''} disabled={mode==='loading'} onClick={()=>jump(next)}><SkipForward/> Next moment</button>}
          </>}
        </div>
      </aside>}
    </div>
    <div inert={kickoff}>{clip ? video.data && <Timeline local start={0} finish={Math.max(1,(video.data.overlay_frames.at(-1)?.frame??0)/video.data.fps)} time={trackTime} list={clipMarks} play={seekClip} jump={m=>freezeClip(m as VideoMoment)}/>:<Timeline local={local} start={start} finish={finish} time={time} list={list} play={play} jump={jump}/>}</div>
    {!clip && insight && <div className="ticker"><Radio size={16}/>{clock(insight.t)} &nbsp; {insight.text}</div>}
    <footer><span>Built at Craven Cottage · Cottage Clásico '26</span><span>{!clip && match.source==='statsbomb' && !match._synthetic?'Events: StatsBomb open data · Positions reconstructed from 360 snapshots':''}{!clip && match.source==='metrica'?'Tracking: Metrica sample data':''}{clip && video.data && playable(video.data) && credit(video.data)}</span></footer>
    {call && <Suspense fallback={<div className="status">Opening call…</div>}><Call t={time} player={monitored?.short_name||monitored?.name||''} close={()=>phone(false)}/></Suspense>}
    {why && <Why id={why} players={clip?[]:players} clip={videoMoment} close={()=>setWhy('')} trace={clip?videoMoment?.trace_url:monitor?undefined:tab==='Ask'?answer?.trace_url:moment?.trace_url}/>}
  </main>
}
import('./router').then(({Router})=>createRoot(document.getElementById('root')!).render(<Router app={<App/>}/>))
