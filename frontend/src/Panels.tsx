import { useEffect, useRef, useState, type ReactNode } from 'react'
import { CalendarPlus, Check, Circle, CircleCheck, Pencil, Pin, Plus, Trash2, X } from 'lucide-react'
import { addItem, localDate, type Item } from './local'
import type { useLibrary } from './library'
import { api, looksSecret } from './assistant'
import { Pixel, type Shortcut } from './Pixels'
import { TodayAgenda } from './Personal'
import { usePhoneRefresh } from './Mobile'

export const shortcuts = { today: 'My day', tasks: 'Tasks', memory: 'Memory', focus: 'Focus timer' }
export const titles = { ...shortcuts, mobile:'Phone sync', wood:'WOOD Local', workflows:'Workflows', developer:'Developer workspace', computer:'Computer control', calendar:'Calendar', notifications:'Notifications', knowledge:'Personal knowledge', settings: 'Settings', history: 'Chat history', runs:'Agent runs', scene: 'Choose a scene', mode: 'Settings', voice: 'Voice controls', tools:'Assistant tools', launch:'Open Windows app?' }
export type Panel = keyof typeof titles

export function Dialog({ panel, close, children }: { panel: Panel; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  function dismiss(){
    if(!ref.current?.querySelector('[data-unsaved=true]')||confirm('Discard unsaved changes?'))close()
  }
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} data-panel={panel} aria-labelledby="panel-title" onCancel={e=>{e.preventDefault();dismiss()}}
    onClick={e => { if(e.target === e.currentTarget) dismiss() }}>
    <section>
      <div className="panel-head">
        {panel in shortcuts && <Pixel id={panel as Shortcut}/>}
        {panel==='developer'?<>
          <img width="42" alt="" src="/doctor.png"/>
          <h2 id="panel-title">WOOD <span>Code Lab</span></h2>
          <button className="lab-exit" onClick={dismiss}>← Talk</button>
        </>:<>
          <h2 id="panel-title">{panel==='workflows'?'Automation':titles[panel]}</h2>
          <button className="icon" onClick={dismiss} aria-label="Close"><X/></button>
        </>}
      </div>
      {children}
    </section>
  </dialog>
}

type MemoryState = {learning:boolean;items:{id:string;text:string;learned:number;pinned:number}[]}

export function MemoryPanel({knowledge,wood}:{knowledge:()=>void;wood?:()=>void}) {
  const [data,setData]=useState<MemoryState>()
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const [legacy,setLegacy]=useState<Item[]>(()=>{
    try {return JSON.parse(localStorage.getItem('wood:memory')??'[]')??[]}catch{return []}
  })
  async function change(method:string,body?:object,id='') {
    setBusy(true);setError('')
    try {
      setData(await api<MemoryState>('v1/memories'+(id?'/'+id:''),body,undefined,method))
      return true
    } catch(e) {setError((e as Error).message);return false}
    finally {setBusy(false)}
  }
  useEffect(()=>{void change('GET')},[])
  usePhoneRefresh(()=>!busy&&change('GET'))
  async function migrate() {
    if(!confirm('Move browser notes to WOOD’s local database? This removes the old browser copy after import.'))return
    for(const note of [...legacy].reverse())if(!await change('POST',{text:note.text}))return
    localStorage.removeItem('wood:memory');setLegacy([])
  }
  return <>
    <p>WOOD keeps your notes here. Edit or delete any detail. Chat history is separate.</p>
    {wood&&<button className="wide left computer-link" onClick={wood}>
      <img src="/wood.png" width="32" alt=""/><span>WOOD Local<small>Review learned answers, correct them or teach a reply</small></span>
    </button>}
    <button className="inline" onClick={knowledge}>Open personal knowledge</button>
    {error&&<p role="alert">{error}</p>}
    {data&&<>
      <label className="switch-row">Learn from my messages
        <input type="checkbox" role="switch" disabled={busy} checked={data.learning}
          onChange={e=>void change('PATCH',{learning:e.target.checked})}/>
      </label>
      <p>{data.learning?(wood?'WOOD learns personal details and saves eligible API and Ollama answers as local examples.':'WOOD picks up simple details like “I love hiking”.'):'Learning paused. Use “Remember: …” to save a note.'} Sharing personal facts is controlled in Advanced settings.</p>
      <small>Pin a fact to prioritize it in relevant recall and protect it from automatic corrections.</small>
      {!!legacy.length&&<button className="wide" disabled={busy} onClick={migrate}>Import {legacy.length} browser memories</button>}
      <List kind="memory" items={data.items.map(i=>({...i,due:'',done:false}))}
        notes={{busy,learned:new Set(data.items.filter(i=>i.learned).map(i=>i.id)),
          pinned:new Set(data.items.filter(i=>i.pinned).map(i=>i.id)),pin:(id,pinned)=>change('PATCH',{pinned},id),
          save:(text,id)=>change('POST',{text,id:id||undefined}),remove:id=>change('DELETE',undefined,id)}}/>
    </>}
  </>
}

export function TaskPanel({kind,openTasks,schedule}:{kind:'today'|'tasks';openTasks:()=>void;schedule:(item?:Item)=>void}) {
  const [items,setItems]=useState<Item[]>([])
  const [busy,setBusy]=useState(true)
  const [error,fail]=useState('')
  const [legacy,setLegacy]=useState<Item[]>(()=>{
    try {return JSON.parse(localStorage.getItem('wood:tasks')??'[]')??[]}catch{return []}
  })
  async function change(method:string,body?:object,id='') {
    setBusy(true);fail('')
    try {
      setItems(await api<Item[]>('v1/tasks'+(id?'/'+id:''),body,undefined,method))
      if(method!=='GET')window.dispatchEvent(new Event('wood-reminders'))
      return true
    } catch(e) {fail((e as Error).message);return false}
    finally {setBusy(false)}
  }
  useEffect(()=>{void change('GET')},[])
  usePhoneRefresh(()=>!busy&&change('GET'))
  return <>
    {!!legacy.length&&<button className="wide" disabled={busy} onClick={async()=>{
      if(await change('POST',{items:legacy,importing:true})) {
        localStorage.removeItem('wood:tasks');setLegacy([])
      }
    }}>Move {legacy.length} browser tasks to this PC</button>}
    {error&&<p role="alert">{error}</p>}
    {kind==='today'&&<TodayAgenda open={()=>schedule()}/>}
    <List kind={kind} items={items} openTasks={openTasks} schedule={schedule} tasks={{
      busy,save:item=>change('POST',{items:[item]}),remove:id=>change('DELETE',undefined,id)
    }}/>
  </>
}

type ListProps = {
  kind: 'today' | 'tasks' | 'memory'
  items: Item[]
  tasks?: {busy:boolean;save:(item:Item)=>Promise<boolean>;remove:(id:string)=>Promise<boolean>}
  openTasks?: () => void
  schedule?: (item:Item)=>void
  notes?: {busy:boolean;learned:Set<string>;pinned:Set<string>;pin:(id:string,pinned:boolean)=>Promise<boolean>;save:(text:string,id:string)=>Promise<boolean>;remove:(id:string)=>Promise<boolean>}
}

function List({ kind, items, tasks, openTasks, notes, schedule }: ListProps) {
  const [text, setText] = useState('')
  const [due, setDue] = useState('')
  const [time,setTime]=useState('')
  const [query, setQuery] = useState('')
  const [edit, setEdit] = useState('')
  const [priority,setPriority]=useState<Item['priority']>('normal')
  const [filter,setFilter]=useState('All')
  const field = useRef<HTMLInputElement>(null)
  const memory = kind === 'memory'
  const today = kind === 'today'
  const overdue=(item:Item)=>!item.done&&!!item.due&&item.due<localDate()
  const visible = items.filter(item => (!today || item.due === localDate()) && item.text.toLowerCase().includes(query.toLowerCase())
    && (filter==='All'||(filter==='Open'&&!item.done)||(filter==='Done'&&item.done)||(filter==='Overdue'&&overdue(item))))
  const placeholder = memory ? 'Something to remember' : today ? 'Add a task for today' : 'New task'
  function clear() { setEdit(''); setText(''); setDue('');setTime('');setPriority('normal') }
  return <>
    {today && <p>{new Date().toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric'})} · {visible.filter(i=>!i.done).length} remaining</p>}
    <form className="entry" onSubmit={async e=>{
      e.preventDefault()
      if (!text.trim()) return
      if(looksSecret(text)) { field.current?.setCustomValidity('Remove credentials before saving.'); field.current?.reportValidity(); return }
      const next = addItem(text.trim(), today ? localDate() : due)
      if(notes && (notes.busy||!await notes.save(next.text,edit)))return
      const existing=items.find(i=>i.id===edit)
      if(tasks && (tasks.busy||!await tasks.save({...next,id:existing?.id??next.id,done:existing?.done??false,priority,remind_time:time})))return
      clear()
      setFilter('All')
      setQuery('')
      field.current?.focus()
    }}>
      <input ref={field} aria-label={placeholder} value={text} onChange={e=>{e.target.setCustomValidity('');setText(e.target.value)}} placeholder={placeholder} maxLength={500} required/>
      {kind === 'tasks' && <input aria-label="Due date" type="date" value={due} onChange={e=>setDue(e.target.value)}/>}
      {!memory&&<input aria-label="Reminder time" type="time" value={time} onChange={e=>setTime(e.target.value)}/>}
      {!memory&&<select aria-label="Task priority" value={priority} onChange={e=>setPriority(e.target.value as Item['priority'])}>
        <option value="high">High</option><option value="normal">Normal</option><option value="low">Low</option>
      </select>}
      {edit && <button type="button" className="icon" aria-label="Cancel editing" onClick={clear}><X/></button>}
      <button className="accent icon" aria-label={edit?'Save':'Add'}>{edit?<Check/>:<Plus/>}</button>
    </form>
    {!memory&&<small>Reminder: {time?`${time} on ${due||'today'}`:'9 AM on the due date, or in one hour for undated tasks or if this morning has passed'} (PC time).</small>}
    {memory && items.length>0 && <input placeholder="Search memories" aria-label="Search memories" value={query} onChange={e=>setQuery(e.target.value)}/>}
    {kind==='tasks'&&items.length>0&&<div className="task-controls">
      {['All','Open','Overdue','Done'].map(f=><button className="pill" aria-pressed={filter===f} key={f} onClick={()=>setFilter(f)}>{f}</button>)}
      <input placeholder="Search tasks" aria-label="Search tasks" value={query} onChange={e=>setQuery(e.target.value)}/>
    </div>}
    {!visible.length && <p className="empty">{query||filter!=='All' ? 'No matches.' : memory ? 'No memories saved yet.' : today ? 'No tasks due today.' : 'No tasks yet.'}</p>}
    {visible.map(item => <div className="row" key={item.id}>
      {!memory && <button className="icon" disabled={tasks?.busy} aria-label={item.done?'Reopen task':'Complete task'} onClick={()=>
        tasks?.save({...item,done:!item.done})}>
        {item.done?<CircleCheck color="#b6e7a5"/>:<Circle/>}
      </button>}
      <div className={item.done?'grow done':'grow'}>{item.text}{notes?.learned.has(item.id)&&<small>Learned</small>}
        {!memory&&<small className={overdue(item)?'urgent':''}>{[overdue(item)?'Overdue':'',!today&&item.due,item.remind_time,item.priority!=='normal'&&item.priority].filter(Boolean).join(' · ')}</small>}
      </div>
      {notes&&<button className="icon" disabled={notes.busy} aria-label="Pin memory" aria-pressed={notes.pinned.has(item.id)}
        onClick={()=>notes.pin(item.id,!notes.pinned.has(item.id))}><Pin/></button>}
      {schedule&&!item.done&&<button className="icon" title="Schedule task" aria-label="Schedule task" onClick={()=>schedule(item)}><CalendarPlus/></button>}
      <button className="icon" aria-label="Edit" onClick={()=>{
        setEdit(item.id); setText(item.text); setDue(item.due);setTime(item.remind_time??'');setPriority(item.priority??'normal'); field.current?.focus()
      }}><Pencil/></button>
      <button className="icon" aria-label="Delete" disabled={notes?.busy||tasks?.busy} onClick={async()=>{
        if(!await (notes??tasks)?.remove(item.id))return
        if(edit===item.id) clear()
      }}><Trash2/></button>
    </div>)}
    {today && <button className="wide" onClick={openTasks}>View all tasks</button>}
  </>
}

export function History({ library, load, storage }: {library:ReturnType<typeof useLibrary>;load:(id:string)=>void;storage:string}) {
  const [query,setQuery] = useState('')
  const chats=library.summaries
  const matching = chats.filter(c=>c.title.toLowerCase().includes(query.toLowerCase()))
  return <>
    <div className="history-actions"><small>{storage==='local'?'This PC':'Supabase'} · {chats.length} chats</small>
      <button disabled={library.loading} onClick={library.refresh}>Refresh</button></div>
    {library.error && <p role="alert">{library.error}</p>}
    {library.legacyCount>0 && <button className="wide" disabled={library.loading} onClick={()=>library.importOld(storage)}>Import browser chats ({library.legacyCount})</button>}
    {library.loading && <p>Updating history…</p>}
      {!!chats.length && <input autoFocus aria-label="Search chats" placeholder="Search chats" value={query} onChange={e=>setQuery(e.target.value)}/>}
    {matching.length===0 && <p className="empty">{query ? 'No matching chats.' : 'Your conversations will appear here.'}</p>}
    {matching.map(chat=><div className="row" key={chat.id}>
      <button className="grow left" disabled={library.loading} onClick={()=>load(chat.id)}>{chat.title}</button>
      <button className="icon" disabled={library.loading} aria-label="Delete chat" onClick={()=>library.remove(chat)}><Trash2/></button>
    </div>)}
  </>
}
