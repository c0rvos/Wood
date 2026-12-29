import { X } from 'lucide-react'
import { looksSecret, modes, type Capabilities, type Mode, type Preferences, type Schema } from './assistant'

export function eligibility(mode:Mode,model:string,caps?:Capabilities) {
  if(mode==='ollama'||mode==='magnitude'||mode==='local')return 'local'
  if(mode==='openrouter')return model==='openrouter/free'||model.endsWith(':free')?'free':'blocked'
  if(caps?.manual_models.includes(`${mode}/${model}`))return 'manual'
  return caps?.free_configurable?.includes(mode)&&caps.free_models.includes(`${mode}/${model}`)?'free':'blocked'
}

type Target=Schema['CompareTarget']
type PolicyProps={p:Preferences;patch:(p:Partial<Preferences>)=>void;caps?:Capabilities}
const targetKey=(t:Target)=>`${t.provider}/${t.model}`
const caption=(t:Target)=>t.provider==='local'?modes.local:`${modes[t.provider]} · ${t.model}`

export function canCompare({provider,model}:Target,p:Preferences,caps?:Capabilities) {
  if(!/^[\w.:/@-]{1,180}$/.test(model)||looksSecret(model))return false
  if(provider==='local'||provider==='ollama'||provider==='magnitude')return true
  return !p.localOnly && !!caps?.keys[provider] && caps.keys[provider]!=='missing' &&
    eligibility(provider,model,caps)==='free'
}

export function CompareModels({p,patch,caps,local}:{local:boolean}&PolicyProps) {
  const {targets}=p
  const options:Target[]=[
    ...(local?[{provider:'local' as const,model:'WOOD'}]:[]),
    ...p.autoModels,
    ...Object.entries(p.models).map(([provider,model])=>({provider:provider as Mode,model})),
  ]
  const available=new Map(options.filter(t=>canCompare(t,p,caps)).map(t=>[targetKey(t),t]))
  targets.forEach(t=>available.delete(targetKey(t)))
  return <div className="compare-setup">
    <strong>Compare in Talk · {targets.length}/4</strong>
    <p>Choose 2–4 models. Each receives your prompt and uses its own quota. Web search is off in Compare. Plan and Build use Auto.</p>
    {targets.map(t=><button key={targetKey(t)} className="target-chip" aria-label={`Remove ${caption(t)}`}
      onClick={()=>patch({targets:targets.filter(other=>other!==t)})}>
      <span>{caption(t)}{!canCompare(t,p,caps)&&' · unavailable'}</span><X size={14}/></button>)}
    {targets.length<4 && available.size>0 && <select aria-label="Add saved model" value="" onChange={e=>{
      const {provider,model}=available.get(e.target.value)!
      patch({targets:[...targets,{provider,model}]})
    }}>
      <option value="" disabled>Add a saved model…</option>
      {Array.from(available,([id,t])=><option key={id} value={id}>{caption(t)}</option>)}
    </select>}
    {targets.length<4&&<small>Choose another model below and click Add to comparison. Only local and approved free models qualify.</small>}
  </div>
}

type Candidate=Schema['Candidate']
type Capability=NonNullable<Candidate['capabilities']>[number]
export function ModelPolicy({p,patch,caps}:PolicyProps) {
  const {mode,autoModels}=p
  if(p.auto&&!p.compare&&mode!=='ollama'&&mode!=='magnitude')return null
  const model=mode==='local'?(p.compare?'WOOD':''):p.models[mode].trim()
  const target={provider:mode,model}
  const added=p.targets.some(t=>targetKey(t)===targetKey(target))
  const price=eligibility(mode,model,caps)
  const valid=/^[\w.:/@-]+$/.test(model)
  const found=autoModels.find(c=>c.provider===mode&&c.model===model)
  const update=(index:number,change:Partial<Candidate>)=>patch({autoModels:autoModels.map((m,i)=>i===index?{...m,...change}:m)})
  return <>
    {model && price==='blocked' && <small className="warning">
      {valid && mode!=='local'&&mode!=='ollama'&&mode!=='magnitude'&&caps?.free_configurable?.includes(mode)
        ? <>Chat is blocked. Only if billing is disabled for this account, add <code>{mode}/{model}</code> to WOOD_FREE_MODELS in .env and restart the API.</>
        : 'Blocked by the spending policy. Choose a free OpenRouter model or a server-approved model.'}
    </small>}
    {model && price==='manual' && <small className="warning">Manual only. This model may incur charges.</small>}
    {p.compare && <button className="wide" disabled={added||p.targets.length>=4||!canCompare(target,p,caps)}
      onClick={()=>patch({targets:[...p.targets,target]})}>{added?'Added to comparison':p.targets.length>=4?'Comparison full':'Add to comparison'}</button>}
    {p.auto && !p.compare && <>
      {(mode==='ollama'||mode==='magnitude') && valid && !found &&
        <button className="wide" disabled={autoModels.length>=12} onClick={()=>patch({autoModels:[...autoModels,{
          provider:mode,model,priority:autoModels.length,capabilities:['chat'],
        }]})}>Prefer this local model</button>}
      {autoModels.some(c=>c.provider===mode) && <div className="setting-label">Preferred local models</div>}
      {autoModels.map((c,i)=>c.provider===mode&&<div key={c.provider+c.model} className="model-rule">
        <div className="history-actions"><span>{modes[c.provider]} · {c.model}</span>
          <button aria-label={`Remove ${c.model}`} onClick={()=>patch({autoModels:autoModels.filter(x=>x!==c)})}><X size={16}/></button></div>
        <div className="pair">
          <label>Best for<select value={c.capabilities?.[1]??'chat'} onChange={e=>{
            const v=e.target.value as Capability
            update(i,{capabilities:v==='chat'?['chat']:['chat',v]})
          }}>
            <option value="chat">General chat</option><option value="coding">Coding</option>
            <option value="reasoning">Reasoning</option><option value="long_context">Long documents</option>
          </select></label>
          <label>Context tokens<input type="number" placeholder="Unknown" min={512} max={10000000}
            value={c.context_limit??''} onChange={e=>update(i,{context_limit:e.target.value?Number(e.target.value):null})}/></label>
        </div>
        {i>0 && <button className="inline" onClick={()=>{
          const all=[...autoModels];all.splice(i,1);all.splice(i-1,0,c)
          patch({autoModels:all.map((entry,index)=>({...entry,priority:index}))})
        }}>Move up</button>}
      </div>)}
    </>}
  </>
}
