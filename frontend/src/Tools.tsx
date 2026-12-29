import { lazy, Suspense, useState } from 'react'
import { Braces, Copy, FileText, GraduationCap, Languages, Lightbulb, Monitor, PenLine, Check, Volume2, ListChecks, ChartColumn, Scale, ShieldCheck, Map, Calculator } from 'lucide-react'
import { api, apps, cloudApp, modes, type AppName, type Mode, type Schema } from './assistant'
import type { LiveAnswer } from './chat'
import { Workflow } from 'lucide-react'
import { shortcuts } from './Panels'
import { Pixel, type Shortcut } from './Pixels'
import type { Turn } from './local'
import {SaveAnswer} from './Creation'
import {fileJob} from './jobs'
import {android} from './android'

const MarkdownAnswer=lazy(()=>import('./MarkdownAnswer'))

const prompts = [
  { icon:PenLine, title:'Write & edit', text:'Help me write or improve the following. Keep my voice and make it clear:\n\n' },
  { icon:Braces, title:'Code & debug', text:'Help me solve this coding problem. Explain the cause and show a working solution:\n\n' },
  { icon:FileText, title:'Summarize', text:'Summarize this text, highlight the key decisions and list any open questions:\n\n' },
  { icon:Languages, title:'Translate', text:'Translate the following text, preserving the tone. Target language: ' },
  { icon:GraduationCap, title:'Tutor me', text:'Teach me this topic step by step. Start with an example and ask me a practice question: ' },
  { icon:Lightbulb, title:'Brainstorm', text:'Brainstorm five different approaches to this challenge and compare the trade-offs: ' },
  { icon:ListChecks, title:'Meeting notes', text:'Extract decisions and action items from this transcript:\n\n' },
  { icon:Scale, title:'Decision matrix', text:'Compare these choices against my constraints and recommend one:\n\n' },
  { icon:ChartColumn, title:'Analyze data', text:'Check the metrics and explain trends in these numbers:\n\n' },
  { icon:ShieldCheck, title:'Fact check', text:'Fact check these claims and explain how to verify them:\n\n' },
  { icon:Map, title:'Project plan', text:'Make a project plan with milestones for: ' },
  { icon:Calculator, title:'Quick statistics', text:'Statistics: ' },
]

const offlineSkills=[
  {name:'Calculator',prefix:'Calculate ',example:'18 * 24 or 15% of 80'},
  {name:'Unit conversion',prefix:'Convert ',example:'10 km to mi, 5 lb to kg or 3 hours to minutes'},
  {name:'Days between dates',prefix:'Days between ',example:'2027-01-01 and 2027-03-15'},
  {name:'Days until',prefix:'Days until ',example:'2027-12-31'},
  {name:'Statistics',prefix:'Statistics: ',example:'12, 7, 14, 21'},
  {name:'Word count & reading time',prefix:'Word count: ',example:'Paste the text to measure'},
  {name:'Key excerpts',prefix:'Summary: ',example:'Paste at least 80 characters'},
]

export function OfflineTools(){
  const [index,select]=useState(0)
  const [text,write]=useState('')
  const [answer,setAnswer]=useState('')
  const [busy,wait]=useState(false)
  const skill=offlineSkills[index]
  return <details className="offline-tools">
    <summary><Calculator size={17}/>Offline tools</summary>
    <small>Runs on this PC without a model or chat history.</small>
    <form onSubmit={async e=>{
      e.preventDefault()
      if(!text.trim()||busy)return
      wait(true);setAnswer('')
      try{
        const result=await api<{answer:string|null}>('v1/assistant/offline',{message:skill.prefix+text.trim()})
        setAnswer(result.answer??`Check the input. Example: ${skill.example}.`)
      }catch(e){setAnswer((e as Error).message)}
      finally{wait(false)}
    }}>
      <select aria-label="Offline tool" value={index} disabled={busy} onChange={e=>{select(+e.target.value);write('');setAnswer('')}}>
        {offlineSkills.map((s,i)=><option value={i} key={s.name}>{s.name}</option>)}
      </select>
      <textarea rows={3} aria-label="Tool input" maxLength={8000-skill.prefix.length} disabled={busy} placeholder={skill.example}
        value={text} onChange={e=>{write(e.target.value);setAnswer('')}}/>
      <button disabled={busy||!text.trim()} className="pill accent">{busy?'Running…':'Run tool'}</button>
    </form>
    {answer&&<><output>{answer}</output><CopyButton text={answer}/></>}
  </details>
}

export function Tools({builtIn,allowApps,launch,insert,open,models,unread,local}:{
  builtIn:boolean;allowApps:boolean;launch:(app:AppName)=>void;insert:(text:string)=>void
  open:(id:Shortcut|'computer'|'workflows')=>void;models:()=>void;unread:number;local:boolean
}) {
  return <>
    {local&&<OfflineTools/>}
    <div className="setting-label">Skills · automatic in Talk</div>
    {builtIn && <p>For AI replies, <button className="inline" onClick={models}>connect a model</button>. Pick a prompt to add it to your draft.</p>}
    <div className="tool-grid">{prompts.map(({icon:Icon,title,text})=>
      <button key={title} onClick={()=>insert(text)}><Icon/>{title}</button>)}</div>
    <div className="setting-label">Personal tools</div>
    <div className="tool-grid">{(Object.keys(shortcuts) as Shortcut[]).map(id=>
      <button key={id} onClick={()=>open(id)}><Pixel id={id}/>{shortcuts[id]}</button>)}</div>
    <button className="wide left computer-link" onClick={()=>open('workflows')}>
      <Workflow/><span>Workflows{unread?` · ${unread} new`:''}<small>Routines, specialists, recall and plugins</small></span>
    </button>
    {android&&<button className="wide left computer-link" onClick={()=>android?.scratchpad()}>
      <Monitor/><span>Code Lab<small>Android editor and syntax checks</small></span>
    </button>}
    {!cloudApp&&!android&&<button className="wide left computer-link" onClick={()=>open('computer')}>
      <Monitor/><span>Computer control<small>Desktop, screen, files, browser and remote</small></span>
    </button>}
    {allowApps && <>
      <div className="setting-label">Open on this PC</div>
      <div className="app-list">{(Object.keys(apps) as AppName[]).map(app=>
        <button className="pill" key={app} onClick={()=>launch(app)}>{apps[app]}</button>)}</div>
    </>}
  </>
}

function CopyButton({text}:{text:string}) {
  const [state,change] = useState('Copy')
  return <button className="copy" onClick={async()=>{
    try { await navigator.clipboard.writeText(text); change('Copied') }
    catch { change('Copy unavailable') }
    setTimeout(()=>change('Copy'),1800)
  }}>{state==='Copied'?<Check size={14}/>:<Copy size={14}/>}{state}</button>
}

export function Answer({turn,speak,teach,again,openCode}:{turn:Turn;speak?:(text:string)=>void;teach?:()=>void;again?:()=>void;openCode?:(text:string,filename:string)=>void}) {
  const plain=<div className="plain">{turn.answer}</div>
  const kind=fileJob(turn.label)
  return <div className="reply"><img src="/wood.png" alt="WOOD"/>
    <div className="answer">
      {turn.provider && turn.provider!=='local' ?
        <Suspense fallback={plain}><MarkdownAnswer text={turn.answer} openCode={openCode}/></Suspense> : plain}
      {kind&&<SaveAnswer text={turn.answer} kind={kind}/>}
      <div className="answer-actions"><CopyButton text={turn.answer}/>
        <SaveAnswer text={turn.answer}/>
        {again&&<button className="copy" onClick={again}>Try again</button>}
        {speak&&<button className="copy" onClick={()=>speak(turn.provider==='web'?turn.answer.split('\n\n**Web sources**')[0]:turn.answer)}><Volume2 size={15}/>Read aloud</button>}
        {teach&&<button className="copy" onClick={teach}>Teach WOOD</button>}
        {turn.label}</div>
    </div>
  </div>
}

export function ComparisonCards({live,saved,speak,teach}:{
  live?:LiveAnswer[];saved?:Schema['Exchange'][];speak?:(text:string)=>void
  teach?:(example:{question:string;answer:string})=>void
}) {
  const [focus,setFocus]=useState<number>()
  const rows=live??saved!.map(t=>({provider:t.provider as Mode,model:t.label,answer:t.answer,done:true,error:undefined}))
  return <div className="comparison-cards" data-expanded={focus!==undefined}>
    {rows.map((row,i)=>{
      if(focus!==undefined&&focus!==i)return null
      const turn=saved?.[i]
      return <article key={i}>
        <button type="button" className="comparison-heading" aria-expanded={focus===i} onClick={()=>setFocus(focus===i?undefined:i)}>
          <span>{modes[row.provider]??row.provider}<strong>{row.model}</strong></span>
          <small>{focus===i?'Show all':row.error?'Failed':!row.done?'Working…':'Expand'}</small>
        </button>
        {turn?<Answer turn={{...turn,label:undefined}} speak={speak}
          teach={teach?()=>teach({question:turn.question,answer:turn.answer}):undefined}/>:
          <div className="live-text">{row.error||row.answer||'Thinking…'}</div>}
      </article>
    })}
  </div>
}
