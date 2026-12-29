import {useEffect, useState} from 'react'
import {ArrowUp, CalendarClock, Download, Play, Plus, Search, Sparkles, Trash2, X} from 'lucide-react'
import {api, type Schema} from './assistant'
import {download as saveFile} from './exports'
import type {Run} from './Agent'
import type {Item} from './local'
import './workflows.css'

type Op=Schema['Operation']
type Flow=Schema['Workflow']
type Saved=Flow&{id:string;revision:number}
type Digest={id:string;name:string;report:string;created:string;run_id:string|null;unread:number}
type Data={zone:string;flows:Saved[];plugins:(Schema['Plugin']&{id:string})[];digests:Digest[]}
type Match={kind:string;title:string;excerpt:string;pinned:number}
const url='v1/workflows'
const kinds={agenda:'Day planner',focus:'Focus coach',research:'Memory researcher',planner:'Project planner',
  task:'Propose task',remember:'Propose memory',schedule:'Propose event',note:'Draft note',plugin:'Use plugin'}
const hints={agenda:'Today’s events and tasks due',focus:'Pick one open task by deadline and priority',
  research:'Search facts and knowledge',planner:'Project or study goal',task:'Task due today',remember:'Fact to remember',
  schedule:'14:00 Team meeting',note:'Example: Notes for {today}: {previous}',plugin:'Plugin input'}
const step=(kind:Op['kind'],text=''):Op=>({kind,text,plugin:null})
const morning:Flow={name:'Morning check-in',steps:[step('agenda'),step('focus')],schedule:'manual',at:'08:00',enabled:false,ai_brief:false}
const sample=JSON.stringify({version:1,name:'Research brief',steps:[{kind:'research',text:'{input}'},{kind:'note',text:'Brief for {today}\n{previous}'}]},null,2)
const tabs=['Routines','Inbox','Recall','Plugins'] as const

function download(name:string,text:string){saveFile(text,name)}

const starters:Flow[]=[
  {...morning,name:'Weekday briefing',schedule:'weekdays'},
  {...morning,name:'End-of-day review',schedule:'daily',at:'17:00',steps:[step('agenda'),step('note','Daily review · {today}\n{previous}')]},
  {...morning,name:'Study sprint',steps:[step('planner','Study one topic for my exam'),step('focus')]},
]

export default function Workflows({open,unread,goal,ai}:{open:(run:Run)=>void;unread:(n:number)=>void;goal:string;ai:boolean}){
  const [tab,choose]=useState<typeof tabs[number]>('Routines')
  const [data,set]=useState<Data>()
  const [draft,edit]=useState<Flow>()
  const [current,select]=useState<Saved>()
  const [error,fail]=useState('')
  const [busy,wait]=useState(false)
  const [manifest,write]=useState(sample)
  const [query,type]=useState('')
  const [matches,find]=useState<Match[]>()
  const [saved,mark]=useState('')
  const [description,describe]=useState(goal)
  const [source,label]=useState('')
  function design(){
    void perform(async()=>{
      const result=await api<{flow:Flow;source:string}>('v1/workflows/draft',{message:description})
      select(undefined);edit(result.flow);label(result.source)
    })
  }
  async function perform(fn:()=>Promise<void>){
    wait(true);fail('')
    try{await fn()}catch(e){fail((e as Error).message)}finally{wait(false)}
  }
  function load(body?:object,next=tab){
    void perform(async()=>{
      const value=await api<Data>(url,body)
      set(value);unread(value.digests.filter(r=>r.unread).length);edit(undefined);choose(next)
    })
  }
  useEffect(()=>load(),[])
  function change(steps:Op[]){if(draft)edit({...draft,steps,ai_brief:!!draft.ai_brief&&steps.some(s=>s.kind==='agenda'||s.kind==='focus')})}
  function update(i:number,value:Op){if(draft)change(draft.steps.map((s,j)=>j===i?value:s))}
  function build(flow?:Saved){
    label('')
    select(flow)
    if(flow){
      const {id,revision,...body}=flow
      edit(body)
    }else edit(morning)
  }
  function install(){
    try{
      const plugin=JSON.parse(manifest)
      if(confirm('Install these steps as a reusable plugin? They only run inside a workflow.'))load({action:'install',plugin})
    }catch{fail('Enter a valid JSON plugin manifest.')}
  }
  function csv(){
    void perform(async()=>{
      const items=await api<Item[]>('v1/tasks')
      const cell=(v:string)=>'"'+(/^[\s]*[=+@-]/.test(v)?"'":'')+v.replaceAll('"','""')+'"'
      download('wood-tasks.csv','\ufeffTask,Due,Priority,Status\r\n'+items.map(t=>
        [t.text,t.due,t.priority||'normal',t.done?'Done':'Open'].map(cell).join(',')).join('\r\n'))
    })
  }
  return <div className="preferences workflows" data-unsaved={!!draft}>
    {!draft&&<div className="tabbar">{tabs.map(t=><button key={t} disabled={busy} aria-pressed={tab===t}
      onClick={()=>load(undefined,t)}>{t}{t==='Inbox'&&data?.digests.some(r=>r.unread)?' •':''}</button>)}</div>}
    {error&&<p role="alert">{error}</p>}
    <div className="settings-body">
      {draft?<form onSubmit={e=>{e.preventDefault();load({action:'save',id:current?.id,revision:current?.revision,flow:draft})}}>
        {source&&<p>{source} · Review the steps and trigger before saving.</p>}
        <label>Workflow name<input required maxLength={90} value={draft.name} onChange={e=>edit({...draft,name:e.target.value})}/></label>
        <div className="pair">
          <label>Trigger<select value={draft.schedule} onChange={e=>edit({...draft,schedule:e.target.value as Flow['schedule'],enabled:false})}>
            <option value="manual">Manual</option><option value="daily">Every day</option><option value="weekdays">Weekdays</option>
          </select></label>
          <label>Time · {data?.zone}<input type="time" required disabled={draft.schedule==='manual'} value={draft.at} onChange={e=>edit({...draft,at:e.target.value})}/></label>
        </div>
        {draft.schedule!=='manual'&&<label className="switch-row">Enable automatic check-ins
          <input type="checkbox" checked={draft.enabled} onChange={e=>edit({...draft,enabled:e.target.checked})}/></label>}
        <div className="setting-label">Steps · run in order</div>
        {draft.steps.map((s,i)=><div className="flow-box" key={i}>
          <div className="field-line"><strong>{i+1}</strong>
            <select aria-label={`Step ${i+1}`} value={s.kind} onChange={e=>update(i,step(e.target.value as Op['kind']))}>
              {Object.entries(kinds).map(([k,v])=><option key={k} value={k}>{v}</option>)}
            </select>
            <button type="button" aria-label="Move up" disabled={!i} onClick={()=>{
              const steps=[...draft.steps];steps.splice(i,1);steps.splice(i-1,0,s);change(steps)
            }}><ArrowUp/></button>
            <button type="button" aria-label="Remove step" disabled={draft.steps.length===1} onClick={()=>change(draft.steps.filter((_,j)=>i!==j))}><X/></button>
          </div>
          {s.kind==='plugin'&&<select required value={s.plugin??''} onChange={e=>update(i,{...s,plugin:e.target.value})}>
            <option value="">Choose installed plugin</option>{data?.plugins.map(p=><option value={p.id} key={p.id}>{p.name}</option>)}
          </select>}
          {['agenda','focus'].includes(s.kind)?<small>{hints[s.kind]}</small>:
            <input required={s.kind!=='plugin'} maxLength={400} value={s.text} placeholder={hints[s.kind]} onChange={e=>update(i,{...s,text:e.target.value})}/>}
        </div>)}
        <button type="button" className="inline" disabled={draft.steps.length===12} onClick={()=>change([...draft.steps,step('task')])}><Plus/>Add step</button>
        {ai&&draft.steps.some(s=>s.kind==='agenda'||s.kind==='focus')&&<label className="switch-row">
          Use local Ollama or Magnitude for an AI brief from agenda and focus results on each run
          <input type="checkbox" checked={!!draft.ai_brief} onChange={e=>edit({...draft,ai_brief:e.target.checked})}/>
        </label>}
        <small>Use {'{today}'}, {'{tomorrow}'} or {'{previous}'} for the last step’s report. Changes go to Build for approval.</small>
        <div className="save-row"><button type="button" className="pill" onClick={()=>{edit(undefined);fail('')}}>Cancel</button>
          <button className="pill accent" disabled={busy}>Save workflow</button></div>
      </form>:tab==='Routines'?<>
        {ai&&<div className="automation-studio">
          <strong><Sparkles/> Design an automation</strong>
          <textarea aria-label="Describe automation" maxLength={400} disabled={busy} value={description}
            onChange={e=>describe(e.target.value)} placeholder="Every weekday at 8 am, show my agenda and pick my top task…"/>
          <div><small>Ollama, Magnitude or WOOD Local · starts paused</small>
            <button className="pill accent" disabled={busy||!description.trim()} onClick={design}>{busy?'Working…':'Draft with AI'}</button></div>
        </div>}
        <div className="flow-templates">{starters.map(t=><button key={t.name} disabled={busy} onClick={()=>{
          select(undefined);label('Template');edit(t)
        }}><CalendarClock/>{t.name}<small>{t.schedule==='manual'?'On demand':`${t.schedule} · ${t.at}`}</small></button>)}</div>
        <p>Reports arrive in Inbox while WOOD is running. Changes wait for approval in Runs.</p>
        <button className="wide accent" disabled={busy} onClick={()=>build()}><Plus/>New workflow</button>
        {data?.flows.map(flow=><div className="flow-box" key={flow.id}>
          <strong>{flow.name}</strong><small><CalendarClock/> {flow.schedule==='manual'?'Manual':`${flow.schedule} · ${flow.at} · ${flow.enabled?'On':'Paused'}`}</small>
          <small>{flow.steps.map(s=>kinds[s.kind]).join(' → ')}{flow.ai_brief?' → Local AI brief':''}</small>
          <div className="field-line">
            <button className="pill" disabled={busy} onClick={()=>load({action:'run',id:flow.id,revision:flow.revision},'Inbox')}><Play/>Run now</button>
            <button className="inline" disabled={busy} onClick={()=>build(flow)}>Edit</button>
            <span className="grow"/>
            <button aria-label="Delete workflow" disabled={busy} onClick={()=>{if(confirm('Delete this workflow? Reports and Build reviews stay available.'))load({action:'remove',id:flow.id,revision:flow.revision})}}><Trash2/></button>
          </div>
        </div>)}
        <div className="setting-label">Integrations</div>
        <button className="inline" onClick={csv}><Download/>Export tasks for Excel or Sheets</button>
        <label>Import tasks · Todoist or spreadsheet CSV
          <input type="file" accept=".csv,text/csv" disabled={busy} onChange={e=>{
            const file=e.target.files?.[0];e.target.value=''
            if(!file)return
            if(file.size>128000)return fail('Choose a CSV under 128 KB.')
            void perform(async()=>open(await api<Run>(url+'/tasks',{csv_text:await file.text()})))
          }}/>
        </label>
        <small>Use a Task or CONTENT column, with up to 12 open tasks. Review the import in Build before adding anything.</small>
        <small>Save inbox reports as Markdown for Obsidian or as notes in Knowledge.</small>
      </>:tab==='Inbox'?<>
        {!data?.digests.length&&<p>Run a workflow to see its report here.</p>}
        {data?.digests.map(r=><div className="flow-box" key={r.id}>
          <strong>{r.unread?'● ':''}{r.name}</strong><small>{new Date(r.created).toLocaleString()}</small>
          <pre>{r.report}</pre>
          <div className="field-line">
            {r.run_id&&<button className="pill accent" disabled={busy} onClick={()=>perform(async()=>open(await api<Run>('v1/agent/runs/'+r.run_id)))}>Open Build</button>}
            {!!r.unread&&<button className="inline" onClick={()=>load({action:'read',id:r.id})}>Mark read</button>}
            <button className="inline" disabled={busy||saved===r.id||r.report.length>30000} onClick={()=>perform(async()=>{
              await api('v1/knowledge',{title:r.name,body:r.report,tags:'Workflow'});mark(r.id)
            })}>{saved===r.id?'Saved':'Save note'}</button>
            <button className="inline" onClick={()=>download('wood-report.md',`# ${r.name}\n\n${r.created}\n\n${r.report}`)}><Download/>Markdown</button>
            <button aria-label="Delete report" onClick={()=>{if(confirm('Delete this report? Any Build proposal stays in Runs.'))load({action:'clear',id:r.id})}}><Trash2/></button>
          </div>
        </div>)}
      </>:tab==='Recall'?<>
        <p>Search memories, note titles, tags and text. Pinned memories come first. Results stay out of model prompts.</p>
        <form className="field-line" onSubmit={e=>{e.preventDefault();void perform(async()=>find(await api<Match[]>(url,{action:'search',query})))}}>
          <input placeholder="Search saved context" required maxLength={200} value={query} onChange={e=>type(e.target.value)}/>
          <button aria-label="Search" disabled={busy}><Search/></button>
        </form>
        {matches?.map((m,i)=><div className="flow-box" key={i}><small>{m.kind} · {m.title}{m.pinned?' · pinned':''}</small>{m.excerpt}</div>)}
        {matches?.length===0&&<p>No matches.</p>}
      </>:<>
        <p>Install reusable combinations of up to four built-in steps. Plugins cannot run scripts, start programs or approve actions.</p>
        <textarea aria-label="Plugin JSON" spellCheck={false} value={manifest} onChange={e=>write(e.target.value)}/>
        <button className="wide accent" disabled={busy} onClick={install}>Install plugin</button>
        {data?.plugins.map(p=><div className="flow-box" key={p.id}><strong>{p.name}</strong>
          <pre>{p.steps.map(s=>kinds[s.kind]+' · '+s.text).join('\n')}</pre>
          <button className="inline" onClick={()=>load({action:'uninstall',id:p.id})}>Remove plugin</button>
        </div>)}
      </>}
    </div>
  </div>
}
