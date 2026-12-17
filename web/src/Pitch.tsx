import { memo, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { PointerEvent } from 'react'
import type { Area, Frame, Match, Move, XY } from './api'
import { Hand } from 'lucide-react'
import { Heat } from './Analysis'
import type { Trial } from './Analysis'
import type { stadium } from './broadcast'
import { InkLayer } from './ink/InkLayer'
import type { InkLayerProps } from './ink/types'

export const Field = memo(function Field() {
  return <g fill="none" stroke="#dbeaff" strokeWidth=".17" opacity=".73">
    <path d="M0 0H105V68H0Z M52.5 0V68"/>
    <circle cx="52.5" cy="34" r="9.15"/><circle cx="52.5" cy="34" r=".32" fill="white"/>
    {[0,1].map(i=><g key={i} transform={i?'translate(105 0) scale(-1 1)':''}>
      <path d="M0 13.84H16.5V54.16H0 M0 24.84H5.5V43.16H0 M0 30.34H-1.7V37.66H0 M16.5 26.69A9.15 9.15 0 0 1 16.5 41.31 M1 0A1 1 0 0 1 0 1 M1 68A1 1 0 0 0 0 67"/>
      <circle cx="11" cy="34" r=".26" fill="white"/>
    </g>)}
  </g>
})

function numberColor(hex:string) {
  const value=parseInt(hex.slice(1),16)
  return .299*(value>>16)+.587*(value>>8&255)+.114*(value&255)>155?'#1d2a5a':'white'
}
type Props = {frame:Frame; match:Match; frozen:boolean; area?:Area;askArea:(a:Area)=>void;hint:boolean;defender?:string;trial?:Trial;after:boolean;move:(m:Move)=>void;selected?:string;select:(id:string)=>void;three:boolean;fallback:()=>void;focus?:XY;hover:(id:string)=>void;inspect:(id:string)=>void;high:Set<string>}
export type InkProps=Omit<InkLayerProps,'toScreen'|'playerPos'>
export function Pitch({frame,match,frozen,area,askArea,hint,defender,trial,after,move,selected,select,three,fallback,focus,hover,inspect,high,ink}:Props & {ink:InkProps}) {
  const canvas=useRef<HTMLCanvasElement>(null)
  const overlay=useRef<SVGSVGElement>(null)
  const scene=useRef<ReturnType<typeof stadium>|null>(null)
  const orbit=useRef<XY|null>(null)
  const [ready,setReady]=useState(false)
  const projected=three && ready
  const lasso=useRef<XY|null>(null)
  const [preview,setPreview]=useState<Area>()
  const region=preview??area
  const target=frame.players.find(p=>p.id===defender)
  const hintRef=useRef<HTMLDivElement>(null)
  useLayoutEffect(()=>{
    if(!hint || !target)return
    let raf=0
    const start=performance.now()
    function place(){
      const el=hintRef.current
      if(!el || !target)return
      const [x,y]=toScreen(target.x,target.y)
      const parent=el.parentElement!
      el.style.left=`${Math.max(6,Math.min(parent.clientWidth-el.offsetWidth-6,x-el.offsetWidth/2))}px`
      el.style.top=`${y>parent.clientHeight/2 || (parent.clientWidth<900 && y>85)?y-74:y+36}px`
      if(performance.now()-start<900)raf=requestAnimationFrame(place)
    }
    place()
    return ()=>cancelAnimationFrame(raf)
  },[target,hint,projected])
  useLayoutEffect(()=>{
    if(!three) return
    let active=true
    const node=canvas.current!
    node.addEventListener('webglcontextlost',fallback)
    import('./broadcast').then(({stadium})=>{
      if (!active || !canvas.current || !overlay.current) return
      scene.current=stadium(canvas.current,overlay.current,match)
      setReady(true)
    }).catch(()=>{if(active)fallback()})
    return ()=>{active=false;node.removeEventListener('webglcontextlost',fallback);scene.current?.dispose();scene.current=null;setReady(false)}
  },[three,match])
  useLayoutEffect(()=>{
    if (projected) scene.current?.focus(trial?undefined:focus)
  },[projected,focus,!!trial])
  const group = useRef<SVGGElement>(null)
  const trail = useRef<SVGPolylineElement>(null)
  const previous = useRef(frame)
  const history = useRef<XY[]>([])
  const follow=useRef<SVGPolylineElement>(null)
  const route=useRef<{id?:string;points:XY[]}>({points:[]})
  const [drag,setDrag]=useState<Move>()
  const moved=useMemo(()=>{
    const positions=new Map<string,Move>()
    if(after && trial)for(const m of trial.moves??[trial.move])positions.set(m.id,m)
    if(drag)positions.set(drag.id,drag)
    return positions
  },[after,trial,drag])
  function toScreen(x:number,y:number) {
    if(scene.current)return scene.current.screen(x,y)
    const svg=overlay.current
    if(!svg)return [NaN,NaN]
    const s=Math.min(svg.clientWidth/111,svg.clientHeight/74)
    return [svg.clientWidth/2+(x-52.5)*s,svg.clientHeight/2+(y-34)*s]
  }
  const pointer=useRef<{id:number;player:Move;start:DOMPoint;target:Move}|null>(null)
  const inkPress=useRef<{x:number;y:number;slid:boolean}|null>(null)
  function coords(e:PointerEvent<HTMLDivElement>) {
    if(scene.current) return scene.current.point(e.clientX,e.clientY)
    return new DOMPoint(e.clientX,e.clientY).matrixTransform(overlay.current!.getScreenCTM()!.inverse())
  }
  function down(e:PointerEvent<HTMLDivElement>) {
    if(!e.isPrimary || e.button!==0 || (trial && !trial.result) || ink.penEnabled) return
    const onInk=(e.target as Element).closest('.ink-mark')
    inkPress.current=onInk?{x:e.clientX,y:e.clientY,slid:false}:null
    const start=coords(e)
    const hit=(e.target as Element).closest('[data-player]')?.getAttribute('data-player')
    let nearest=projected?3.2:Math.max(2.1,22/overlay.current!.getScreenCTM()!.a)
    let player:Move|undefined
    for (const p of frame.players) {
      const q=moved.get(p.id)??p
      if(hit===q.id) {player=q;break}
      const distance=Math.hypot(q.x-start.x,q.y-start.y)
      if(distance<nearest){nearest=distance; player=q}
    }
    // A stationary tap belongs to the ink. Once dragged, capture the
    // pointer on the pitch so an overlapping stroke can't steal the drop.
    if(onInk){
      if(player && frozen)pointer.current={id:e.pointerId,player,start,target:player}
      return
    }
    select(player?.id??'')
    if(!frozen) {if(player)inspect(player.id);return}
    e.currentTarget.setPointerCapture(e.pointerId)
    if (!player) {
      if(e.shiftKey)orbit.current={x:e.clientX,y:e.clientY}
      else lasso.current=start
      return
    }
    pointer.current={id:e.pointerId,player,start,target:player}
  }
  function dragTo(e:PointerEvent<HTMLDivElement>) {
    const press=inkPress.current
    if(press && !press.slid && e.buttons){
      if(Math.hypot(e.clientX-press.x,e.clientY-press.y)<5)return
      press.slid=true
      e.currentTarget.setPointerCapture(e.pointerId)
      if(pointer.current)select(pointer.current.player.id)
    }
    if(lasso.current && e.isPrimary) {
      const a=lasso.current,b=coords(e)
      setPreview({x0:Math.max(0,Math.min(a.x,b.x)),x1:Math.min(105,Math.max(a.x,b.x)),y0:Math.max(0,Math.min(a.y,b.y)),y1:Math.min(68,Math.max(a.y,b.y))})
      return
    }
    if(orbit.current && e.isPrimary) {
      scene.current?.orbit(e.clientX-orbit.current.x,e.clientY-orbit.current.y)
      orbit.current={x:e.clientX,y:e.clientY}
    }
    const active=pointer.current
    if(!active || active.id!==e.pointerId) return
    const {player,start}=active, now=coords(e)
    const x=Math.max(0,Math.min(105,player.x+now.x-start.x))
    const y=Math.max(0,Math.min(68,player.y+now.y-start.y))
    active.target={id:player.id,x:+x.toFixed(2),y:+y.toFixed(2)}
    setDrag(active.target)
  }
  function release(e:PointerEvent<HTMLDivElement>) {
    if(lasso.current){
      lasso.current=null
      if(e.type==='pointerup' && preview && preview.x1-preview.x0>1 && preview.y1-preview.y0>1)askArea(preview)
      setPreview(undefined)
    }
    orbit.current=null
    const active=pointer.current
    if (!active || active.id!==e.pointerId) return
    const {player,target}=active
    pointer.current=null
    setDrag(undefined)
    if(e.type==='pointerup' && frozen && Math.hypot(player.x-target.x,player.y-target.y)>.35) move(target)
    else if(e.type==='pointerup' && !inkPress.current)inspect(player.id)
  }
  useLayoutEffect(()=>{
    const last = previous.current
    previous.current = frame
    const snap = frozen || frame.t<=last.t || frame.t-last.t>1.7 || matchMedia('(prefers-reduced-motion: reduce)').matches
    history.current = snap ? [] : [...history.current.slice(-5),last.ball]
    const nodes = Array.from(group.current!.children)
    const to = [...frame.players.map(p=>moved.get(p.id)??p),frame.ball]
    const from = [...frame.players.map(p=>last.players.find(q=>q.id===p.id)??p),last.ball]
    const selectedIndex=frame.players.findIndex(p=>p.id===selected)
    if(route.current.id!==selected || Math.abs(last.t-frame.t)>2)route.current={id:selected,points:[]}
    if(selectedIndex>=0 && last.t!==frame.t)route.current.points=[...route.current.points.slice(-15),from[selectedIndex]]
    let raf = 0
    const start = performance.now()
    function paint(now:number) {
      const k = snap ? 1 : Math.min(1,Math.max(0,(now-start)/100))
      const locations=nodes.map((node,i)=>{
        const p=from[i], q=to[i]
        const x=p.x+(q.x-p.x)*k, y=p.y+(q.y-p.y)*k
        node.setAttribute('transform',`translate(${x} ${y})`)
        if (i<frame.players.length) node.firstElementChild?.setAttribute('d',snap?'':`M0 0L${(p.x-x)*2} ${(p.y-y)*2}`)
        if (q===frame.ball) trail.current?.setAttribute('points',[...history.current,{x,y}].map(v=>`${v.x},${v.y}`).join(' '))
        return {x,y}
      })
      scene.current?.update(frame.players,locations,nodes)
      if(selectedIndex>=0)follow.current?.setAttribute('points',[...route.current.points,locations[selectedIndex]].map(v=>`${v.x},${v.y}`).join(' '))
      else follow.current?.removeAttribute('points')
      if (k<1) raf=requestAnimationFrame(paint)
    }
    paint(start)
    return ()=>cancelAnimationFrame(raf)
  },[frame,frozen,moved,projected,selected])
  return <div className="pitch-layers" onPointerDown={down} onPointerMove={dragTo} onPointerUp={release} onPointerCancel={release}
    onClickCapture={e=>{if(inkPress.current?.slid)e.stopPropagation()}}>
  {three && <canvas ref={canvas} className="broadcast"/>}
  <svg ref={overlay} className={`pitch ${frozen?'frozen':''} ${projected?'projected':''}`} viewBox="-3 -3 111 74" aria-label="Tactical pitch">
    <defs>
      <radialGradient id="contact"><stop offset=".55" stopColor="#020815" stopOpacity=".76"/><stop offset="1" stopColor="#020815" stopOpacity="0"/></radialGradient>
      {(['home','away'] as const).map(side=><radialGradient key={side} id={`glow-${side}`}>
        <stop offset=".60" stopColor={match[side].color} stopOpacity=".48"/>
        <stop offset="1" stopColor={match[side].color} stopOpacity="0"/>
      </radialGradient>)}
    </defs>
    {!projected && Array.from({length:6},(_,i)=><rect key={i} x={i*17.5} y="0" width="8.75" height="68" fill="#a6daff" opacity=".045"/>)}
    {trial?.result && <Heat result={trial.result} after={after} match={match}/>}
    <Field/>
    {region && <rect x={region.x0} y={region.y0} width={Math.max(0,region.x1-region.x0)} height={Math.max(0,region.y1-region.y0)} fill="#ffffff24" stroke="white" strokeWidth=".28" strokeDasharray=".9 .5"/>}
    {hint && target && !drag && <path d={`M${target.x} ${target.y}q${target.x>54?-6:6} -5 ${target.x>54?-10:10} 0`} stroke="white" strokeDasharray=".55 .55" strokeWidth=".32" opacity=".75" fill="none"/>}
    <polyline ref={follow} fill="none" stroke="#ffffff" strokeWidth=".48" opacity=".75" pointerEvents="none"/>
    {frame.players.map(origin=>{
      const destination=moved.get(origin.id)
      return destination && <g key={origin.id} className="move-ghost" stroke="#ffffff" strokeWidth=".35" strokeDasharray=".9 .6" fill="none" pointerEvents="none">
        <circle cx={origin.x} cy={origin.y} r="2" fill={match[origin.team].color} fillOpacity=".24"/>
        <path d={`M${origin.x} ${origin.y}L${destination.x} ${destination.y}`}/>
      </g>
    })}
    <polyline ref={trail} fill="none" stroke="#ffb020" strokeWidth=".6" opacity=".6" strokeLinecap="round"/>
    <path d="M46 65H58L56 63.6M58 65L56 66.4" fill="none" stroke={match.home.color} strokeWidth=".45" opacity=".8"/>
    <g ref={group}>
      {frame.players.map(p=><g key={p.id} data-player={p.id} opacity={p.visible===false ? .44 : 1}
        onPointerEnter={e=>e.pointerType==='mouse' && hover(p.id)} onPointerLeave={()=>hover('')}>
        <path stroke={match[p.team].color} strokeWidth="1.65" strokeLinecap="round" opacity=".52" pointerEvents="none"/>
        {(high.has(p.id) || p.load_risk?.level==='high') && <circle className="risk-halo" r="3.2" stroke="#ffbf52" strokeWidth=".5" fill="#ffbf5233"/>}
        {selected===p.id && <circle r="2.65" stroke="#ffffff" strokeWidth=".37" fill="none"/>}
        <circle cx=".25" cy=".45" r="2.65" fill="url(#contact)" pointerEvents="none"/>
        <g key={String(projected)} className="disc" style={{color:match[p.team].color}}>
        <circle r="2.7" fill={`url(#glow-${p.team})`} pointerEvents="none"/>
        <circle r="1.87" fill={match[p.team].color} stroke="#ffffffcc" strokeWidth=".14"/>
        <text fontWeight="900" fill={numberColor(match[p.team].color)} fontSize="2.05" textAnchor="middle" y=".73">{p.num || p.id.replace('#P','')}</text>
        </g>
      </g>)}
      <g><circle r="1.12" fill="#ffb020" stroke="#101625" strokeWidth=".3"/><circle r=".36" fill="#142300"/></g>
    </g>
  </svg>
  {hint && target && <div ref={hintRef} className="drag-hint" hidden={!!drag}><Hand size={14}/> Drag me: what if he stayed?</div>}
  {(frozen || ink.penEnabled || !!ink.marks.length) && <InkLayer {...ink} toScreen={toScreen} playerPos={id=>{
    const p=id==='#B'?frame.ball:moved.get(id)??frame.players.find(p=>p.id===id)
    return p?[p.x,p.y]:null
  }}/>}
  </div>
}
