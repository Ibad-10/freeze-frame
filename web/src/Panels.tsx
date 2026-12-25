import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ArrowUp, Cpu, Film, Pause, Phone, Play } from 'lucide-react'
import { clipUrl, displayPlayer, playable, request, saved, soccerTrack, spokenBeat, trackingVideo, videoMoments } from './api'
import { GpuOff } from './GpuOff'
import { Avatar } from './Monitor'
import type { Answer, Load, LoadRow, Match, Overlay, Player, Track, Video, VideoMoment } from './api'
import { InkLayer } from './ink/InkLayer'
import { videoInk } from './ink/video'
import type { InkProps } from './Pitch'
import { Trace } from './Analysis'
import { Field } from './Pitch'
import { trackSpeed } from './Matchday'

export function useResource<T>(path:string,enabled=true) {
  const [data,set]=useState<T>()
  const [error,fail]=useState(false)
  const [attempt,refresh]=useState(0)
  useEffect(()=>{
    let active=true
    fail(false)
    set(undefined)
    if(enabled)request<T>(path).then(d=>active && set(d)).catch(()=>active && fail(true))
    return ()=>{active=false}
  },[path,attempt,enabled])
  const retry=()=>refresh(i=>i+1)
  const status=error?<button onClick={retry}>{path} unavailable · Retry</button>:<p role="status">Loading {path}...</p>
  return {data,retry,status}
}

function Spark({row}:{row:LoadRow}) {
  const lo=Math.min(...row.series,row.baseline), hi=Math.max(...row.series,row.baseline)
  const y=(n:number)=>23-(n-lo)/(hi-lo||1)*20
  const points=row.series.map((n,i)=>`${1+86*i/Math.max(1,row.series.length-1)},${y(n)}`).join(' ')
  return <svg width="88" height="26" viewBox="0 0 88 26" aria-label="Load trend">
    <path d={`M0 ${y(row.baseline)}H88`} stroke="#ffffff55" strokeDasharray="2 3"/>
    <polyline points={points} stroke={row.red_zone?'#ff7384':'#61e6c3'} strokeWidth="1.8" fill="none"/>
  </svg>
}

export function PlayerInfo({player,row,source,photo,color}:{player:Player;row?:LoadRow;source?:string;photo?:string;color:string}) {
  return <div className="player-info"><div className="flex items-center gap-2"><Avatar player={player} photo={photo} color={color}/><b>{displayPlayer(player)}</b> {player.speed.toFixed(1)} m/s</div>
    {row && <div className="row">{source} Load <Spark row={row}/> {row.pct_change}%</div>}
  </div>
}

export function Loads({data,select,selected,separate}:{data:Load;select:(id:string)=>void;selected:string;separate:boolean}) {
  return <div className="tools">
    <h2>Player load</h2>
    {separate && <div className="notice">{data.source} sample · Different match. These rows don’t refer to the players on this pitch.</div>}
    <p>{data._synthetic?'Synthetic · ':''}{data.source && `${data.source} · `}{data.metric} · {data.window_min} min windows</p>
    <p>Change vs own baseline</p>
    {data.players.length===0 && <p>No load samples yet.</p>}
    {data.players.map(row=>{
      const p=separate && !row.series.at(-1)?{...row,red_zone:false}:row
      return <button key={p.id} className="load-row" aria-pressed={selected===p.id} onClick={()=>select(selected===p.id?'':p.id)}>
      <span>{p.name}{p.red_zone && <small className="warning">Red-zone load</small>}</span>
      <Spark row={p}/><strong className={p.red_zone?'worse':''}>{p.pct_change>0?'+':''}{p.pct_change}%</strong>
      {p.id===selected && <small>{p.note || `Baseline: ${p.baseline}`}</small>}
    </button>})}
  </div>
}

type ChatProps={
  question:string;thread:{question:string;answer:Answer}[];answer?:Answer;shown:string;players:Player[];photos:Record<string,{photo:string}>
  busy:boolean;error:boolean;submit:(question:string)=>void;chips:string[];call?:()=>void
}
export function Ask({answer,question,thread,shown,photos,players,busy,error,submit,chips,call}:ChatProps) {
  const [value,set]=useState('')
  const form=useRef<HTMLFormElement>(null)
  useEffect(()=>{
    if(question)form.current?.scrollIntoView({block:'nearest'})
  },[question,answer])
  const subject=players.find(p=>photos[p.id] && [p.short_name,p.name].some(n=>n && `${question} ${answer?.answer}`.includes(n)))
  function send(text:string){set('');submit(text)}
  return <div className="tools chat">
    <h2>Ask the gaffer</h2>
    {call && <button className="primary call-gaffer" onClick={call} style={{display:'flex',alignItems:'center',gap:8,width:'100%',justifyContent:'center',margin:'0 0 12px'}}><Phone size={18}/> Call the Gaffer · talk live</button>}
    {thread.map((turn,i)=><section key={i}><p className="question">{turn.question}</p>
      <p className="answer-text">{turn.answer._synthetic?'Synthetic example · ':''}{turn.answer.answer}</p></section>)}
    {question && <p className="question">{question}</p>}
    {busy?<p role="status">Analysing the play...</p>:error && saved?<GpuOff>The Gaffer needs the live GPUs for new questions, and they are switched off.</GpuOff>:error?<p role="alert">The Gaffer couldn't work that one out. Try another question.</p>:answer?<div className="answer">
      {answer._synthetic && <small>Synthetic example</small>}
      {subject && <Avatar player={subject} photo={photos[subject.id].photo}/>}
      <p className="answer-text" style={{fontSize:'1.05rem',lineHeight:1.5,margin:'0 0 12px'}}>{shown || answer.answer.split(' ')[0]}</p>
      {answer.sandbox && <div className="compute"><Cpu size={18}/> {answer.sandbox.exit_code===0?'Ran in':'Error in'} a Modal Sandbox, {answer.sandbox.ms} ms · Exit {answer.sandbox.exit_code}</div>}
      {answer.code && <details><summary>View code</summary><pre>{answer.code}</pre></details>}
      <Trace url={answer.trace_url}/>
    </div>:null}
    <div className="chips">{chips.map(q=><button disabled={busy} key={q} onClick={()=>send(q)}>{q}</button>)}</div>
    <form ref={form} onSubmit={e=>{e.preventDefault();if(value.trim())send(value.trim())}}>
      <input aria-label="Ask the gaffer" placeholder={answer?'Ask a follow-up':'Who made the run?'} value={value} onChange={e=>set(e.target.value)} maxLength={600}/>
      <button className="primary" disabled={busy || !value.trim()} aria-label="Send question"><ArrowUp size={20}/></button>
    </form>
  </div>
}

export function useVideo(soccer=false,enabled=true) {
  const [data,set]=useState<Video>()
  const [error,fail]=useState(false)
  const [attempt,reload]=useState(0)
  const [local,useLocal]=useState(false)
  useEffect(()=>{
    let active=true
    set(undefined)
    fail(false)
    if(!enabled)return
    const source=soccer?soccerTrack():trackingVideo(local)
    source.then(d=>active && set(d)).catch(()=>active && fail(true))
    return ()=>{active=false}
  },[attempt,local,soccer,enabled])
  function retry(){useLocal(false);reload(i=>i+1)}
  return {data,retry,useLocal:()=>useLocal(true),status:error?<button onClick={retry}>Video unavailable · Retry</button>:<p>Loading clip...</p>}
}

type FeedProps={
  clipRef:React.RefObject<HTMLVideoElement|null>;onMarks:(items:VideoMoment[])=>void
  video:Video;match:Match;time:number;playing:boolean;speed:number;retry:()=>void;pick:(p:Track,t:number)=>void
  track?:number;radar:HTMLElement|null;useLocal:()=>void;onTrackTime:(t:number)=>void
  ink:InkProps;freeze?:VideoMoment;onFreeze:(m?:VideoMoment)=>void;onRunning:(running:boolean)=>void;kickoff:boolean;sound:boolean
}
export function FeedVideo({video,match,time,playing,speed,retry,pick,track,radar,useLocal,onTrackTime,ink,freeze,onFreeze,onRunning,kickoff,sound,clipRef:ref,onMarks}:FeedProps) {
  const [overlay,show]=useState<Overlay>()
  const [loaded,ready]=useState(false)
  const [failed,fail]=useState(false)
  const [running,run]=useState(false)
  const [elapsed,seek]=useState(0)
  const [box,resize]=useState({width:0,height:0})
  useEffect(()=>{
    if(!ref.current)return
    const observer=new ResizeObserver(([entry])=>resize({width:entry.contentRect.width,height:entry.contentRect.height}))
    observer.observe(ref.current)
    return ()=>observer.disconnect()
  },[loaded])
  const synced=match.source==='video' && !video.clip_url?.startsWith('/video/')
  const frames=useMemo(()=>new Map(video.overlay_frames?.map(f=>[f.frame,f])),[video])
  const moments=useRef<VideoMoment[]>([])
  const fired=useRef(new Set<string>())
  const pausedAt=useRef<VideoMoment|undefined>(undefined)
  useEffect(()=>{
    let active=true
    videoMoments(video).then(items=>{
      if(!active)return
      moments.current=items
      onMarks(items)
      if(sound && !kickoff)for(const item of items){
        Promise.all(item.beats.map(spokenBeat)).then(beats=>{
          if(active && !fired.current.has(item.moment_id))item.beats=beats
        })
      }
    })
    return ()=>{active=false;onMarks([])}
  },[video,sound,kickoff,onMarks])
  useEffect(()=>{
    if(freeze && ref.current){
      fired.current.add(freeze.moment_id)
      pausedAt.current=freeze
      ref.current.pause()
      ref.current.currentTime=freeze.t
      show(frames.get(Math.round(freeze.t*video.fps)))
      seek(freeze.t)
    }else if(!freeze && pausedAt.current){
      pausedAt.current=undefined
      ref.current?.play().catch(()=>fail(true))
    }
  },[freeze])
  useEffect(()=>{
    onTrackTime(Math.floor(elapsed*5)/5)
  },[elapsed,onTrackTime])
  useEffect(()=>{onRunning(running)},[running,onRunning])
  useEffect(()=>{
    if(!synced && !kickoff && loaded)ref.current?.play().catch(()=>fail(true))
  },[synced,kickoff,loaded])
  useEffect(()=>{
    const v=ref.current
    if(!v || !loaded) return
    let id=0
    function paint(t:number) {
      const m=moments.current.find(item=>item.t<=t+.5/video.fps && !fired.current.has(item.moment_id))
      if(m && !synced && !pausedAt.current && t-m.t<1) {
        fired.current.add(m.moment_id)
        pausedAt.current=m
        v!.pause()
        v!.currentTime=m.t
        t=m.t
        onFreeze(m)
      }
      t=pausedAt.current?.t??t
      show(frames.get(Math.round(t*video.fps)))
      seek(t)
    }
    function sample(_:number,meta:VideoFrameCallbackMetadata) {
      paint(meta.mediaTime)
      id=v!.requestVideoFrameCallback(sample)
    }
    const coarse=()=>paint(v.currentTime)
    if(typeof v.requestVideoFrameCallback==='function') id=v.requestVideoFrameCallback(sample)
    else v.addEventListener('timeupdate',coarse)
    coarse()
    return ()=>{v.cancelVideoFrameCallback?.(id);v.removeEventListener('timeupdate',coarse)}
  },[loaded,frames,video.fps])
  useEffect(()=>{
    const v=ref.current
    if(!loaded || !v || !synced) return
    if(Math.abs(v.currentTime-time)>(playing ? .24*speed : .01)) v.currentTime=time
    v.playbackRate=speed
    if(playing && v.paused) v.play().catch(e=>{if(e.name!=='AbortError')fail(true)})
    if(!playing && !v.paused) v.pause()
  },[loaded,time,playing,speed,synced])
  const w=video.width || ref.current?.videoWidth || 1920, h=video.height || ref.current?.videoHeight || 1080
  const projection=useMemo(()=>videoInk(overlay,{width:w,height:h},box),[overlay,w,h,box])
  if(!playable(video) || video.status==='running') return <div className="processing"><Film/><h2>Processing video</h2><p>Player tracking will appear when the clip is ready.</p><button onClick={retry}>Refresh</button></div>
  if(failed) return <button onClick={retry}>Clip unavailable · Retry</button>
  const color=(team:'home'|'away')=>video.team_colors?.[team] || match[team].color
  return <div className={`footage ${freeze?'clip-freeze':''}`}>
    <div className="film" style={{aspectRatio:`${w}/${h}`}}>
      <video ref={ref} muted playsInline preload="auto" src={clipUrl(video.clip_url)}
        onSeeked={e=>{if(!pausedAt.current)for(const m of moments.current)if(m.t>e.currentTarget.currentTime)fired.current.delete(m.moment_id)}}
        onLoadedData={()=>ready(true)} onError={()=>video.clip_url.startsWith('/video/')?fail(true):useLocal()} onPlay={()=>run(true)} onPause={()=>run(false)}/>
      {!loaded && <div className="status">Loading clip...</div>}
      <svg viewBox={`0 0 ${w} ${h}`} aria-label="Player rings" onClick={e=>{
        if(!overlay)return
        const point=new DOMPoint(e.clientX,e.clientY).matrixTransform(e.currentTarget.getScreenCTM()!.inverse())
        const distance=(p:Track)=>Math.hypot(point.x-p.px,point.y-p.py)
        const nearest=[...overlay.players].sort((a,b)=>distance(a)-distance(b))[0]
        if(nearest && distance(nearest)<=Math.max(w/80,22*w/e.currentTarget.clientWidth))pick(nearest,elapsed)
      }}>
        {overlay?.players.map(p=>{
          const speed=trackSpeed(video,overlay.frame,p)
          const label=`P${p.track_id}${speed!=null?` · ${speed} km/h`:''}`
          const scale=w/1400
          return <g className="video-ring" key={p.track_id} aria-label={`Player ${p.track_id}`}>
          <circle cx={p.px} cy={p.py} r={w/80} fill="transparent"/>
          <ellipse cx={p.px} cy={p.py} rx={w/100} ry={w/285} fill="none" stroke={track===p.track_id?'#ffb020':color(p.team)} strokeWidth={w/560}/>
          <g className={`track-label ${track===p.track_id?'selected':''}`} transform={`translate(${p.px} ${p.py+18*scale}) scale(${scale})`}>
            <rect x="-46" y="-9" width="92" height="18" rx="9" fill="#09090ae6"/>
            <circle cx="-37" r="4" fill={color(p.team)} stroke="white" strokeWidth=".6"/>
            <text x="5" y="4" fontSize="11" fontWeight="650" fill="white" textAnchor="middle">{label}</text>
          </g>
        </g>})}
      </svg>
      {(freeze || ink.penEnabled || !!ink.marks.length) && <InkLayer {...ink} ringMetres={projection.ringMetres} toScreen={projection.toScreen} playerPos={projection.playerPos}/>}
    </div>
    {!synced && <div className="row video-controls">
      <button aria-label={running?'Pause clip':'Play clip'} onClick={()=>freeze?onFreeze():running?ref.current?.pause():ref.current?.play().catch(()=>fail(true))}>{running?<Pause size={17}/>:<Play size={17}/>}</button>
      <input type="range" min="0" step={1/video.fps} max={ref.current?.duration || 0} value={elapsed} aria-label="Clip time" onChange={e=>{
        if(freeze)onFreeze()
        for(const m of moments.current)if(m.t>+e.target.value)fired.current.delete(m.moment_id)
        if(ref.current)ref.current.currentTime=+e.target.value
      }}/>
    </div>}
    {radar && createPortal(<svg className="radar" viewBox="-3 -3 111 74" aria-label="Video radar">
      <Field/>
      {overlay?.players.map(p=><circle className="video-ring" key={p.track_id} cx={p.x} cy={p.y} r="1.6" fill={color(p.team)} stroke={track===p.track_id?'#ffb020':'white'} strokeWidth=".3" onClick={()=>pick(p,elapsed)}/>)}
      {overlay?.ball && <circle cx={overlay.ball.x} cy={overlay.ball.y} r="1.1" fill="#ffb020"/>}
    </svg>,radar)}
  </div>
}
