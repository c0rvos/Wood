import { useEffect, useState } from 'react'
import { ArrowUp, Check, Download, FlaskConical, ListChecks, MessageCircle, Pencil, Plus, Trash2, X } from 'lucide-react'
import { api, looksSecret, type Schema } from './assistant'
import './agent.css'
import {download as saveFile} from './exports'

export type WorkMode = 'talk'|'plan'|'build'
export type Run = Schema['Run']
type Call = Schema['Call']
const tools = {add_task:'Add task',complete_task:'Complete matching task',list_tasks:'List open tasks',remember:'Save memory',calculate:'Calculate',create_note:'Create note',save_note:'Save to Knowledge',schedule:'Schedule event'}
const states = {draft:'Draft',review:'Awaiting approval',completed:'Completed',partial:'Finished with skipped or failed steps',cancelled:'Cancelled'}
const url = 'v1/agent/runs'

export function ModeBar({mode,choose,disabled,history,lab,children}:{
  children?:React.ReactNode
  mode:WorkMode;choose:(mode:WorkMode)=>void;disabled:boolean;history:()=>void;lab:()=>void
}) {
  return <div className="work-modes" role="group" aria-label="Assistant mode">
    <button type="button" aria-pressed={mode==='talk'} disabled={disabled} onClick={()=>choose('talk')}><MessageCircle/>Talk</button>
    <button type="button" disabled={disabled} onClick={lab}><FlaskConical/>Code Lab</button>
    {children}
    <button type="button" className="runs" aria-pressed={mode!=='talk'} disabled={disabled} onClick={history} title="Plans, approvals and runs" aria-label="Agent runs">
      <ListChecks/><span>{mode==='talk'?'Runs':mode==='plan'?'Plan':'Build'}</span>
    </button>
  </div>
}

type Summary = {id:string;goal:string;state:Run['state'];done:number;total:number;updated_at:string}

export function RunHistory({open}:{open:(r:Run)=>void}) {
  const [rows,setRows]=useState<Summary[]>()
  const [offset,page]=useState(0)
  const [error,fail]=useState('')
  useEffect(()=>{
    let active=true
    api<Summary[]>(`${url}?offset=${offset}`).then(r=>{if(active)setRows(r)}).catch(e=>fail(e.message))
    return ()=>{active=false}
  },[offset])
  return <>
    <p>Plans, approvals and tool results are saved on this PC.</p>
    {error&&<p role="alert">{error}</p>}
    {rows?.map(row=><button className="option" key={row.id}
      onClick={()=>api<Run>(`${url}/${row.id}`).then(open).catch(e=>fail(e.message))}>
      <ListChecks/><span className="grow">{row.goal}
        <small>{states[row.state]} · {row.done}/{row.total} done · {new Date(row.updated_at).toLocaleString()}</small>
      </span></button>)}
    {!rows?.length&&!error&&<p>{rows?'No runs here yet. Start in Plan or Build.':'Loading…'}</p>}
    {offset>0&&<button className="pill" onClick={()=>page(offset-30)}>Newer</button>}
    {rows?.length===30&&<button className="pill" onClick={()=>page(offset+30)}>Older</button>}
  </>
}

function download(text:string) {
  saveFile(text,'WOOD-note.md')
}

export function RunPanel({run,change,busy,wait,tasks}:{
  run:Run;change:(r:Run|null)=>void;busy:boolean;wait:(busy:boolean)=>void;tasks:()=>void
}) {
  const [editing,edit]=useState<Call[]|null>(null)
  const [error,fail]=useState('')
  const [savedNotes,saved]=useState<number[]>([])
  const path=`${url}/${run.id}`
  const next=run.steps.findIndex(s=>s.state==='pending')
  const review=run.state==='review'
  const done=run.steps.filter(s=>s.state==='done').length
  const editable=next===0 && (review||run.state==='draft')
  const update=(i:number,partial:Partial<Call>)=>edit(old=>old?.map((c,j)=>i===j?{...c,...partial}:c)??null)
  async function keepNote(i:number,text:string) {
    wait(true);fail('')
    try {
      await api('v1/knowledge',{title:run.goal.split('\n')[0].slice(0,160),body:text,tags:'WOOD, Build'})
      saved(old=>[...old,i])
    } catch(e){fail((e as Error).message)}
    finally{wait(false)}
  }
  async function decide(action:Schema['Decision']['action']|'delete'|'reload') {
    if(busy)return
    if(action==='delete'&&!confirm('Delete this run and its notes? Tasks, events and memories already saved will remain.'))return
    if(action==='approve_all'&&!confirm(`Run all ${run.steps.length-next} remaining actions as shown?`))return
    if(action==='edit'&&editing?.some(c=>looksSecret(c.text)))return fail('Remove credentials before saving.')
    wait(true);fail('')
    try {
      if(action==='delete') {
        await api(`${path}?revision=${run.revision}`,undefined,undefined,'DELETE')
        change(null)
      } else {
        const body=action==='reload'?undefined:{action,revision:run.revision,...(action==='edit'?{plan:{steps:editing}}:{})}
        const result=await api<Run>(path,body)
        edit(null);change(result)
        window.dispatchEvent(new Event('wood-reminders'))
      }
    } catch(e) {fail((e as Error).message)}
    finally {wait(false)}
  }
  return <section className="run-panel" aria-label="Agent run" aria-busy={busy}>
    <div className="run-title"><strong>{states[run.state]}</strong>
      <small>{run.source} · {done}/{run.steps.length} done</small>
      <button className="icon" title="Delete run" aria-label="Delete run" disabled={busy} onClick={()=>decide('delete')}><Trash2/></button>
    </div>
    <div className="run-goal">{run.goal}</div>
    {run.source==='Local checklist'&&<small>Built-in checklist. Edit the steps to fit your goal.</small>}
    {editing?<>
      {editing.map((call,i)=><div className="edit-step" key={i}>
        <div>
          <select value={call.tool} aria-label={`Tool ${i+1}`} onChange={e=>update(i,{
            tool:e.target.value as Call['tool'],text:e.target.value==='list_tasks'?'':call.text,due:'',minutes:null,at_start:null,
          })}>
            {Object.entries(tools).map(([name,title])=><option value={name} key={name}>{title}</option>)}
          </select>
          {call.tool==='add_task'&&<input type="date" aria-label={`Due date ${i+1}`} value={call.due} onChange={e=>update(i,{due:e.target.value})}/>}
          <button className="icon" aria-label="Move step up" disabled={!i} onClick={()=>{
            const copy=[...editing];copy.splice(i,1);copy.splice(i-1,0,call);edit(copy)
          }}><ArrowUp/></button>
          <button className="icon" aria-label="Remove step" disabled={editing.length===1} onClick={()=>edit(editing.filter((_,j)=>j!==i))}><X/></button>
        </div>
        {call.tool==='schedule'&&<div className="schedule-input">
          <input type="datetime-local" aria-label="Event start" value={call.due} onChange={e=>update(i,{due:e.target.value})}/>
          <input type="number" aria-label="Duration in minutes" min={1} max={1440} value={call.minutes??30} onChange={e=>update(i,{minutes:Number(e.target.value)})}/> min
          <label><input type="checkbox" checked={!!call.at_start} onChange={e=>update(i,{at_start:e.target.checked})}/> Alert at start</label>
        </div>}
          {call.tool!=='list_tasks'&&<textarea aria-label={`Step ${i+1}`} value={call.text} maxLength={call.tool.endsWith('_note')?6000:500}
          placeholder={call.tool==='calculate'?'Example: 18 * 9':'Enter the exact text'} onChange={e=>update(i,{text:e.target.value})}/>}
      </div>)}
    </>:run.steps.map((step,i)=><div className="run-step" key={i} data-state={step.state} data-next={i===next&&review}>
      <span className="step-index">{step.state==='done'?<Check/>:i+1}</span>
      <div className="grow"><div className="step-heading"><b>{tools[step.call.tool]}</b>
          <small>{step.call.due&&`${step.call.due.replace('T',' ')} · `}{step.state}</small></div>
        {step.call.tool==='schedule'&&<small>{step.call.minutes??30} min · Local time · Reminder {step.call.at_start?'at start':'10 minutes before'}</small>}
        {step.call.text&&<div className="step-text">{step.call.text}</div>}
        {step.call.tool==='remember'&&step.state==='pending'&&<small>Can replace a saved fact about the same subject.</small>}
        {step.result&&<div className="step-result">{step.result}</div>}
        {step.state==='done'&&step.call.tool==='create_note'&&<div className="personal-actions">
          <button className="inline" onClick={()=>download(step.call.text)}><Download/>Download note</button>
          <button className="pill" disabled={busy||savedNotes.includes(i)} onClick={()=>keepNote(i,step.call.text)}>
            {savedNotes.includes(i)?'Saved in Knowledge':'Save to Knowledge'}</button>
        </div>}
        {step.approved_at&&<small>Approved {new Date(step.approved_at).toLocaleString()}</small>}
      </div>
    </div>)}
    {error&&<p role="alert">{error} <button className="inline" onClick={()=>decide('reload')}>Reload run</button></p>}
    <fieldset className="run-actions" disabled={busy}>
      {editing?<>
        <button className="pill" disabled={editing.length>=12} onClick={()=>edit([...editing,{tool:'add_task',text:'',due:''}])}><Plus/>Step</button>
        <button className="pill" onClick={()=>edit(null)}>Discard edits</button>
        <button className="pill accent" onClick={()=>decide('edit')}>Save plan</button>
      </>:<>
        {editable&&<button className="pill" onClick={()=>edit(run.steps.map(s=>s.call))}><Pencil/>Edit</button>}
        {next>=0&&<button className="pill" onClick={()=>decide('cancel')}>Cancel run</button>}
        {run.state==='draft'&&<button className="pill accent" onClick={()=>decide('build')}>Review in Build</button>}
        {review&&<>
          <button className="pill" onClick={()=>decide('reject')}>Reject {next+1}</button>
          {run.steps.length-next>1&&<button className="pill" onClick={()=>decide('approve_all')}>Approve all</button>}
          <button className="pill accent" onClick={()=>decide('approve')}>Approve step {next+1}</button>
        </>}
        {run.steps.some(s=>s.call.tool.endsWith('_task')&&s.state==='done')&&<button className="pill" onClick={tasks}>View tasks</button>}
      </>}
    </fieldset>
  </section>
}
