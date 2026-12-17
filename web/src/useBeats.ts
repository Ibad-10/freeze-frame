import { useEffect, useState } from 'react'
import { narration } from './api'
import type { Beat } from './api'

// Reuse the exact media element that the fan starts. Mobile browsers can
// otherwise require a new touch before playing each successive line.
const speaker=new Audio()
export function unlockCommentary() {
  speaker.src='data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQIAAACAgA=='
  void speaker.play().catch(()=>{})
}

export function useBeats(beat:Beat|undefined,paused:boolean,advance:()=>void) {
  const [muted,mute]=useState(false)
  const [word,highlight]=useState(0)
  const [line,showLine]=useState<Beat>()
  const [speaking,speak]=useState(false)
  const [status,setStatus]=useState('')
  const [replay,repeat]=useState(0)
  const [visible,reveal]=useState<number[]>([])
  useEffect(()=>{speaker.muted=muted},[muted])
  useEffect(()=>{
    if(!beat || paused) {speak(false);return}
    showLine(beat)
    const timing=beat.word_times??[]
    const count=beat.say.trim().split(/\s+/).length
    const duration=Math.max(3.2,count*.28+.6,(timing.at(-1)?.start_s??0)+.7)
    const cues=beat.draw.slice(0,2).map((d,i)=>{
      const number=d.label?.match(/\d+(?:\.\d+)?/)?.[0]
      const match=number?timing.findIndex(w=>w.word.includes(number)):-1
      const index=d.at_word ?? (match>=0?match:i?Math.floor(count/2):0)
      return timing[index]?.start_s??index*.28
    })
    let active=true,raf=0,last=-2,shown=''
    function tick(t:number) {
      let i=Math.min(count-1,Math.floor(t/.28))
      if(timing.length) {
        i=-1
        while(i+1<timing.length && timing[i+1].start_s<=t)i++
      }
      if(last!==i){highlight(i);last=i}
      const indices=cues.flatMap((cue,j)=>t>=cue?[j]:[])
      const key=indices.join(':')+';'
      if(key!==shown){shown=key;reveal(indices)}
    }
    function complete() {
      if(!active)return
      speak(false)
      highlight(-1)
      advance()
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
    if(!beat.audio_url || muted)silent()
    else {
      setStatus('Loading audio')
      narration(beat.audio_url).then(async url=>{
        if(!active)return
        speaker.src=url
        speaker.onended=complete
        await speaker.play()
        if(!active)return
        setStatus('')
        speak(true)
        function follow() {
          if(!active || speaker.ended)return
          tick(speaker.currentTime)
          raf=requestAnimationFrame(follow)
        }
        follow()
      }).catch(e=>{
        if(!active)return
        setStatus(e.name==='NotAllowedError'?'Tap for sound':'Audio unavailable')
        silent()
      })
    }
    return ()=>{active=false;cancelAnimationFrame(raf);speaker.onended=null;speaker.pause()}
  },[beat,paused,replay])
  function toggle() {
    if(status==='Tap for sound' || (muted && speaker.paused)){
      unlockCommentary()
      mute(false)
      repeat(n=>n+1)
    }else mute(!muted)
  }
  return {muted,mute,status,word:line===beat?word:0,speaking,toggle,audio:speaking?speaker:null,
    restart:()=>repeat(n=>n+1),drawings:beat?visible.map(i=>beat.draw[i]).filter(Boolean):[]}
}
