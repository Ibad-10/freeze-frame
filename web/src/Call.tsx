import { useEffect, useRef, useState } from 'react'
import { ConversationProvider, useConversation } from '@elevenlabs/react'
import { Phone, PhoneOff, X } from 'lucide-react'
import { saved } from './api'
import { GpuOff } from './GpuOff'

type Props={t:number;player:string;close:()=>void}
export default function Call(props:Props) {
  return <ConversationProvider><Session {...props}/></ConversationProvider>
}

function Session({t,player,close}:Props) {
  const ref=useRef<HTMLDialogElement>(null)
  const [captions,append]=useState<{who:string;text:string}[]>([])
  const [busy,query]=useState(false)
  const [error,fail]=useState(false)
  const call=useConversation({
    onAgentToolRequest:()=>query(true),onAgentToolResponse:()=>query(false),
    onError:()=>fail(true),
    onMessage:({message,role})=>append(prev=>[...prev,{who:role==='user'?'You':'Gaffer',text:message}])
  })
  useEffect(()=>{
    const dialog=ref.current!
    dialog.showModal()
    return ()=>dialog.close()
  },[])
  const connected=call.status==='connected'
  const idle=call.status==='disconnected'
  function hangup(){call.endSession();close()}
  function dial(){
    fail(false)
    call.startSession({agentId:'agent_5901ma2eadase39vebx24nt09wtk',connectionType:'websocket',
      dynamicVariables:{t,player_name:player,selected_player:player}})
  }
  return <dialog ref={ref} aria-label="Call the Gaffer" onCancel={hangup}><article>
    <div className="row eyebrow">ElevenLabs<button aria-label="Close call" onClick={hangup}><X/></button></div>
    <h2>Call the Gaffer</h2>
    {saved?<GpuOff>The Gaffer cannot take calls while the live server is switched off.</GpuOff>:<>{idle?<p>Start a voice call using your microphone. The Gaffer receives the match clock and selected player.</p>:
      <div className={`row ${connected?'speaking':''}`}>
        {busy?'Checking ClickHouse…':connected?call.isSpeaking?'Gaffer speaking':'Listening':call.status}
        <span className="wave">{Array.from({length:12},(_,i)=><i key={i}/>)}</span>
      </div>}
    {error && <p role="alert">Call unavailable. Check your microphone and connection, or use Ask.</p>}
    <button className="primary rounded-lg px-5" onClick={idle?dial:hangup}>{idle?<><Phone size={18}/>Start call</>:<><PhoneOff size={18}/>End call</>}</button></>}
    <div aria-live="polite">{captions.map((c,i)=><p key={i}><strong>{c.who}</strong> · {c.text}</p>)}</div>
  </article></dialog>
}
