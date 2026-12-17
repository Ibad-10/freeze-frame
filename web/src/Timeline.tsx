import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, CircleDot, FastForward, MoveHorizontal, Shield, Zap, X } from 'lucide-react'
import type { Mark } from './api'
import { LiveSQL } from './LiveSQL'

export const clock = (t:number) => [Math.floor(t/60),Math.floor(t%60)].map(n=>String(n).padStart(2,'0')).join(':')
const filters=['All','Attack','Defence','Goals']
function category(m:Mark) {
  if(m.kind==='goal')return 'Goals'
  if(m.side==='attack' || /overload|line_break|shot|breakaway|through_ball|counter_attack/.test(m.kind))return 'Attack'
  return 'Defence'
}

export function Timeline({start,finish,time,list,play,jump,local}:{start:number;finish:number;time:number;list:Mark[];play:(t:number)=>void;jump:(m:Mark)=>void;local?:boolean}) {
  const track=useRef<HTMLDivElement>(null)
  const dialog=useRef<HTMLDialogElement>(null)
  const [width,measure]=useState(0)
  const [marks,show]=useState<Mark[]>([])
  const [filter,setFilter]=useState('All')
  const [scrub,preview]=useState<number>()
  const dragging=useRef(false)
  const fraction=(t:number)=>(t-start)/(finish-start||1)
  useEffect(()=>{
    const observer=new ResizeObserver(([entry])=>measure(entry.contentRect.width))
    observer.observe(track.current!)
    return ()=>observer.disconnect()
  },[])
  function open(items:Mark[]) {show(items);setFilter('All');dialog.current?.showModal()}
  const groups:{x:number;items:Mark[]}[]=[]
  for (const m of list) {
    const x=Math.min(width-44,Math.max(0,width*fraction(m.t)-22))
    const last=groups.at(-1)
    if(last && x-last.x<44) last.items.push(m)
    else groups.push({x,items:[m]})
  }
  return <div className="timeline">
    <button className="index" disabled={!list.length} aria-label="Moments" onClick={()=>open(list)}><FastForward size={17}/><span>Moments</span></button>
    <span>{clock(scrub??start)}</span>
    <div className="track" ref={track}>
      <div className="elapsed" style={{width:fraction(scrub??time)*100+'%'}}/>
      <input type="range" aria-label="Replay time" min={start} max={finish} step=".1" value={scrub??time}
        onPointerDown={e=>{dragging.current=true;e.currentTarget.setPointerCapture(e.pointerId)}}
        onPointerCancel={()=>{dragging.current=false;preview(undefined)}}
        onPointerUp={e=>{dragging.current=false;preview(undefined);play(+e.currentTarget.value)}}
        onChange={e=>dragging.current?preview(+e.target.value):play(+e.target.value)}/>
      {width>0 && groups.map(({x,items})=>{
        const first=items.find(m=>category(m)==='Goals')??items[0],many=items.length>1
        const label=items.map(m=>m.title).join(' · ')
        const type=category(first)
        const Icon=type==='Goals'?CircleDot:type==='Attack'?ArrowUpRight:first.kind==='line_gap'?MoveHorizontal:first.kind==='counter_press'?Zap:Shield
        return <button key={first.moment_id} className={type} title={label} aria-label={label} style={{left:x}}
          onClick={()=>many?open(items):jump(first)}><Icon size={type==='Goals'?21:15}/></button>
      })}
    </div>
    <span>{clock(finish)}</span>
    {!local && <LiveSQL/>}
    <dialog ref={dialog} aria-label="Moments list" onClick={e=>{if(e.target===dialog.current)dialog.current.close()}}>
      <article><div className="row eyebrow">Moments<button aria-label="Close list" onClick={()=>dialog.current?.close()}><X/></button></div>
        <nav className="tabs">{filters.map(f=><button key={f} aria-pressed={filter===f} onClick={()=>setFilter(f)}>{f}</button>)}</nav>
        {marks.filter(m=>filter==='All'||category(m)===filter).map(m=><button className="jump" key={m.moment_id} onClick={()=>{dialog.current?.close();jump(m)}}><b>{clock(m.t)}</b>{m.title}</button>)}
        {filter!=='All' && !marks.some(m=>category(m)===filter) && <p>No matching moments here.</p>}
      </article>
    </dialog>
  </div>
}
