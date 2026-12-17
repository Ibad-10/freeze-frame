import { useEffect, useMemo, useRef, useState } from 'react'
import * as Popover from '@radix-ui/react-popover'
import NumberFlow from '@number-flow/react'
import { BatteryMedium, ChevronDown, TriangleAlert, Zap } from 'lucide-react'
import { commentary, metricaExcerpt, mock, named, request, selectFixture } from './api'
import type { Fixture, Frame, Line, LiveItem, Mark, Match, Player, PlayEvent, Profile, Track, Video } from './api'

export function MatchPicker({match,change,watch}:{match:Match;change:(match:Match)=>void;watch:(soccer:boolean)=>void}) {
  const [items,list]=useState<Fixture[]>()
  const [busy,wait]=useState(false)
  const [error,fail]=useState(false)
  async function load(){
    fail(false)
    if(mock){list([{match_id:match.match_id,title:match.title,sources:['Synthetic']}]);return}
    try{
      const data=await request<Fixture[]|{matches:Fixture[]}>('matches')
      list(Array.isArray(data)?data:data.matches)
    }catch{list([{match_id:match.match_id,title:match.title,sources:[match.source]}])}
  }
  async function choose(id:string){
    wait(true)
    if(id===match.match_id){change(match);return}
    try{
      if(id==='soccertrack_118577'||id==='2e57b9_0'){watch(id==='soccertrack_118577');wait(false);return}
      change(id==='local-metrica'?await metricaExcerpt():await selectFixture(id))
    }
    catch{fail(true);wait(false)}
  }
  return <Popover.Root onOpenChange={open=>{if(open && !items)load()}}>
    <Popover.Trigger className="matches" aria-label="Switch match">Matches <ChevronDown size={14}/></Popover.Trigger>
    <Popover.Portal><Popover.Content className="settings-panel fixture-list" sideOffset={8} collisionPadding={10}>
      <div className="eyebrow">Match centre</div>
      {items?.map(item=><section key={item.match_id}>
        <strong>{item.title}</strong>
        <small>{item.competition} · {item.sources?.join(' + ')}</small>
        <button disabled={busy} aria-label={`Replay as live: ${item.title}`} onClick={()=>choose(item.match_id)}>Replay as live</button>
      </section>)}
      {!items && <p>{match.title}</p>}
      {items && !items.some(m=>/metrica/i.test(m.match_id)) && <section>
        <strong>Metrica Sample Game 1</strong><small>Home v Away · First 57 seconds · Tracking at 10 Hz from 25 Hz</small>
        <button disabled={busy} aria-label="Replay as live: Metrica Sample Game 1" onClick={()=>choose('local-metrica')}>Replay as live</button>
      </section>}
      {items && !items.some(m=>m.match_id==='soccertrack_118577') && <section>
        <strong>SoccerTrack v2</strong><small>Video · GPU tracking · Anonymous players</small>
        <Popover.Close onClick={()=>watch(true)}>Watch clip</Popover.Close>
      </section>}
      {items && !items.some(m=>m.match_id==='2e57b9_0') && <section>
        <strong>Research sample</strong><small>Video · GPU tracking</small>
        <Popover.Close onClick={()=>watch(false)}>Watch sample</Popover.Close>
      </section>}
      {error?<button onClick={load}>Match unavailable · Retry</button>:!items && <p>Loading matches...</p>}
    </Popover.Content></Popover.Portal>
  </Popover.Root>
}

export function trackSpeed(video:Video,frame:number,track:Track) {
  const span=Math.round(video.fps/2)
  const before=video.overlay_frames[frame-span]?.frame===frame-span?video.overlay_frames[frame-span]:
    video.overlay_frames.find(f=>f.frame===frame-span)
  const p=before?.players.find(q=>q.track_id===track.track_id)
  if(!p)return
  return Math.round(3.6*Math.hypot(track.x-p.x,track.y-p.y)*video.fps/span)
}

// Only describe observations. Camera track IDs aren't shirt numbers.
function cameraLine(video:Video,t:number):Line|undefined {
  const f=video.overlay_frames.find(f=>f.frame>=t*video.fps && f.frame<(t+5)*video.fps && f.players.length && f.ball)
  if(!f?.ball){
    const tracked=video.overlay_frames.find(f=>f.frame>=t*video.fps && f.frame<(t+5)*video.fps && f.players.length)
    if(!tracked)return
    return {t:tracked.frame/video.fps,say:`The camera picks up ${tracked.players.length} players in this frame.`,draw:[]}
  }
  const ball=f.ball
  const dist=(p:Track)=>Math.hypot(p.x-ball.x,p.y-ball.y)
  const near=[...f.players].sort((a,b)=>dist(a)-dist(b))
  const carrier=near[0],opponent=near.find(p=>p.team!==carrier.team)
  const speed=trackSpeed(video,f.frame,carrier)
  const name=carrier.jersey?`Number ${carrier.jersey}`:'The nearest player'
  const gap=opponent?Math.hypot(opponent.x-carrier.x,opponent.y-carrier.y):undefined
  const say=dist(carrier)>3?'The ball is in space.':`${name} is close to the ball${speed!=null?` at ${speed} km/h`:''}.`
  return {t:f.frame/video.fps,say:say+(gap!=null && dist(carrier)<=3?` The nearest opponent is ${gap.toFixed(1)} metres away.`:''),draw:[],refs:[`#P${carrier.track_id}`]}
}

function closest(frame:Frame){
  const distance=(p:Player)=>Math.hypot(p.x-frame.ball.x,p.y-frame.ball.y)
  return frame.players.reduce<Player|undefined>((best,p)=>!best || distance(p)<distance(best)?p:best,undefined)
}

export function useCommentary(id:string,time:number,enabled:boolean,events:PlayEvent[],frame?:Frame,video?:Video) {
  const [window,set]=useState<{id:string;lines:Line[]}>()
  const start=Math.floor(time/30)*30
  useEffect(()=>{
    if(!enabled || !id || mock)return
    let active=true
    commentary(id,start).then(lines=>{
      if(active)set(prev=>{
        // Keep the playing object stable across overlapping 60-second windows.
        const retained=prev?.id===id?prev.lines.filter(l=>l.t>=start-9 && l.t<start+60):[]
        const byTime=new Map(retained.map(l=>[l.t,l]))
        for(const l of lines)if(!byTime.has(l.t))byTime.set(l.t,l)
        return {id,lines:[...byTime.values()].sort((a,b)=>a.t-b.t)}
      })
    }).catch(()=>{})
    return ()=>{active=false}
  },[id,start,enabled])
  const line=window?.id===id?window.lines.filter(l=>l.t<=time && time-l.t<9).at(-1):undefined
  const tick=Math.floor(time/5)*5
  // Sample once per caption, not on every interpolated position update.
  const fallback=useMemo<Line|undefined>(()=>{
    if(!enabled)return
    if(video)return cameraLine(video,tick)
    if(!frame)return
    const event=events.filter(e=>time>=e.t && time-e.t<4.5).at(-1)
    const actor=event && frame.players.find(p=>p.id===event.id)
    if(event && actor)return {t:event.t,say:`${actor.short_name||actor.name} ${event.kind==='Carry'?'carries the ball':'plays a pass'}.`,refs:[event.id],draw:[]}
    const p=closest(frame)
    if(!p)return
    const say=p.visible===false?`The replay puts ${p.short_name||p.name} closest to the ball.`:`${p.short_name||p.name} is nearest the ball.`
    return {t:frame.t,say,refs:[p.id],draw:[]}
  },[enabled,id,video,tick,events,!!frame])
  return enabled?line??(fallback && time>=fallback.t?fallback:undefined):undefined
}

const categories=[['tactics','Tactics',Zap],['fatigue','Fatigue',BatteryMedium],['load','Load risk',TriangleAlert]] as const
const rank:Record<string,number>={low:1,elevated:2,high:3}
async function fromProfiles(players:Player[],time:number,active:()=>boolean) {
  const ids=players.filter(p=>!/^GK$|keeper/i.test(p.position||''))
    .sort((a,b)=>b.speed-a.speed).slice(0,3).map(p=>p.id)
  const profiles:Profile[]=[]
  // Limit fallback concurrency on the shared API.
  async function worker(){
    while(active() && ids.length){
      const id=ids.shift()!
      try{
        const p=await request<Profile>(`player/${encodeURIComponent(id)}?t=${time}`)
        if(p.id===id && !p._synthetic && !/keeper|^GK$/i.test(p.position) && p.minutes_on>0)profiles.push(p)
      }catch{continue}
    }
  }
  await Promise.all([worker(),worker(),worker()])
  const items:LiveItem[]=[]
  const tired=profiles.filter(p=>p.fatigue?.pct_vs_first15!=null && p.fatigue.baseline_first15 && p.minutes_on>=15)
    .sort((a,b)=>a.fatigue.pct_vs_first15!-b.fatigue.pct_vs_first15!)[0]
  const loaded=profiles.filter(p=>rank[p.load_risk?.level]).sort((a,b)=>rank[b.load_risk.level]-rank[a.load_risk.level])[0]
  if(tired)items.push({kind:'fatigue',player_id:tired.id,text:`${tired.short_name||tired.name} vs first 15`,value:tired.fatigue.pct_vs_first15!})
  if(loaded)items.push({kind:'load',player_id:loaded.id,text:`${loaded.short_name||loaded.name} · ${loaded.load_risk.level}`})
  return items
}

export function LiveStrip({match,frame,inspect,jump,preview}:{match:Match;frame:Frame;inspect:(id:string)=>void;jump:(m:Mark)=>void;preview:boolean}) {
  const [items,show]=useState<LiveItem[]>([])
  const profiles=useRef<{at:number;items:LiveItem[]}|undefined>(undefined)
  const tick=Math.floor(frame.t/5)*5
  useEffect(()=>{
    if(mock || match.excerpt)return
    let active=true
    async function refresh(){
      const path=`live_insights?match_id=${encodeURIComponent(match.match_id)}&t=${tick}`
      let next:LiveItem[]=[]
      try{
        const d=await request<LiveItem[]|{insights:LiveItem[]}>(path)
        next=Array.isArray(d)?d:d.insights??[]
      }catch{
        const previous=profiles.current
        if(previous && tick>=previous.at && tick-previous.at<30)next=previous.items
        else if(active){
          next=await fromProfiles(frame.players,tick,()=>active)
          if(active && next.length)profiles.current={at:tick,items:next}
        }
      }
      if(active)show(next)
    }
    refresh()
    return ()=>{active=false}
  },[match,tick])
  const nearest=closest(frame)
  return <section inert={preview} className="live-strip" aria-label="Live insights">
    {categories.map(([kind,label,Icon])=>{
      const item=items.find(i=>i.kind===kind && (i.at_t==null || i.at_t<=frame.t))
      const mark=match.moments_index.find(m=>m.moment_id===item?.moment_id)
      const id=item?.player_id || (kind==='tactics'?nearest?.id:undefined)
      const fallback=kind==='tactics' && nearest?`${nearest.short_name||nearest.name} nearest the ball${nearest.visible===false?' (est.)':''}`:''
      if(!item?.text && !fallback)return null
      const text=named(item?.text||fallback,frame.players)
      return <button key={kind} disabled={!mark && !id} title={text} onClick={()=>mark?jump(mark):id && inspect(id)}>
        <Icon size={16}/><span><strong>{label}</strong>
        <span className="strip-detail" key={text}>{text} {typeof item?.value==='number' && !text.includes(String(item.value)) && <><NumberFlow value={item.value} format={{maximumFractionDigits:1}}/>{kind==='fatigue'?'%':''}</>}</span></span>
      </button>
    })}
    {items.some(i=>i.kind==='load') && <small>From tracking, not medical</small>}
  </section>
}
