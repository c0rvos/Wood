import {useEffect} from 'react'
import {BookOpen, CalendarDays, ChevronRight, History, MessageSquare, Monitor, Plus,
  Settings, SquareTerminal, Workflow} from 'lucide-react'
import type {Panel} from './Panels'
import type {Schema} from './assistant'

const destinations=[
  ['calendar','Calendar',CalendarDays],
  ['knowledge','Knowledge',BookOpen],
  ['workflows','AI automation',Workflow],
  ['developer','Code Lab',SquareTerminal],
  ['computer','Computer control',Monitor],
] as const

type Props={
  chats:Schema['Summary'][]; current:string; busy:boolean; unread:number
  open:(panel:Panel)=>void; load:(id?:string)=>void; history:()=>void
}

export function Sidebar({chats,current,busy,unread,open,load,history}:Props){
  useEffect(()=>{
    function handle(e:KeyboardEvent){
      if(!e.ctrlKey||e.altKey||e.shiftKey||e.repeat||document.querySelector('dialog'))return
      if(e.code==='KeyK'||e.code==='KeyN'){
        e.preventDefault()
        if(!busy) e.code==='KeyK'?history():load()
      }
    }
    window.addEventListener('keydown',handle)
    return ()=>window.removeEventListener('keydown',handle)
  },[busy,load,history])
  return <aside className="desk-side" aria-label="Workspace">
    <div className="desk-brand"><img src="/wood.png" alt="" width="32" height="32"/><span>WOOD</span></div>
    <button className="desk-new" aria-label="New chat" title="New chat · Ctrl+N" disabled={busy}
      onClick={()=>load()}><Plus/><span>New chat</span><kbd>Ctrl N</kbd></button>
    <button onClick={history} disabled={busy} title="Chat history · Ctrl+K" aria-label="Chat history">
      <History/><span>Chat history</span><kbd>Ctrl K</kbd>
    </button>
    <div className="desk-section">Workspace</div>
    {destinations.map(([id,label,Icon])=>
      <button key={id} title={label} aria-label={label} onClick={()=>open(id)}>
        <Icon/><span>{label}</span>{id==='workflows'&&unread>0&&<b>{unread}</b>}
      </button>)}
    <div className="desk-recent">
      <button className="desk-section" onClick={history} disabled={busy}>Recent chats<ChevronRight/></button>
      {chats.length===0?<p>Your chats will appear here.</p>:chats.slice(0,12).map(c=>
        <button key={c.id} title={c.title} aria-current={c.id===current} disabled={busy}
          onClick={()=>load(c.id)}><MessageSquare/><span>{c.title}</span></button>)}
    </div>
    <button className="desk-settings" title="Settings" aria-label="Settings" onClick={()=>open('settings')}>
      <Settings/><span>Settings</span>
    </button>
  </aside>
}
