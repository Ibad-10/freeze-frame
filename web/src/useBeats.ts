import { useEffect, useRef, useState } from 'react'
import { narration } from './api'
import type { Beat } from './api'

// Reuse the exact media element that the fan starts. Mobile browsers can
// otherwise require a new touch before playing each successive line.
const speaker=new Audio()
export function unlockCommentary() {
  speaker.src='data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQIAAACAgA=='
  void speaker.play().catch(()=>{})
}

export function useBeats(next:Beat|undefined,paused:boolean,advance:()=>void,isLive=false) {
  const [queued,set]=useState({beat:next,live:isLive})
  const {beat,live}=queued
  const onEnd=useRef(advance)
  onEnd.current=advance
  const [muted,mute]=useState(false)
  const [word,highlight]=useState(0)
  const [line,showLine]=useState<Beat>()
  const [speaking,speak]=useState(false)
  const [status,setStatus]=useState('')
  const [replay,repeat]=useState(0)
  const [visible,reveal]=useState<number[]>([])
  useEffect(()=>{speaker.muted=muted},[muted])
  useEffect(()=>{
    if(beat===next && isLive===live)return
    function change(){set({beat:next,live:isLive})}
    if(!live || !next || paused || !speaking || speaker.paused){change();return}
    // Keep only the newest pending line when replay speed outruns the voice.
    const remaining=(speaker.duration-speaker.currentTime)*1000
    const wait=Math.min(isLive?5000:1300,Number.isFinite(remaining)?remaining:0)
    const timer=setTimeout(change,Math.max(0,wait))
    return ()=>clearTimeout(timer)
  },[beat,next,isLive,live,paused,speaking])
  useEffect(()=>{
    if(!beat || paused) {speak(false);return}
    showLine(beat)
    const timing=beat.word_times??[]
    const count=beat.say.trim().split(/\s+/).length
    const duration=Math.max(3.2,count*.28+.6,(timing.at(-1)?.start_s??0)+.7)
    const cues=beat.draw.slice(0,2).map((d,i)=>{
      const number=d.label?.match(/\d+(?:\.\d+)?/)?.[0]
      const words=beat.say.split(/\s+/)
      const match=words.findIndex(w=>number && w.includes(number) || (d.type==='link' && /gap|hole/i.test(w)))
      const index=d.at_word ?? (match>=0?match:i?Math.floor(count/2):0)
      return index
    })
    let active=true,raf=0,last=-2,shown=''
    function tick(t:number,audio=false) {
      let i=Math.min(count-1,Math.floor(t/.28))
      if(audio && timing.length) {
        i=0
        while(i+1<count && (timing[i+1]?.start_s??(timing.at(-1)!.start_s+(i+2-timing.length)*.28))<=t)i++
      }
      if(last!==i){highlight(i);last=i}
      const indices=cues.flatMap((cue,j)=>i>=cue?[j]:[])
      const key=indices.join(':')+';'
      if(key!==shown){shown=key;reveal(indices)}
    }
    function complete() {
      if(!active)return
      speak(false)
      highlight(-1)
      if(!live)onEnd.current()
    }
    function silent() {
      const start=performance.now()
      function loop(now:number) {
        const sec=(now-start)/1000
        tick(sec)
        if(sec<duration)raf=requestAnimationFrame(loop)
        else complete()
      }
      loop(start)
    }
    speak(false)
    setStatus('')
    tick(0)
    let loading=0
    if(!beat.audio_url || muted)silent()
    else {
      setStatus('Loading audio')
      let expired=false
      loading=window.setTimeout(()=>{
        expired=true
        speaker.pause()
        setStatus('Captions')
        silent()
      },live?900:2800)
      narration(beat.audio_url).then(async url=>{
        if(!active || expired)return
        speaker.src=url
        speaker.volume=0
        speaker.onended=complete
        await speaker.play()
        if(!active || expired)return
        clearTimeout(loading)
        setStatus('')
        speak(true)
        function follow() {
          if(!active || speaker.ended)return
          speaker.volume=Math.max(0,Math.min(1,speaker.currentTime*5,(speaker.duration-speaker.currentTime)*5||1))
          tick(speaker.currentTime,true)
          raf=requestAnimationFrame(follow)
        }
        follow()
      }).catch(e=>{
        if(!active || expired)return
        clearTimeout(loading)
        setStatus(e.name==='NotAllowedError'?'Tap for sound':'Audio unavailable')
        silent()
      })
    }
    return ()=>{active=false;clearTimeout(loading);cancelAnimationFrame(raf);speaker.onended=null;speaker.pause()}
  },[beat,live,paused,replay])
  function toggle() {
    if(status==='Tap for sound' || (muted && speaker.paused)){
      unlockCommentary()
      mute(false)
      repeat(n=>n+1)
    }else mute(!muted)
  }
  return {beat,live,muted,mute,status,word:line===beat?word:0,speaking,toggle,
    restart:()=>repeat(n=>n+1),drawings:beat && line===beat?visible.map(i=>beat.draw[i]).filter(Boolean):[]}
}
