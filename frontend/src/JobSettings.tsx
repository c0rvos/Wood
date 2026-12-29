import {useEffect,useState} from 'react'
import {Plus, RefreshCw, Trash2} from 'lucide-react'
import {api, looksSecret, modes, readyAuto, readyJobs, type Capabilities, type Mode, type Preferences, type Schema} from './assistant'
import {canCompare} from './ModelPolicy'
import {autoPreferences} from './autoModels'
import {discoverLocal, jobs} from './jobs'

type Target=Schema['CompareTarget']
type ImageModels={webui:string[];cloudflare:string[];photo?:boolean}
const key=(t?:Target)=>t?`${t.provider}/${t.model}`:''
const label=(t:Target)=>`${modes[t.provider]} · ${t.model}`
export function JobSettings({p,patch,caps,local}:{p:Preferences;patch:(update:Partial<Preferences>)=>void;caps?:Capabilities;local:boolean}){
  const [discovered,found]=useState<Target[]>([])
  const [images,loaded]=useState<ImageModels>()
  const [query,filter]=useState('')
  const [editing,setEditing]=useState(false)
  const [name,title]=useState(''),[keywords,terms]=useState(''),[instruction,guide]=useState('')
  const [busy,wait]=useState(false)
  const choices=[...discovered,...autoPreferences(p,caps).autoModels,...p.targets,...Object.values(p.jobs),
    ...Object.entries(p.models).map(([provider,model])=>({provider:provider as Mode,model}))]
  const available=new Map(choices.filter(t=>t.provider!=='local'&&canCompare(t,p,caps)).map(t=>[key(t),t]))
  async function refresh(){
    wait(true)
    await Promise.all([discoverLocal().then(found),api<ImageModels>('v1/images/models')
      .then(loaded).catch(()=>loaded({webui:[],cloudflare:[]}))])
    wait(false)
  }
  useEffect(()=>{if(local)void refresh()},[local])
  const picture=p.picture
  const pictures=new Map<string,Preferences['picture']>([['auto',{engine:'auto',model:''}],
    ['drawing',{engine:'drawing',model:''}],['webui',{engine:'webui',model:''}]])
  if(images?.photo)pictures.set('photo',{engine:'photo',model:''})
  for(const target of discovered)pictures.set(`drawing/${key(target)}`,{engine:'drawing',model:key(target)})
  for(const engine of ['webui','cloudflare'] as const){
    if(engine==='cloudflare'&&(p.localOnly||!caps?.keys.cloudflare||caps.keys.cloudflare==='missing'))continue
    for(const model of images?.[engine]??[])pictures.set(`${engine}/${model}`,{engine,model})
  }
  const active=picture.engine+(picture.model?'/'+picture.model:'')
  const entries=[...Object.entries(jobs),...p.customJobs.map(c=>[c.id,c.name])]
    .filter(([id,label])=>id!=='image'&&(local||!['files','vision','search'].includes(id))&&label.toLowerCase().includes(query.toLowerCase()))
  return <div className="job-settings">
    <div className="field-line"><strong>Models by job</strong><span className="grow"/>
      {local&&<button type="button" disabled={busy} className="inline" onClick={refresh}><RefreshCw size={14}/> {busy?'Checking…':'Refresh'}</button>}</div>
    <small>Auto uses your available models when a preset is unavailable. Coding, debug and tests share the coding model unless set separately. Compare stays independent.</small>
    {p.localOnly?<small>Require local inference is on. Hosted models are disabled in Models.</small>:
      caps?.free_key_providers?.filter(id=>['windows','json'].includes(caps.keys[id])&&!caps.free_models.some(m=>m.startsWith(id+'/')))
        .map(id=><small key={id}>{modes[id]} has a saved key but no Auto models. Go to Models → API provider → {modes[id]} to enable it.</small>)}
    {local&&<>
      <label>Image &amp; photo generation
        <select aria-label="Image engine" value={active} onChange={e=>patch({picture:pictures.get(e.target.value)!})}>
          {!pictures.has(active)&&<option value={active} disabled>{active} · unavailable</option>}
          {[...pictures].map(([id,t])=><option key={id} value={id}>{id==='auto'?'Auto · local image':id==='photo'?'DreamShaper · local photos':id==='drawing'?'Local AI · flat illustrations':id==='webui'?'Stable Diffusion WebUI · active model':`${t.engine==='drawing'?'Illustration':t.engine==='webui'?'WebUI':'Cloudflare'} · ${t.model}`}</option>)}
        </select>
      </label>
      <small>{picture.engine==='drawing'?'Ollama or Magnitude draws simple shapes. Use a photo engine for realistic images.':
        picture.engine==='cloudflare'?'Only approved free models. WOOD asks before sending each prompt.':
        images?.photo&&(picture.engine==='photo'||picture.engine==='auto'&&!images.webui.length)?'DreamShaper is ready. Photos are generated on this PC and saved with the conversation.':
        images?.webui.length?`${images.webui.length} checkpoints found on this PC.`:
        'For local Windows photos, run .venv-win\\Scripts\\python.exe -m backend.photo (2.2 GB) in the WOOD folder, then refresh. You can also start Stable Diffusion WebUI with --api.'}</small>
    </>}
    <input type="search" aria-label="Filter jobs" placeholder={`Search ${entries.length} jobs…`} value={query} onChange={e=>filter(e.target.value)}/>
    <div className="job-list">
      {entries.map(([id,name])=>{
        const current=p.jobs[id]
        return <div key={id}><label>{name}
          <select value={key(current)} aria-label={`${name} model`} title={current?label(current):'Auto'} onChange={e=>{
            const next={...p.jobs},t=available.get(e.target.value)
            if(t)next[id]={provider:t.provider,model:t.model}
            else delete next[id]
            patch({jobs:next})
          }}>
            <option value="">{['tests','debug'].includes(id)&&p.jobs.code?'Use coding model':'Auto'}</option>
            {current&&!available.has(key(current))&&<option disabled value={key(current)}>{label(current)} · unavailable</option>}
            {[...available].map(([k,t])=><option key={k} value={k}>{label(t)}</option>)}
          </select></label>
          {!jobs[id]&&<button type="button" aria-label={`Delete ${name}`} onClick={()=>{
            const next={...p.jobs};delete next[id]
            patch({customJobs:p.customJobs.filter(c=>c.id!==id),jobs:next})
          }}><Trash2 size={15}/></button>}
        </div>
      })}
      {!entries.length&&<small>No matching jobs.</small>}
    </div>
    <div className="field-line"><button type="button" className="inline" onClick={()=>setEditing(!editing)}><Plus size={15}/>Custom job</button>
      <span className="grow"/><button type="button" className="inline" onClick={()=>patch({jobs:{...p.jobs,...readyJobs},autoModels:p.autoModels.length?p.autoModels:readyAuto})}>Restore ready presets</button>
      <button type="button" className="inline" onClick={()=>patch({jobs:{}})}>Reset assignments</button></div>
    {editing&&<div>
      <label>Job name<input maxLength={36} value={name} onChange={e=>title(e.target.value)} placeholder="Product descriptions"/></label>
      <label>Match these phrases · optional<input maxLength={200} value={keywords} onChange={e=>terms(e.target.value)} placeholder="product page, product description"/></label>
      <label>Instructions for this job<textarea maxLength={700} value={instruction} onChange={e=>guide(e.target.value)} placeholder="Use short paragraphs and a specifications table."/></label>
      <button type="button" className="wide" disabled={!name.trim()||looksSecret([name,keywords,instruction].join('\n'))} onClick={()=>{
        patch({customJobs:[{id:crypto.randomUUID(),name:name.trim(),keywords,instruction},...p.customJobs]})
        filter(name.trim());setEditing(false);title('');terms('');guide('')
      }}>Add job</button>
    </div>}
    <small>Assignments and custom jobs stay on this device. Hosted models receive the prompt and matching instructions. File sharing always asks first.</small>
  </div>
}
