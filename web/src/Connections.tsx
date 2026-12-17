import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { motion } from 'motion/react'
import rough from 'roughjs'
import { X } from 'lucide-react'
import { network } from './api'
import type { Network } from './api'
import { Field } from './Pitch'

const generator=rough.generator()

export function Connections({id,time,select,video=false}:{id:string;time:number;select:(id:string)=>void;video?:boolean}) {
  const [data,set]=useState<Network>()
  const [failed,fail]=useState(false)
  const [detail,describe]=useState('')
  const marker=useId()
  const drawer=useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    let active=true
    network(video).then(d=>{if(active)set(d)}).catch(()=>{if(active)fail(true)})
    return ()=>{active=false}
  },[video])
  const bucket=data?.buckets.filter(b=>b.until_min<=time/60).at(-1)
  const selected=bucket?.nodes[id]
  const paths=useMemo(()=>{
    if(!selected || !bucket)return []
    return bucket.edges.flatMap((edge,i)=>{
      const a=bucket.nodes[edge.from],b=bucket.nodes[edge.to]
      if(a?.team!==selected.team || b?.team!==selected.team)return []
      const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy)
      if(len<1)return []
      const ux=dx/len,uy=dy/len
      const path=generator.line(a.x-uy,a.y+ux,b.x-uy-ux*3,b.y+ux-uy*3,
        {roughness:.25,seed:i+1,disableMultiStroke:true,preserveVertices:true})
      return [{edge,d:generator.toPaths(path)[0].d,active:edge.from===id||edge.to===id}]
    }).sort((a,b)=>Number(a.active)-Number(b.active))
  },[bucket,id,selected])
  if(failed)return <p>Connections unavailable for this match.</p>
  if(!data)return <p>Loading connections...</p>
  if(!bucket || !selected)return <p>No completed tracking window for this player yet.</p>
  return <section className="connections">
    <p aria-live="polite">{detail || [...paths].reverse().find(p=>p.active)?.edge.explain || selected.name}</p>
    <svg viewBox="-5 -6 115 80" aria-label="Player connections">
      <defs><marker id={marker} markerWidth="3" markerHeight="3" refX="2.6" refY="1.5" orient="auto"><path d="M0 0L3 1.5L0 3Z" fill="white"/></marker></defs>
      <Field/>
      {paths.map(({edge,d,active})=><g key={`${edge.from}:${edge.to}`} opacity={active?1:.16} onPointerEnter={()=>describe(edge.explain)} onClick={()=>describe(edge.explain)}>
        <motion.path d={d} stroke="white" fill="none" initial={{strokeWidth:.1}} animate={{strokeWidth:Math.min(2.6,.25+Math.sqrt(edge.passes)*.36)}} markerEnd={`url(#${marker})`}/>
        <path d={d} strokeWidth="3" stroke="transparent" fill="none"><title>{edge.explain}</title></path>
      </g>)}
      {Object.entries(bucket.nodes).filter(([,n])=>n.team===selected.team).map(([key,n])=>{
        const explain=paths.filter(p=>p.active && [p.edge.from,p.edge.to].includes(key)).sort((a,b)=>b.edge.passes-a.edge.passes)[0]?.edge.explain || n.name
        return <g key={key} transform={`translate(${n.x} ${n.y})`} tabIndex={0} role="button" aria-label={n.name} onPointerEnter={()=>describe(explain)} onFocus={()=>describe(explain)} onClick={()=>select(key)} onKeyDown={e=>{if(e.key==='Enter')select(key)}}>
          <circle r={key===id?4:3} fill={key===id?'#cc0000':'#181819'} stroke="white" strokeWidth=".4"/>
          <text y="1.2" textAnchor="middle" fill="white" fontSize="3.7" fontWeight="700">{n.num}</text>
        </g>
      })}
    </svg>
    <small>Through minute {bucket.until_min} · {video?'Time nearby':'Completed passes'}</small>
    <button onClick={()=>drawer.current?.showModal()}>Why these connections?</button>
    <dialog ref={drawer} aria-label="Connection evidence"><article>
      <div className="row eyebrow">Connections<button aria-label="Close evidence" onClick={()=>drawer.current?.close()}><X/></button></div>
      <p>{detail || selected.name}</p><p>{data.source}</p><details><summary>For analysts: show the query</summary><pre>{data.sql}</pre></details>
    </article></dialog>
  </section>
}
