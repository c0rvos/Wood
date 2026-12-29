import {useEffect, useRef, useState} from 'react'
import {AudioLines, Ear, Mic, Settings2, Square, Volume2} from 'lucide-react'
import {api, looksSecret, type Schema} from './assistant'
import type {Run, WorkMode} from './Agent'
import {useSaved} from './local'
import './voice.css'

export const desktop=!!document.querySelector('meta[name="wood-desktop"]')
const url='v1/voice'
type Devices={languages:string[];voices:{name:string;language:string}[]}
type Session='off'|'dictate'|'conversation'|'wake'|'awake'
type Result={state:'active'|'starting'|'heard'|'finished'|'off'|'timeout'|'error';text?:string;confidence?:number;error?:string}
type Options={
  blocked:boolean;pending:boolean;panel:string|null;draft:string;work:WorkMode;last:string;run:Run|null
  write:(text:string)=>void;notify:(text:string)=>void;close:()=>void
  choose:(mode:WorkMode)=>Promise<void>;send:(text:string,mode:WorkMode)=>Promise<void>
  cancel:(restore:boolean)=>void
}
type Voice=ReturnType<typeof useVoice>

export function readRun(run:Run) {
  const steps=run.steps.map(({call},i)=>`${i+1}. ${call.tool.replaceAll('_',' ')}. ${call.text} ${call.due}`)
  return [run.state==='draft'?'Here’s the plan.':'Here are the actions.',...steps,
    run.state==='review'?'Review and approve using the buttons on your PC.':''].join('\n')
}

function plain(text:string) {
  return text.replace(/```[\s\S]*?```/g,' Code block. ').replace(/\[([^\]]+)\]\([^)]+\)/g,'$1')
    .replace(/https?:\/\/\S+/g,'link').replace(/[*_#`~|]/g,' ').replace(/\s+/g,' ').trim().slice(0,12000)
}

export function useVoice(options:Options) {
  const [prefs,save]=useSaved('windows-voice',{language:'',voice:'',rate:0,read:false})
  const [session,setSession]=useState<Session>('off')
  const [speech,say]=useState<{text:string}>()
  const [ready,mark]=useState(false)
  const [error,fail]=useState('')
  const [heard,showHeard]=useState('')
  const [cycle,rearm]=useState(0)
  const latest=useRef(options)
  latest.current=options
  const isChat=session==='conversation'||session==='awake'
  const action:Schema['VoiceAction']['action']|null=!desktop?null:
    speech?'speak':session==='off'||options.panel?null:
    options.pending?(isChat?'interrupt':null):options.blocked?null:
    session==='dictate'?'dictate':session==='wake'?'wake':'listen'
  const barge=!!speech&&isChat
  const current=useRef({session,action})
  current.current={session,action}
  const running=session!=='off'||!!speech
  function stop() {
    setSession('off');say(undefined);showHeard('');mark(false)
  }
  function interrupt(resume=false) {
    const state=current.current
    if(latest.current.pending&&state.action==='interrupt')latest.current.cancel(!resume)
    say(undefined)
    if(resume){setSession(state.session==='conversation'?'conversation':'awake');rearm(n=>n+1)}
    else stop()
  }
  function stopResponse() {
    const state=current.current
    if(latest.current.pending&&state.action==='interrupt')latest.current.cancel(true)
    say(undefined)
    // Cancelling a response is not the same as ending the voice session.
    // Wake mode has completed its one turn; conversation mode can listen again.
    if(state.session==='awake')setSession('wake')
    else if(state.session==='conversation')rearm(n=>n+1)
    else stop()
  }
  function speak(text:string) {
    if(!desktop)return
    if(!text||!plain(text))return fault('There is nothing to read yet.')
    if(looksSecret(text))return fault('Possible credentials detected. Reading paused.')
    fail('');say({text:plain(text)})
  }
  function reply(text:string) {
    const s=current.current.session
    if(s==='conversation'||s==='awake'||prefs.read)speak(text)
  }
  function start(mode:Session) {
    fail('');say(undefined);showHeard('');setSession(mode);latest.current.close()
  }
  function fault(message:string) {
    stop();fail(message);latest.current.notify(message)
  }
  function finish(){
    say(undefined)
    if(current.current.session==='awake')setSession('wake')
  }
  async function handle(event:Result) {
    const o=latest.current
    const {session:flow,action:kind}=current.current
    if(event.state==='finished'){finish();return}
    if(event.state==='timeout'){
      if(flow==='awake')setSession('wake')
      else stop()
      o.notify('No speech detected. Listening paused.');return
    }
    if(event.state!=='heard'||!event.text){
      fault(event.error==='output'?'Check your Windows voice and audio output.':
        'Voice stopped. Check Windows microphone access, input device and speech language.');return
    }
    const text=event.text.trim()
    const command=text.toLowerCase().replace(/[.,!?]/g,'').trim()
    if(kind==='dictate'){
      stop();o.write((o.draft+' '+text).trim().slice(0,8000));return
    }
    if(command==='end conversation'||command==='stop listening'){interrupt();return}
    if(command==='stop response'){stopResponse();return}
    if(command==='stop speaking'){if(kind==='speak')finish();return}
    if(kind==='wake'||kind==='interrupt'||kind==='speak'||command==='hey wood'){
      if(command==='hey wood'){interrupt(true);showHeard('Hey WOOD')}
      else if(kind==='speak')finish()
      else interrupt()
      return
    }
    if(looksSecret(text)){fault('Possible credential heard. Voice stopped without sending.');return}
    if(o.panel||o.blocked||o.pending){stop();return}
    if(o.draft.trim()||(event.confidence??0)<.5){
      stop();o.write((o.draft+' '+text).trim().slice(0,8000))
      o.notify('Review the transcript in your draft before sending.');return
    }
    showHeard(text.slice(0,100))
    const mode=command.match(/^(?:switch to |go to |enter )?(talk|plan|build) mode$/)
    if(mode){
      await o.choose(mode[1] as WorkMode)
      if(current.current.session===flow)speak(`${mode[1]} mode.`)
      return
    }
    if(/^(?:read my plan|repeat that|read last reply)$/.test(command)){
      speak(o.work!=='talk'&&o.run?readRun(o.run):o.last||'Nothing to read yet.');return
    }
    if(/^(?:approve|reject|confirm|execute|run (?:it|all)|yes|allow once)\b/.test(command)){
      speak('Use the buttons on your PC to review actions.');return
    }
    const request=text.match(/^(?:switch to )?(talk|plan|build) mode[.,: ]+(.+)$/i)
    const work=request?request[1].toLowerCase() as WorkMode:o.work
    await o.send(request?.[2]??text,work)
    if(current.current.action==='listen')rearm(n=>n+1)
  }
  const onResult=useRef(handle)
  onResult.current=handle
  // Issue jobs in order; old completions and stop requests cannot affect newer jobs.
  const queue=useRef(Promise.resolve())
  useEffect(()=>{
    mark(false)
    if(!action)return
    const id=crypto.randomUUID()
    let active=true
    let timer:number|undefined
    async function call(kind:string){
      if(!active)return
      try {
        const result=await api<Result>(url,kind==='poll'?{action:'poll',id}:{
          action,id,language:prefs.language,voice:prefs.voice,rate:prefs.rate,text:speech?.text??'',barge
        },AbortSignal.timeout(5500))
        if(!active)return
        if(result.state==='active'||result.state==='starting'){
          mark(result.state==='active')
          timer=window.setTimeout(()=>void call('poll'),action==='wake'?450:170)
        }else await onResult.current(result)
      } catch(e){if(active)fault((e as Error).message)}
    }
    queue.current=queue.current.then(()=>call(action))
    return ()=>{
      active=false;clearTimeout(timer)
      queue.current=queue.current.then(async()=>{try{await api(url,{action:'stop',id},AbortSignal.timeout(3000))}catch{/* Heartbeat also expires. */}})
    }
  },[action,speech,prefs.language,prefs.voice,prefs.rate,barge,cycle])
  useEffect(()=>{
    if(!running)return
    const escape=(e:KeyboardEvent)=>{if(e.key==='Escape')interrupt()}
    window.addEventListener('keydown',escape)
    return ()=>window.removeEventListener('keydown',escape)
  },[running])
  useEffect(()=>{
    if(options.panel&&options.panel!=='voice')stop()
  },[options.panel])
  const status=!action?'Voice paused':!ready?'Getting ready…':
    action==='wake'?'Say “Hey WOOD”':action==='speak'?'Speaking':action==='interrupt'?'Thinking · Say “Stop response”':
    action==='dictate'?'Dictating to draft':'Listening · '+options.work
  return {running,session,action,status,heard,prefs,save,ready,error,stop,interrupt,start,speak,reply}
}

export function VoiceStrip({voice,open}:{voice:Voice;open:()=>void}){
  if(!voice.running)return null
  return <div className="voice-strip">
    <div className="voice-bars" data-live={voice.ready} aria-hidden="true">{[0,1,2,3,4].map(i=><i key={i}/>)}</div>
    <div className="grow"><strong role="status">{voice.status}</strong>
      {voice.heard&&<small>{voice.heard}</small>}</div>
    {(voice.action==='speak'||voice.action==='interrupt')&&voice.session!=='off'&&
      <button type="button" className="pill" onClick={()=>voice.interrupt(true)}>Interrupt</button>}
    <button type="button" className="icon" aria-label="Voice settings" onClick={open}><Settings2/></button>
    <button type="button" className="icon" title="Stop voice · Esc" aria-label="Stop voice" onClick={()=>voice.interrupt()}><Square fill="currentColor"/></button>
  </div>
}

export function VoicePanel({voice,blocked,hasDraft}:{voice:Voice;blocked:boolean;hasDraft:boolean}) {
  const [devices,set]=useState<Devices>()
  const [error,fail]=useState('')
  useEffect(()=>{api<Devices>(url).then(set).catch(e=>fail(e.message))},[])
  const p=voice.prefs
  const update=(changes:Partial<typeof p>)=>voice.save({...p,...changes})
  const disabled=blocked||!devices?.languages.length
  return <div className="preferences voice-panel">
    <div className="settings-body">
      <div className="voice-wood"><img src="/wood.png" alt="" width="40" height="40"/>
        <div><strong>{voice.running?voice.status:'Windows voice'}</strong>
          <small>Speech recognition and playback run on this PC.</small></div></div>
      {(error||voice.error)&&<p role="alert">{error||voice.error}</p>}
      {voice.running&&<button className="wide" onClick={()=>voice.interrupt()}><Square/>Stop voice</button>}
      <div className="pair">
        <label>Recognition language<select value={p.language} onChange={e=>update({language:e.target.value})}>
          <option value="">Default {devices?.languages[0]}</option>
          {devices?.languages.map(l=><option key={l}>{l}</option>)}</select></label>
        <label>Speaking voice<select value={p.voice} onChange={e=>update({voice:e.target.value})}>
          <option value="">Windows default</option>
          {devices?.voices.map(v=><option key={v.name} value={v.name}>{v.name.replace('Microsoft ','')} · {v.language}</option>)}</select></label>
      </div>
      <div className="voice-rate">
        <label className="grow">Speed <output>{p.rate===0?'Normal':p.rate}</output>
          <input type="range" min="-5" max="5" step="1" value={p.rate} onChange={e=>update({rate:+e.target.value})}/></label>
        <button className="pill" disabled={!devices?.voices.length} onClick={()=>voice.action==='speak'?voice.stop():voice.speak('Hi, I’m Wood. What’s on your mind?')}>
          <Volume2/>{voice.action==='speak'?'Stop':'Preview'}</button>
      </div>
      <label className="switch-row">Read typed replies aloud<input type="checkbox" role="switch" checked={p.read} onChange={e=>update({read:e.target.checked})}/></label>
      <button className="option" disabled={disabled} onClick={()=>voice.start('dictate')}><Mic/>
        <span>Dictate once<small>Add one phrase to the draft for review.</small></span></button>
      <p>Conversation and wake mode send recognized phrases using your current model and history settings. Build actions still need a click.</p>
      <button className="wide accent" disabled={disabled||hasDraft} onClick={()=>voice.start('conversation')}><AudioLines/>Start voice conversation</button>
      <button className="wide" disabled={disabled||hasDraft} onClick={()=>voice.start('wake')}><Ear/>Listen for “Hey WOOD”</button>
      {hasDraft&&<small>Send or clear your draft to start hands-free voice.</small>}
      {devices&&!devices.languages.length&&<p role="alert">Install a Windows speech language and restart WOOD.</p>}
      <small>Wake mode listens until stopped. Say “Hey WOOD”, pause, then speak after the Listening indicator appears. It returns to standby after one reply.</small>
      <details><summary>Voice commands · Talk, Plan and Build</summary>
        <p>“Switch to plan mode” · “Build mode, add task buy tea” · “Talk mode, show my day” · “Read my plan” · “Read last reply”</p>
        <p>Say “Hey WOOD” during a voice response to interrupt and ask again. “Stop speaking” silences playback. “End conversation” or Esc turns voice off. Use an English recognizer for commands.</p>
      </details>
    </div>
  </div>
}
