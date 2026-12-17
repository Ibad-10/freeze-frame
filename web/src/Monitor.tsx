import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowDownRight, ArrowRight, ArrowUpRight, Pin, X } from 'lucide-react'
import { displayPlayer, mock, request } from './api'
import type { Forecast, Player, Profile, Track, Video } from './api'
import { Trace } from './Analysis'
import { AskPlayer } from './ask/AskPlayer'
import type { AskDrawMeta, AskMark } from './ask/AskPlayer'
import NumberFlow from '@number-flow/react'
import { Connections } from './Connections'

type Props={
  connections?:'video'|'match';select:(id:string)=>void
  photo?:string;color?:string;onAskDraw:(marks:AskMark[],meta?:AskDrawMeta)=>void
  id:string;time:number;player?:Player;close:()=>void;why:(id:string)=>void
  risk:(id:string,level:string)=>void;pinned?:Profile;pin:(p?:Profile)=>void
}

// A standalone camera clip does not share player IDs with the match feed.
// Only measure contiguous observations, never bridge missing detections.
export function ClipMonitor({video,track,time,close}:{video:Video;track:number;time:number;close:()=>void}) {
  const explanation=useRef<HTMLDialogElement>(null)
  const points=useMemo(()=>video.overlay_frames.flatMap(f=>{
    const player=f.players.find(p=>p.track_id===track)
    return player?[{...player,frame:f.frame}]:[]
  }),[video,track])
  const end=Math.floor(time*video.fps)
  let start:(Track & {frame:number})|undefined,last=start
  let speed=0,top=0,distance=0,hsr=0
  const samples:number[]=[]
  for(const p of points) {
    if(p.frame>end)break
    if(!last || p.frame>last.frame+1)start=p
    last=p
    if(!start || p.frame-start.frame<video.fps/2)continue
    const metres=Math.hypot(p.x-start.x,p.y-start.y)
    speed=metres*video.fps/(p.frame-start.frame)
    top=Math.max(speed,top)
    samples.push(speed)
    distance+=metres
    if(speed>5.5)hsr+=metres
    start=p
  }
  const measured=!!last && end-last.frame<=1 && samples.length>0
  return <section className="monitor" aria-label="Player monitor">
    <div className="row eyebrow">Player monitor<button onClick={close} aria-label="Close player monitor"><X size={20}/></button></div>
    <h2>Camera track {track}</h2>
    <small>Clip only · Estimated from tracked positions</small>
    <button className="chart" onClick={()=>explanation.current?.showModal()}>
      <div className="row"><b>{measured?(speed*3.6).toFixed(1):'—'} km/h</b>Top {samples.length?(top*3.6).toFixed(1):'—'} km/h</div>
      <svg aria-label="Tracked speed" viewBox="0 0 300 65">
        <polyline fill="none" stroke="#dcff3b" strokeWidth="2.3" points={samples.map((v,i)=>`${i*296/Math.max(1,samples.length-1)+2},${60-v*55/(top||1)}`).join(' ')}/>
      </svg>
      <div className="row">Distance <b>{distance.toFixed(1)} m</b></div>
      <div className="row">High-speed running <b>{hsr.toFixed(1)} m</b></div>
    </button>
    {!measured && <p>Waiting for a continuous track.</p>}
    <p>This clip has no linked match history. Load and substitution forecasts need a longer baseline.</p>
    <dialog ref={explanation} aria-label="Camera measurements"><article>
      <div className="row eyebrow">Camera track {track}<button onClick={()=>explanation.current?.close()} aria-label="Close measurements"><X/></button></div>
      <h2>How far did they move?</h2>
      <p>We measure the straight-line distance between tracked pitch positions about half a second apart. Missing detections break the measurement. High-speed running counts distance above 5.5 m/s.</p>
      <p>Source: video radar · {video.fps} frames per second</p>
      <pre>speed = distance in metres / elapsed seconds</pre>
    </article></dialog>
  </section>
}

function Counter({value}:{value:number}) {
  const ref=useRef<HTMLSpanElement>(null)
  const previous=useRef(0)
  useEffect(()=>{
    const from=previous.current,start=performance.now()
    let id=0
    const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches
    function update(now:number) {
      const k=reduced?1:Math.min(1,Math.max(0,(now-start)/320))
      previous.current=from+(value-from)*k
      if(ref.current) ref.current.textContent=Math.round(previous.current).toLocaleString('en-GB')
      if(k<1)id=requestAnimationFrame(update)
    }
    update(start)
    return ()=>cancelAnimationFrame(id)
  },[value])
  return <span ref={ref}/>
}

function Band({forecast:f,time,baseline,current}:{forecast:Forecast;time:number;baseline:number;current:number}) {
  const minute=time/60
  const at=f.below_80pct_at_min
  const peak=Math.max(1,...f.p90,baseline,current)
  const x=(min:number)=>6+288*min/f.horizon_min
  const y=(n:number)=>88-78*n/peak
  const points=(values:number[])=>[current,...values].map((v,i)=>`${x(i*f.horizon_min/values.length)},${y(v)}`)
  const crossing=at==null?null:x(at-minute)
  return <>
    <div className="row"><b>Next {f.horizon_min} minutes</b><small>p10–p90 · p50</small></div>
    <svg className="forecast" viewBox="0 0 300 106" aria-label="High-speed running forecast">
      <path d={`M6 ${y(baseline*.8)}H294`} stroke="#f9b956" strokeDasharray="3 4"/>
      <polygon points={[...points(f.p10),...points(f.p90).reverse()].join(' ')} fill="#69caff44"/>
      <polyline points={points(f.p50).join(' ')} fill="none" stroke="#66ccff" strokeWidth="2.5"/>
      {crossing!==null && crossing>=6 && crossing<=294 && <g stroke="#ffc15c">
        <path d={`M${crossing} 3V88`}/><circle cx={crossing} cy={y(baseline*.8)} r="3" fill="#ffc15c"/>
      </g>}
      <text x="5" y="102">Now</text>
      {f.p50.map((v,i)=>{
        const delta=(i+1)*f.horizon_min/f.p50.length
        return <g key={i}><circle cx={x(delta)} cy={y(v)} r="2.5" fill="white"/><text textAnchor="end" x={x(delta)} y="102">+{delta} min</text></g>
      })}
    </svg>
    <small>{f.metric.replaceAll('_',' ')} · Median {f.p50.join(' / ')}</small>
    {at!=null && <p>Drops below 80% of own baseline around min {at}.</p>}
    <small>{f.n_sims.toLocaleString('en-GB')} simulations{f.gpu?.containers?` on ${f.gpu.containers} Modal GPUs, ${f.gpu.ms} ms`:''}</small>
  </>
}

export function Avatar({player,photo,color}:{player:Player;photo?:string;color?:string}) {
  const [broken,fail]=useState(false)
  if(photo && !broken)return <img className="avatar" style={{objectFit:'cover'}} src={photo} alt="" onError={()=>fail(true)}/>
  return <span className="avatar" style={{background:color,color:color?.toLowerCase()==='#ffffff'?'#1d2a5a':'white'}}>{player.num}<small>{player.name.split(' ').map(s=>s[0]).slice(0,2).join('')}</small></span>
}

export function Monitor({id,time,player,close,why,risk,pin,pinned,photo,color,onAskDraw,connections,select}:Props) {
  const [graph,showGraph]=useState(false)
  const [profile,set]=useState<Profile>()
  const [failed,fail]=useState(false)
  const [attempt,retry]=useState(0)
  const latest=useRef(time)
  latest.current=time
  useEffect(()=>{
    let active=true,loading=false,last=-Infinity
    async function refresh() {
      const t=latest.current
      if(loading || (last<=t && t-last<5) || (mock && last!==-Infinity))return
      last=t
      loading=true
      try {
        const data=await request<Profile>(`player/${encodeURIComponent(id)}?t=${t.toFixed(1)}`)
        if(!active)return
        if(!data.live || !data.fatigue || !data.load_risk || !Array.isArray(data.series)) throw Error('Profile incomplete')
        set(data)
        fail(false)
        risk(data.id,data.load_risk.level)
      }catch{if(active)fail(true)}
      finally{loading=false}
    }
    fail(false)
    refresh()
    const timer=setInterval(refresh,1500)
    return ()=>{active=false;clearInterval(timer)}
  },[id,attempt])
  const data=profile
  const live=data?.live
  const speed=player?+(player.speed*3.6).toFixed(1):live?.speed_kmh
  const top=Math.max(live?.top_speed_kmh??0,speed??0)
  const base=data?.fatigue.baseline_first15??0
  const values=data?.series.map(s=>s.hsr_m)??[]
  const peak=Math.max(...values,base,1)
  const y=(n:number)=>56-49*n/peak
  const Trend=data?.fatigue.trend==='rising'?ArrowUpRight:data?.fatigue.trend==='falling'?ArrowDownRight:ArrowRight
  const explain=()=>{if(data?.why_id)why(data.why_id)}
  const stats=[['distance_m','Distance','m'],['hsr_m','HSR','m'],['sprints','Sprints','']] as const
  return <section className="monitor" aria-label="Player monitor">
    <div className="row eyebrow">Player monitor
      <div>{data && <button aria-label="Pin player" aria-pressed={pinned?.id===data.id} onClick={()=>pin(pinned?.id===data.id?undefined:data)}><Pin size={17}/></button>}
      <button aria-label="Close player monitor" onClick={close}><X size={20}/></button></div>
    </div>
    <div className="flex items-center gap-3">
      {player && <Avatar player={player} photo={photo} color={color}/>}
      <h2>{player?displayPlayer(player):data?.name || 'Tracking player'}</h2>
    </div>
    {photo && <small>Photo: Wikimedia Commons</small>}
    {connections && <nav className="tabs">
      <button aria-pressed={!graph} onClick={()=>showGraph(false)}>Overview</button>
      <button aria-pressed={graph} onClick={()=>showGraph(true)}>Connections</button>
    </nav>}
    {graph?<Connections id={id} time={time} select={select} video={connections==='video'}/>:<>
    {failed && <button onClick={()=>retry(a=>a+1)}>Player data unavailable · Retry</button>}
    {!data && !failed && <p role="status">Loading player data...</p>}
    {data && live && <>
      <small>{data._synthetic?'Synthetic example · ':''}{[player?.position || data.position,player?.country || data.country,`${data.minutes_on} min played`].filter(Boolean).join(' · ')}</small>
      {data.data_note && <small>{data.data_note}</small>}
      <button className="gauge" onClick={explain}>
        <span><b>{speed??'—'}</b> km/h</span><span>Top {top} km/h</span>
        <span className="meter"><i style={{width:`${100*(speed||0)/(top||1)}%`}}/></span>
      </button>
      {data._synthetic && (data.id!==id || data.t!==time) && <small>Sample history: {data.name} at minute {Math.floor(data.t/60)}</small>}
      <div className="stats">{stats.map(([key,title,unit])=><button key={key} aria-label={title} onClick={explain}>
        <small>{title}</small><b><NumberFlow value={live[key]} format={{maximumFractionDigits:0}}/> {unit}</b>
      </button>)}</div>
      {pinned && pinned.id!==data.id && <div className="comparison">
        Pinned · {pinned.name}<div className="stats">{stats.map(([key,title,unit])=><button key={key} onClick={()=>why(pinned.why_id)}>{pinned.live[key]} {unit}</button>)}</div>
      </div>}
      <button className="chart" onClick={explain}>
        <div className="row"><b>5-min HSR load</b><small>{data.fatigue.baseline_first15==null?'Baseline pending':`First 15 min · ${base} m`}</small></div>
        <svg viewBox="0 0 300 62" aria-label="Five-minute load history">
          <path d={`M0 ${y(base)}H300`} stroke="#d1e4ff" strokeDasharray="3 4"/>
          <polyline points={values.map((v,i)=>`${4+i*292/Math.max(1,values.length-1)},${y(v)}`).join(' ')} stroke="#dcff3b" strokeWidth="2.2" fill="none"/>
          {values.map((v,i)=><circle key={i} cx={4+i*292/Math.max(1,values.length-1)} cy={y(v)} r="2" fill="#dcff3b"/>)}
        </svg>
        <div className="row"><b>Fatigue index</b><span>{data.fatigue.index??'Pending'} <Trend size={16}/> {data.fatigue.trend}</span></div>
        <p>{data.fatigue.explain}</p>
      </button>
      <div className={`risk ${data.load_risk.level}`}>{data.load_risk.level} load risk</div>
      {data.load_risk.reasons?.map(reason=><button className="reason" key={reason} onClick={explain}>{reason}</button>)}
      <small>Load risk from tracking, not a medical assessment</small>
      {data.forecast?.p50?.length?<button className="chart" onClick={explain}>
        <Band forecast={data.forecast} baseline={base} time={data.t} current={values.at(-1)??base}/>
      </button>:<p>Forecast unavailable for this window.</p>}
      {data.suggestion && <button className="suggestion" onClick={explain}>{data.suggestion}</button>}
      <div className="row">{data.why_id && <button onClick={explain}>Why these numbers?</button>}<Trace url={data.trace_url}/></div>
      <AskPlayer playerId={id} t={time} name={player?.short_name||data.name} onDraw={onAskDraw}/>
    </>}
    </>}
  </section>
}
