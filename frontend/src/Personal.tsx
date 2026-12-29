import {useEffect, useRef, useState} from 'react'
import {Bell, BookOpen, CalendarDays, ChevronLeft, ChevronRight, Download, Pencil, Plus, Trash2, Upload} from 'lucide-react'
import {api} from './assistant'
import {android} from './android'
import {download as saveFile} from './exports'
import {usePhoneRefresh} from './Mobile'
import {brief, localDate, useSaved, type Item} from './local'
import './personal.css'

type EventItem = {
  kind?:'task'|'event'
  id:string;title:string;start:string;end:string;all_day:number;task_id:string|null
  reminder:number|null;alarm:number|null;completed:number
}
type CalendarData = {zone:string;events:EventItem[]}
type Article = {id?:string;title:string;tags:string;body:string}
type PersonalTab = 'calendar'|'notifications'|'knowledge'
const calendar='v1/calendar'
const alerts='v1/notifications'
const notebook='v1/knowledge'
const noon=(date:string)=>new Date(date+'T12:00')
function addDays(day:string,n:number) {
  const d=noon(day);d.setDate(d.getDate()+n);return localDate(d)
}
function stamp(d:Date) {
  return `${localDate(d)}T${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`
}
const addMinutes=(start:string,m:number)=>stamp(new Date(new Date(start).getTime()+m*60000))
const onDay=(event:EventItem,day:string)=>event.start<addDays(day,1)+'T00:00'&&event.end>day+'T00:00'
const eventTime=(event:EventItem)=>event.all_day?'All day':`${event.start.slice(11)} – ${event.end.slice(0,10)===event.start.slice(0,10)?event.end.slice(11):event.end.replace('T',' ')}`

export async function daySummary() {
  const [data,items]=await Promise.all([api<CalendarData>(calendar),api<Item[]>('v1/tasks')])
  const events=data.events.filter(e=>onDay(e,localDate())).map(e=>`• ${eventTime(e)} · ${e.title}`)
  return [brief(items,true),...events].join('\n')
}

function freeSlot(events:EventItem[],day:string) {
  const now=new Date()
  let slot=day+'T09:00'
  if(day===localDate()&&stamp(now)>=slot) {
    now.setMinutes(Math.ceil((now.getMinutes()+1)/15)*15)
    slot=stamp(now)
  }
  for(const e of events) {
    if(!e.all_day&&e.start<addMinutes(slot,30)&&e.end>slot) slot=e.end
  }
  return slot.slice(0,10)===day&&addMinutes(slot,30)<=day+'T23:59'?slot:null
}

export function useReminders(notify:(message:string)=>void) {
  const [due,setDue]=useState<EventItem[]>([])
  const native=!!document.querySelector('meta[name="wood-desktop"]')
  const [desktop,enable]=useSaved(native?'windows-reminders':'desktop-reminders',native)
  const [failure,fail]=useState('')
  const seen=useRef(new Set<string>())
  useEffect(()=>{
    let current=true
    async function check() {
      try {
        const rows=await api<EventItem[]>(alerts)
        if(!current)return
        setDue(rows);fail('')
        const key=(e:EventItem)=>`${e.kind||'event'}:${e.id}:${e.alarm}`
        const fresh=rows.filter(e=>!seen.current.has(key(e)))
        seen.current=new Set(rows.map(key))
        if(!fresh.length)return
        const text=fresh.length===1?`Reminder: ${fresh[0].title}`:`${fresh.length} reminders are due.`
        notify(text)
        if(native&&desktop&&'Notification' in window&&Notification.permission==='default'){
          await Notification.requestPermission()
        }
        if(current&&desktop&&'Notification' in window&&Notification.permission==='granted'){
          const alert=new Notification('WOOD · Reminder',{body:text,icon:'/wood.png',tag:key(fresh[0])})
          alert.onclick=()=>{window.focus();window.dispatchEvent(new CustomEvent('wood-panel',{detail:'notifications'}))}
        }
      } catch {if(current)fail('Could not refresh reminders. Check your connection and notification permissions.')}
    }
    void check()
    const timer=window.setInterval(check,15000)
    window.addEventListener('focus',check)
    window.addEventListener('wood-reminders',check)
    return ()=>{current=false;clearInterval(timer);window.removeEventListener('focus',check);window.removeEventListener('wood-reminders',check)}
  },[desktop,native,notify])
  async function respond(item:EventItem,action:'dismiss'|'snooze') {
    try {setDue(await api<EventItem[]>(alerts,{id:item.id,kind:item.kind,action}));fail('')}
    catch(e){fail((e as Error).message)}
  }
  async function toggle() {
    if(desktop){enable(false);return}
    try {
      if('Notification' in window&&await Notification.requestPermission()==='granted'){
        enable(true);return
      }
    } catch { /* Some desktop webviews disable the notifications API. */ }
    fail('Allow notifications in a supported browser to enable desktop alerts.')
  }
  return {due,desktop,toggle,respond,failure}
}

function Inbox({state}:{state:ReturnType<typeof useReminders>}) {
  return <>
    {android?<button className="pill" onClick={()=>android?.enableAlerts(!android.alerts())}>
      {android.alerts()?'Turn off Android alerts':'Enable Android alerts'}
    </button>:<label className="switch-row">System notifications
      <input type="checkbox" role="switch" checked={state.desktop} onChange={state.toggle}/>
    </label>}
    <p>{android?'Synced reminders can ring offline. Open WOOD after changes on your PC.':'Keep WOOD open for alerts.'} Missed reminders stay here until dismissed.</p>
    {state.failure&&<p role="alert">{state.failure}</p>}
    {!state.due.length&&<p className="empty">You’re all caught up.</p>}
    {state.due.map(e=><div className="row" key={(e.kind||'event')+e.id}>
      <span className="grow">{e.title}<small>{e.kind==='task'?'Task · ':''}{e.start.replace('T',' ')}</small></span>
      <button className="pill" onClick={()=>state.respond(e,'snooze')}>Snooze 10m</button>
      <button className="inline" onClick={()=>state.respond(e,'dismiss')}>Dismiss</button>
    </div>)}
  </>
}

export function TodayAgenda({open}:{open:()=>void}) {
  const [events,setEvents]=useState<EventItem[]>([])
  useEffect(()=>{api<CalendarData>(calendar).then(r=>setEvents(r.events.filter(e=>onDay(e,localDate())))).catch(()=>{})},[])
  return <>
    <button className="wide" onClick={open}><CalendarDays size={17}/>Calendar · {events.length} today</button>
    {events.map(e=><div className="row" key={e.id}><small>{eventTime(e)}</small><span className="grow">{e.title}</span></div>)}
  </>
}

function CalendarPanel({task}:{task?:Item}) {
  const [day,pick]=useState(task?.due||localDate())
  const [data,setData]=useState<CalendarData>({zone:'',events:[]})
  const [tasks,setTasks]=useState<Item[]>([])
  const [draft,edit]=useState<EventItem|null>(null)
  const [busy,wait]=useState(false)
  const [error,fail]=useState('')
  const [report,info]=useState('')
  const file=useRef<HTMLInputElement>(null)
  const month=noon(day);month.setDate(1)
  const first=addDays(localDate(month),-((month.getDay()+6)%7))
  const days=Array.from({length:42},(_,i)=>addDays(first,i))
  const selected=data.events.filter(e=>onDay(e,day))
  const change=(patch:Partial<EventItem>)=>edit(old=>old?{...old,...patch}:old)
  function create(events:EventItem[],linked?:Item) {
    const slot=freeSlot(events,day)
    const start=slot||day+'T09:00'
    fail('');info(slot?'Suggested the next free 30-minute slot.':'No free slot found. Choose a time manually.')
    edit({id:crypto.randomUUID(),title:linked?.text||'',start,end:addMinutes(start,30),
      reminder:10,all_day:0,task_id:linked?.id||null,completed:0,alarm:null})
  }
  async function refresh() {
    const [result,items]=await Promise.all([api<CalendarData>(calendar),api<Item[]>('v1/tasks')])
    setData(result);setTasks(items)
    window.dispatchEvent(new Event('wood-reminders'))
    return result.events
  }
  useEffect(()=>{refresh().then(events=>{if(task)create(events,task)}).catch(e=>fail(e.message))},[])
  usePhoneRefresh(()=>!busy&&!draft&&refresh().then(()=>true))
  async function perform(fn:()=>Promise<void>) {
    wait(true);fail('');info('')
    try {await fn()}catch(e){fail((e as Error).message)}
    finally {wait(false)}
  }
  async function save() {
    if(!draft)return
    if(draft.end<=draft.start)throw Error('End must be after start.')
    if(!draft.title.trim())throw Error('Enter an event title.')
    const {id,title,start,end,reminder,task_id}=draft
    const item={id,title,start,end,reminder,task_id,all_day:!!draft.all_day}
    try {await api(calendar,item)}
    catch(e) {
      if((e as {code?:string}).code!=='schedule_conflict')throw e
      if(!confirm('This overlaps another event. Save both events?'))return
      await api(calendar+'?overlap=true',item)
    }
    pick(start.slice(0,10));edit(null);await refresh()
  }
  async function download() {
    const result=await api<{content:string}>(calendar+'/export')
    saveFile(new Blob([result.content],{type:'text/calendar;charset=utf-8'}),'WOOD-calendar.ics')
  }
  function navigate(n:number) {
    const d=new Date(month);d.setMonth(d.getMonth()+n);pick(localDate(d))
  }
  return <>
    {error&&<p role="alert">{error}</p>}{report&&<p role="status">{report}</p>}
    {draft?<form className="event-editor" onSubmit={e=>{e.preventDefault();void perform(save)}}>
      <label>Event title<input autoFocus required maxLength={500} value={draft.title} onChange={e=>change({title:e.target.value})}/></label>
      <label>Link a task<select value={draft.task_id||''} onChange={e=>{
        const target=tasks.find(t=>t.id===e.target.value)
        change({task_id:target?.id||null,title:draft.title||target?.text||''})
      }}><option value="">No linked task</option>{tasks.map(t=><option key={t.id} value={t.id}>{t.text}</option>)}</select></label>
      <label className="switch-row">All day<input type="checkbox" checked={!!draft.all_day} onChange={e=>{
        const date=draft.start.slice(0,10)
        change(e.target.checked?{all_day:1,start:date+'T00:00',end:addDays(date,1)+'T00:00',reminder:null}:
          {all_day:0,start:date+'T09:00',end:date+'T09:30',reminder:10})
      }}/></label>
      <div className="pair">{(['start','end'] as const).map(key=>
        <label key={key}>{key==='start'?'Start':draft.all_day?'End (exclusive)':'End'}
          <input type={draft.all_day?'date':'datetime-local'} required value={draft[key].slice(0,draft.all_day?10:16)}
            onChange={e=>{
              const v=e.target.value+(draft.all_day?'T00:00':'')
              if(!e.target.value)return
              const duration=(new Date(draft.end).getTime()-new Date(draft.start).getTime())/60000
              change(key==='end'?{end:v}:{start:v,end:draft.all_day?addDays(v.slice(0,10),1)+'T00:00':addMinutes(v,Math.max(1,duration))})
            }}/>
        </label>)}</div>
      <label>Reminder<select value={draft.reminder??''} onChange={e=>change({reminder:e.target.value===''?null:Number(e.target.value)})}>
        <option value="">None</option><option value="0">At start</option>
        {[5,10,15,30,60,1440].map(n=><option key={n} value={n}>{n===1440?'1 day':n+' minutes'} before</option>)}
      </select></label>
      <small>{data.zone} · Changing a calendar block keeps the original task deadline.</small>
      <div className="personal-actions"><button type="button" className="pill" onClick={()=>{edit(null);info('');fail('')}}>Cancel</button>
        <button className="pill accent" disabled={busy}>Save event</button></div>
    </form>:<>
      <div className="month-heading">
        <button className="icon" aria-label="Previous month" onClick={()=>navigate(-1)}><ChevronLeft/></button>
        <strong>{month.toLocaleString(undefined,{month:'long',year:'numeric'})}</strong>
        <button className="icon" aria-label="Next month" onClick={()=>navigate(1)}><ChevronRight/></button>
        <button className="pill" onClick={()=>pick(localDate())}>Today</button>
      </div>
      <div className="days">{['Mo','Tu','We','Th','Fr','Sa','Su'].map(d=><small key={d}>{d}</small>)}
        {days.map(d=><button key={d} aria-label={d} aria-pressed={day===d} data-muted={d.slice(0,7)!==day.slice(0,7)}
          data-today={d===localDate()} onClick={()=>pick(d)}>{Number(d.slice(8))}
          <span>{data.events.some(e=>onDay(e,d))&&<i/>}{tasks.some(t=>!t.done&&t.due===d)&&<i className="task-dot"/>}</span>
        </button>)}
      </div>
      <div className="month-heading">
        <strong>{noon(day).toLocaleDateString(undefined,{weekday:'short',day:'numeric',month:'short'})}</strong>
        <button className="pill accent" disabled={busy} onClick={()=>create(data.events)}><Plus/>Event</button>
      </div>
      {!selected.length&&<small>No events scheduled · {data.zone}</small>}
      {selected.map(e=><div key={e.id} className="row">
        <span className="grow">{e.title}<small>{eventTime(e)}{e.task_id&&(e.completed?' · Task complete':' · Linked task')}{e.reminder!==null&&' · Reminder'}</small></span>
        <button className="icon" aria-label="Edit event" onClick={()=>{edit(e);info('')}}><Pencil/></button>
        <button className="icon" disabled={busy} aria-label="Delete event" onClick={()=>{
          if(confirm('Delete this event and its reminder?'))void perform(async()=>{await api(calendar+'/'+e.id,undefined,undefined,'DELETE');await refresh()})
        }}><Trash2/></button></div>)}
      {tasks.filter(t=>t.due===day&&!t.done).map(t=><div className="row" key={t.id}>
        <span className="grow">{t.text}<small>Task due · {t.priority} priority</small></span>
        <button className="inline" onClick={()=>create(data.events,t)}>Schedule</button>
      </div>)}
      <div className="personal-actions">
        <input ref={file} type="file" hidden accept=".ics,text/calendar" onChange={e=>{
          const f=e.target.files?.[0];e.target.value=''
          if(f)void perform(async()=>{
            if(f.size>750000)throw Error('Choose an .ics file under 750 KB.')
            const r=await api<{added:number;skipped:number}>(calendar+'/import',{content:await f.text()})
            info(`${r.added} events imported. ${r.skipped} duplicates or unsupported events skipped.`);await refresh()
          })
        }}/>
        <button className="pill" disabled={busy} onClick={()=>file.current?.click()}><Upload/>Import .ics</button>
        <button className="pill" disabled={busy} onClick={()=>perform(download)}><Download/>Export .ics</button>
      </div>
      <small>Import one-time events only. Recurring events, alarms and descriptions are skipped.</small>
    </>}
  </>
}

function Knowledge({attach,initial}:{attach:(text:string)=>void;initial:string}) {
  const [items,setItems]=useState<Article[]>([])
  const [draft,edit]=useState<Article|null>(null)
  const [query,search]=useState(initial)
  const [error,fail]=useState('')
  const [busy,wait]=useState(false)
  async function refresh() {setItems(await api<Article[]>(notebook))}
  usePhoneRefresh(()=>!busy&&!draft&&refresh().then(()=>true))
  useEffect(()=>{refresh().catch(e=>fail(e.message))},[])
  async function save(item:Article,remove=false) {
    wait(true);fail('')
    try {
      if(remove)await api(notebook+'/'+item.id,undefined,undefined,'DELETE')
      else await api(notebook,{id:item.id,title:item.title,body:item.body,tags:item.tags})
      await refresh();edit(null);search('')
    } catch(e){fail((e as Error).message)}
    finally{wait(false)}
  }
  const results=items.filter(a=>query.toLowerCase().trim().split(/\s+/).every(word=>
    `${a.title} ${a.body} ${a.tags}`.toLowerCase().includes(word)))
  return <>
    <p>Keep reference notes on this PC. Only notes you insert enter a chat draft.</p>
    {error&&<p role="alert">{error}</p>}
    {draft?<form className="event-editor" onSubmit={e=>{e.preventDefault();void save(draft)}}>
      <label>Title<input autoFocus required maxLength={160} value={draft.title} onChange={e=>edit({...draft,title:e.target.value})}/></label>
      <label>Tags<input placeholder="Work, travel, study…" maxLength={200} value={draft.tags} onChange={e=>edit({...draft,tags:e.target.value})}/></label>
      <label>Note<textarea required maxLength={30000} value={draft.body} onChange={e=>edit({...draft,body:e.target.value})}/></label>
      <div className="personal-actions"><button type="button" className="pill" onClick={()=>edit(null)}>Cancel</button>
        <button className="pill accent" disabled={busy}>Save note</button></div>
    </form>:<>
      <div className="month-heading"><input placeholder="Search titles, notes and tags" value={query} onChange={e=>search(e.target.value)}/>
        <button className="pill accent" onClick={()=>edit({title:'',tags:'',body:''})}><Plus/>Note</button></div>
      {!results.length&&<p className="empty">{query?'No matching notes.':'Add a note to start your library.'}</p>}
      {results.map(a=><details className="article" key={a.id}>
        <summary>{a.title}<small>{a.tags}</small></summary>
        <div>{a.body}</div>
        <div className="personal-actions">
          <button className="pill" onClick={()=>attach(`${a.title}\n${a.body}`)}>Insert into draft</button>
          <button className="icon" aria-label="Edit note" onClick={()=>edit(a)}><Pencil/></button>
          <button className="icon" disabled={busy} aria-label="Delete note" onClick={()=>{if(confirm('Delete this note?'))void save(a,true)}}><Trash2/></button>
        </div>
      </details>)}
    </>}
  </>
}

export function Personal({tab,open,task,reminders,attach,query}:{
  tab:PersonalTab;open:(tab:PersonalTab)=>void;task?:Item;reminders:ReturnType<typeof useReminders>
  attach:(text:string)=>void;query:string
}) {
  return <div className="personal">
    <div className="personal-tabs">
      <button aria-pressed={tab==='calendar'} onClick={()=>open('calendar')}><CalendarDays/>Calendar</button>
      <button aria-pressed={tab==='notifications'} onClick={()=>open('notifications')}><Bell/>Alerts {reminders.due.length||''}</button>
      <button aria-pressed={tab==='knowledge'} onClick={()=>open('knowledge')}><BookOpen/>Knowledge</button>
    </div>
    {tab==='calendar'?<CalendarPanel task={task}/>:tab==='notifications'?<Inbox state={reminders}/>:<Knowledge initial={query} attach={attach}/>}
  </div>
}
