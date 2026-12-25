import { useEffect, useRef, useState } from 'react'
import NumberFlow from '@number-flow/react'
import { BadgeCheck, CircleAlert, Cpu, ExternalLink, RotateCcw, X } from 'lucide-react'
import { displayPlayer, mock, named, request, saved, savedWhatIf } from './api'
import { GpuOff } from './GpuOff'
import type { Control, Evidence, Match, Move, Player, Simulation, VideoMoment } from './api'

export function Trace({url}:{url?:string}) {
  if (!url || !/^https?:\/\//i.test(url)) return null
  return <a href={url} target="_blank" rel="noreferrer">Open trace · Langfuse <ExternalLink size={16}/></a>
}

export function Why({id,close,trace,players,clip}:{id:string;close:()=>void;trace?:string;players:Player[];clip?:VideoMoment}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [data,setData] = useState<Evidence>()
  const [error,setError] = useState(false)
  const [attempt,retry] = useState(0)
  const [step,advance]=useState(0)
  const localClip=!!clip && ['clip-distance','clip-shape','clip-speed'].includes(id)
  useEffect(()=>{
    if(!data)return
    if(matchMedia('(prefers-reduced-motion:reduce)').matches){advance(100);return}
    let n=0
    const timer=setInterval(()=>{advance(++n);if(n>=100)clearInterval(timer)},15)
    return ()=>clearInterval(timer)
  },[data])
  useEffect(()=>{
    const node=dialog.current!
    node.showModal()
    return ()=>node.close()
  },[])
  useEffect(()=>{
    let active=true
    setError(false)
    if(localClip)return
    request<Evidence>(`why/${encodeURIComponent(id)}`).then(d=>active && setData(d)).catch(()=>active && setError(true))
    return ()=>{active=false}
  },[id,attempt,localClip])
  return <dialog ref={dialog} aria-label="Drawing evidence" onCancel={close} onClick={e=>{if(e.target===dialog.current)close()}}>
    <article>
      <div className="row eyebrow">{localClip?'Tracking evidence':'Why this drawing?'}<button onClick={close} aria-label="Close evidence"><X/></button></div>
      {localClip && clip?<>
        <h2>{clip.title}</h2>
        <p>Video tracking at {clip.t} seconds · {clip.beats[0].draw[0].refs.map(ref=>ref.replace('#P','P')).join(', ')}</p>
        {id==='clip-distance'?<><p>The gap is the straight-line distance between the two defenders. The arrow illustrates a possible run.</p>
          <pre>distance = hypot(x24 - x9, y24 - y9)</pre></>:
          id==='clip-shape'?<p>Width is the distance across the pitch between the two widest players in the marked group. Depth is the distance from the back of the group to the front.</p>:
          <p>The sprint speed comes from the clip's recorded moment. The live label measures displacement over roughly half a second, so the two values can differ.</p>}
      </>:error?<button onClick={()=>retry(attempt+1)}>Evidence unavailable · Retry</button>:!data?<p>Checking the claim...</p>:<>
        {data._synthetic && <p className="notice">Synthetic {data.why_id!==id?'example · different drawing':'evidence'}</p>}
        <h2>{named(data.claim,players)}</h2>
        <p>References: {named(data.refs.join(' · '),players) || 'None'}</p>
        {data.computed!=null && data.refs.length===2 && /gap|distance/i.test(data.claim) && <svg viewBox="0 0 300 56" width="100%" aria-label="Measured gap">
          <path d="M25 28H275" stroke="white" strokeDasharray="4 3"/><circle cx="24" cy="28" r="12" fill="white"/><circle cx="276" cy="28" r="12" fill="white"/>
          <rect x="105" y="10" width="90" height="36" fill="#222" rx="8"/><text fill="white" x="150" y="34" textAnchor="middle">{data.computed} m</text>
        </svg>}
        {data.computed!=null && step>=40 && <dl>{(['computed','claimed','tolerance'] as const).map(key=><div key={key}><dt>{key==='computed'?'Measured':key==='claimed'?'Gaffer':'Tolerance'}</dt><dd>{typeof data[key]==='number'?<NumberFlow value={data[key]} format={{maximumFractionDigits:4}}/>:data[key]??'—'}</dd></div>)}</dl>}
        {step>=80 && (data.computed==null?<p className="warning"><CircleAlert/>Not checked</p>:<p style={{animation:'in .22s'}} className={data.verified?'verified':'warning'}>{data.verified?<BadgeCheck/>:<CircleAlert/>}{data.corrected?'Corrected by verifier':data.verified?'Verified':'Not verified'}</p>)}
        <p>{data._synthetic?'Synthetic example':`Source: ${clip?'Video tracking':data.engine && data.engine!=='none'?data.engine:'Match data'}`}</p>
        <Trace url={data.trace_url || data.langfuse_url || trace}/>
        <details><summary>For analysts: show the query</summary>
          <pre>{data.sql?data.sql.slice(0,Math.floor(data.sql.length*step/60)):'No query for this drawing.'}</pre>
          <p>{data.model}</p>
        </details>
        <p><a href="/METHODS.md" target="_blank" rel="noreferrer">How is this calculated?</a></p>
      </>}
    </article>
  </dialog>
}

export type Trial = {move:Move; moves?:Move[]; result?:Simulation; preview?:Simulation; error?:boolean}
export function useTrial() {
  const [trial,set] = useState<Trial>()
  const [after,setAfter] = useState(true)
  const generation=useRef(0)
  const stack=useRef<{moment_id:string;moves:Move[]}>({moment_id:'',moves:[]})
  function clear() {++generation.current; stack.current={moment_id:'',moves:[]}; set(undefined);setAfter(true)}
  async function run(moment_id:string,move:Move) {
    const version=++generation.current
    // Keep every dragged player moved: one simulation with all moves on this moment.
    if(stack.current.moment_id!==moment_id) stack.current={moment_id,moves:[]}
    const moves=[...stack.current.moves.filter(m=>m.id!==move.id),move]
    stack.current.moves=moves
    if(saved && !mock){set({move,moves,error:true});return}
    set({move,moves}); setAfter(true)
    try {
      const result=await request<Simulation>('whatif',{moment_id,moves})
      if(!mock && result._synthetic)throw Error('Live simulation unavailable')
      for (const outcome of [result.before,result.after]) {
        const {w,h,cells}=outcome.control
        if (!Number.isFinite(outcome.p_concede) || !w || !h || cells.length!==w*h) throw Error('Incomplete simulation')
      }
      if (version!==generation.current) return
      if (mock) {
        set({move,moves,preview:result})
        await new Promise(resolve=>setTimeout(resolve,result.ms))
      }
      if (version===generation.current) set({move,moves,result})
    } catch {
      if (version===generation.current) set({move,moves,error:true})
    }
  }
  async function example(moment_id:string) {
    const version=++generation.current
    const run=await savedWhatIf(moment_id).catch(()=>undefined)
    if(version!==generation.current || !run)return
    stack.current={moment_id,moves:[run.move]}
    set({move:run.move,moves:[run.move],result:run.result}); setAfter(true)
  }
  return {trial,run,example,clear,after,setAfter}
}

function texture(control:Control,match:Match) {
  const canvas=document.createElement('canvas')
  canvas.width=control.w
  canvas.height=control.h
  const ctx=canvas.getContext('2d')!
  control.cells.forEach((v,i)=>{
    ctx.fillStyle=match[v>.5?'home':'away'].color
    ctx.globalAlpha=Math.abs(v-.5)*1.35
    ctx.fillRect(i%control.w,Math.floor(i/control.w),1,1)
  })
  return canvas.toDataURL()
}
export function Heat({result,after,match}:{result:Simulation;after:boolean;match:Match}) {
  const [images]=useState(()=>[texture(result.before.control,match),texture(result.after.control,match)])
  const [ready,setReady]=useState(false)
  useEffect(()=>{const timer=setTimeout(()=>setReady(true),180); return ()=>clearTimeout(timer)},[])
  return <g className="heat">{images.map((href,i)=><image key={i} href={href} width="105" height="68" preserveAspectRatio="none" opacity={Number(ready && after)===i?1:0}/>)}</g>
}
function percentage(p:number) {return `${+(p*100).toFixed(p<.1?2:1)}%`}
function thirdArea(control:Control,home:boolean) {
  const {w,h,cells}=control
  const area=105*68/(w*h)
  return cells.reduce((total,v,i)=>{
    const column=home?i%w:w-1-i%w
    const fraction=Math.min(1,Math.max(0,w/3-column))
    return total+fraction*area*(home?v:1-v)
  },0)
}
function Space({result:r,player,after}:{result:Simulation;player?:Player;after:boolean}){
  const home=(r.defending??player?.team)==='home'
  const before=thirdArea(r.before.control,home),next=thirdArea(r.after.control,home)
  const delta=r.space_won_m2??next-before
  const headline=r.headline
  const [ready,set]=useState(false)
  useEffect(()=>{const timer=setTimeout(()=>set(true),160);return ()=>clearTimeout(timer)},[])
  return <>
    <h2>{headline?.text || 'Control in the defensive third'}</h2>
    <div className="space-change"><NumberFlow value={headline?.before??before} format={{maximumFractionDigits:2}}/> → <NumberFlow value={ready && after?headline?.after??next:headline?.before??before} format={{maximumFractionDigits:2}}/>{!headline && ' m²'}</div>
    <p className={delta>0?'better':delta<0?'worse':''}>{delta>0?'+':''}{+delta.toFixed(2)} m² of space {delta<0?'lost':'won'}</p>
  </>
}
const pts=(v:number)=>`${v>0?'+':''}${(v*100).toFixed(1)} pts`
function FanOut({meta}:{meta:Simulation}) {
  return <div className="fanout">
    <div className="compute"><Cpu size={18}/><span>{meta.n_rollouts.toLocaleString('en-GB')} futures on {meta._synthetic?'simulated Modal GPUs':`${meta.containers} Modal GPUs`}<br/>{meta._synthetic?'Synthetic · ':saved && 'Saved run · '}{meta.gpu} · {meta.ms} ms</span></div>
    {!meta._synthetic && <div aria-hidden="true">{Array.from({length:meta.containers},(_,i)=><i key={i} style={{animationDelay:`${i*480/meta.containers}ms`}}/>)}</div>}
  </div>
}
function Count({from,to}:{from:number;to:number}) {
  const [n,set]=useState(from)
  useEffect(()=>{
    const start=performance.now()
    let raf=0
    const tick=(t:number)=>{
      const k=Math.min(1,Math.max(0,(t-start-180)/600))
      set(from+(to-from)*k)
      if(k<1) raf=requestAnimationFrame(tick)
    }
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) set(to)
    else raf=requestAnimationFrame(tick)
    return ()=>cancelAnimationFrame(raf)
  },[from,to])
  return <>{percentage(n)}</>
}
export function Result({trial,after,setAfter,reset,retry,match,player}:{trial:Trial;after:boolean;setAfter:(a:boolean)=>void;reset:()=>void;retry:()=>void;match:Match;player?:Player}) {
  const r=trial.result
  const meta=r??trial.preview
  const current=r?.[after?'after':'before']
  return <div className="story result">
    <div className="row eyebrow">What if · {player?displayPlayer(player):'New position'}{(trial.moves?.length??1)>1 && ` + ${trial.moves!.length-1} more moved`}<button onClick={reset}><RotateCcw size={16}/> Reset move</button></div>
    {meta && <FanOut key={r?'result':'loading'} meta={meta}/>}
    {trial.error && saved && !mock?<><GpuOff>New simulations need the live GPUs, which are switched off.</GpuOff><button onClick={retry}>Show a saved example for this moment</button></>:trial.error?<button onClick={retry}>Simulation unavailable · Retry</button>:!r || !current?<><h2>Running futures on Modal GPUs</h2><progress aria-label="Simulating futures"/></>:<>
      <Space result={r} player={player} after={after}/>
      {percentage(r.before.p_concede)!==percentage(r.after.p_concede) && <>
      <p className="horizon">Chance of conceding in 10 seconds · model estimate</p>
      <div className="chance"><small>{percentage(r.before.p_concede)}</small> → <strong className={current.p_concede<r.before.p_concede?'better':current.p_concede>r.before.p_concede?'worse':''}><Count key={String(after)} from={after?r.before.p_concede:r.after.p_concede} to={current.p_concede}/></strong></div>
      </>}
      <div className="compare">{[false,true].map(a=><button key={String(a)} aria-pressed={a===after} onClick={()=>setAfter(a)}>{a?'After':'Before'}</button>)}</div>
      {r.delta && <p className="delta">Change (model estimate): {pts(r.delta.p_concede)}{r.delta.ci95 && <> · 95% interval {r.delta.ci95.map(pts).join(' to ')}</>}</p>}
      {current.ci95 && <p>95% interval: {current.ci95.map(percentage).join(' to ')}</p>}
      {r.baseline && <p>Ball only: {percentage(r.baseline.p_concede)}</p>}
      <p className="legend">Control: <b style={{color:match.home.color}}>{match.home.short}</b> / <b style={{color:match.away.color}}>{match.away.short}</b></p>
      <Trace url={r.trace_url}/>
    </>}
  </div>
}
