import { useEffect, useRef, useState } from 'react'
import { Database, X } from 'lucide-react'
import NumberFlow from '@number-flow/react'
import { mock, request } from './api'
import type { Evidence } from './api'

type Stats = {rows_per_s?:number;last_ms?:number;lag_ms?:number}
type Query = {sql:string;ms?:number;rows?:number;tag?:string;engine?:string}

function useUpdates<T>(get:()=>Promise<T>,delay:number,enabled=true) {
  const [value,set]=useState<T>()
  const [error,fail]=useState(false)
  useEffect(()=>{
    if(!enabled)return
    let active=true,timer:ReturnType<typeof setTimeout>
    async function refresh() {
      let delayMs=delay
      if(!document.hidden) {
        try {
          const data=await get()
          if(active){set(data);fail(false)}
        }catch(e){
          if(active)fail(true)
          if(e instanceof Error && e.message.includes('(404)'))return
          delayMs=30000
        }
      }
      if(active && !mock)timer=setTimeout(refresh,delayMs)
    }
    refresh()
    return ()=>{active=false;clearTimeout(timer)}
  },[enabled,delay])
  return {value,error}
}

export function LiveSQL() {
  const ref=useRef<HTMLDialogElement>(null)
  const [open,toggle]=useState(false)
  const stats=useUpdates(()=>request<Stats>('ch_stats'),5000,!mock)
  const queries=useUpdates(async()=>mock?[{sql:(await request<Evidence>('why/sample')).sql} as Query]:request<Query[]>('queries?limit=8'),4000,open)
  const {rows_per_s:rate,last_ms:ms,lag_ms:lag}=stats.value??{}
  if(stats.error && !open)return null
  return <>
    <button className="sql-live" onClick={()=>{toggle(true);ref.current?.showModal()}}>
      <Database size={14}/> <span>ClickHouse</span>
      <small>{mock?'Synthetic':stats.error?'Unavailable':!stats.value?'Connecting':
        <>{rate!=null && <><NumberFlow value={rate} format={{notation:'compact',maximumFractionDigits:1}}/> rows/s</>}{lag!=null?` · ${lag} ms lag`:ms!=null?` · ${ms} ms`:''}</>}</small>
    </button>
    <dialog ref={ref} aria-label="ClickHouse queries" onClose={()=>toggle(false)} onClick={e=>{if(e.target===ref.current)ref.current.close()}}>
      <article><div className="row eyebrow">ClickHouse<button aria-label="Close queries" onClick={()=>ref.current?.close()}><X/></button></div>
        <h2>{mock?'Synthetic query':'Recent queries'}</h2>
        {queries.error?<p>Queries unavailable. Close and reopen to retry.</p>:!queries.value?<p>Loading queries...</p>:
          !queries.value.length?<p>Waiting for the first query...</p>:queries.value.map((q,i)=><section className="query" key={i}>
            <div className="row"><b>{q.tag || q.engine || 'SQL'}</b><span>{q.rows!=null && `${q.rows.toLocaleString()} rows · `}{q.ms!=null && `${q.ms} ms`}</span></div>
            <pre>{q.sql}</pre>
          </section>)}
      </article>
    </dialog>
  </>
}
