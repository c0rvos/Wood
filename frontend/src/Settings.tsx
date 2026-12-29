import { useEffect, useRef, useState } from 'react'
import { Check, Cloud, Cpu, KeyRound, Monitor, RefreshCw, SlidersHorizontal, UserRound, Wrench, Activity } from 'lucide-react'
import { api, defaults, hosted, looksSecret, modes, type Capabilities, type Hosted, type Mode, type Preferences, type Schema } from './assistant'
import { scenes, type Scene } from './local'
import { AccountPanel, type Account } from './Account'
import { generation } from './chat'
import { autoPreferences } from './autoModels'
import { ModelPolicy, CompareModels, canCompare, eligibility } from './ModelPolicy'
import { cloudApp } from './assistant'
import {android} from './android'
import {JobSettings} from './JobSettings'

const tabs = { General: UserRound, Models: Cpu, Advanced: SlidersHorizontal, Account:Activity }
const languages = ['English','Arabic','Moroccan Arabic','French','Spanish','German','Italian','Portuguese','Hindi','Japanese','Chinese']
const keySource = {json:'Key in .wood/api-models.json (fallback)',windows:'Key in Windows Credential Manager',
  env:'Key in server .env',missing:'No saved key'}
const keyWarnings = {
  windows_unavailable:'Windows Credential Manager is unavailable. The key remains in .wood/api-models.json; protect this file and use disk encryption.',
  windows_verification_failed:'Windows could not verify the saved credential. The key remains in .wood/api-models.json as a safe fallback.',
  provider_storage_unavailable:'The local configuration could not be updated. Your existing key was preserved; check file permissions.',
} as const
const consoles:Partial<Record<Hosted,string>>={
  anthropic:'https://platform.claude.com/settings/keys', cerebras:'https://cloud.cerebras.ai/',
  cohere:'https://dashboard.cohere.com/api-keys', deepseek:'https://platform.deepseek.com/api_keys',
  fireworks:'https://fireworks.ai/account/api-keys', nvidia:'https://build.nvidia.com/',
  sambanova:'https://cloud.sambanova.ai/', together:'https://api.together.ai/',
  xai:'https://console.x.ai/', zai:'https://z.ai/manage-apikey/apikey-list',
}
type Props = {
  prefs:Preferences; scene:Scene; motion:boolean; modelsFirst:boolean;advancedFirst?:boolean
  turns:Schema['Exchange'][]
  account:Account
  onProviders?:(caps:Capabilities)=>void
  save:(prefs:Preferences,scene:Scene,motion:boolean)=>Promise<void>
}

function Toggle({title,checked,set}:{title:string;checked:boolean;set:(v:boolean)=>void}) {
  return <label className="switch-row"><span>{title}</span>
    <input type="checkbox" role="switch" checked={checked} onChange={e=>set(e.target.checked)}/>
  </label>
}

type HelperState = {available:boolean;enabled:boolean;size:number;alerts:boolean}
const guidanceLabels={direct:'Skip filler and long introductions',critical:'Challenge weak assumptions',plain:'No jokes or emojis',brief:'Aim for three sentences'}

function ReplyCheck({turns}:{turns:Props['turns']}){
  const replies=turns.filter(t=>t.provider!=='local').slice(-20)
  if(!replies.length)return null
  const flagged=replies.filter(t=>/^(?:(?:yes|sure)[,!. ]+)?(?:absolutely[!,]|(?:great|excellent|fantastic) (?:point|question)|you(?:'re|’re| are) (?:absolutely |completely |totally )?right|certainly[!,]|of course[!,])/i.test(t.answer.trim()))
  const length=replies.reduce((n,t)=>n+t.answer.trim().split(/\s+/).length,0)
  return <details className="reply-check">
    <summary>Check recent replies · {replies.length}</summary>
    <p>{Math.round(length/replies.length)} words on average · {flagged.length} possible stock openings</p>
    {flagged.slice(-3).map(t=><small key={t.turn_id}>{t.label} · “{t.answer.slice(0,70)}{t.answer.length>70?'…':''}”</small>)}
    <small>Local English phrase check on this chat’s last 20 model replies. No model call.</small>
  </details>
}

export function DesktopHelper() {
  const [helper,setHelper] = useState<HelperState>()
  const [pending,setPending] = useState(false)
  const [error,setError] = useState('')
  const [editing,setEditing]=useState(false)
  const saving=useRef(0)
  const queue=useRef(Promise.resolve())
  useEffect(()=>{
    if(pending||editing)return
    let current=true
    const sync=()=>api<HelperState>('v1/desktop-pet').then(next=>{
      if(current)setHelper(next)
    }).catch(e=>{if(current)setError(e.message)})
    void sync()
    window.addEventListener('focus',sync)
    const timer=helper?.enabled ? window.setInterval(sync,3000) : undefined
    return ()=>{current=false;window.clearInterval(timer);window.removeEventListener('focus',sync)}
  },[pending,helper?.enabled,editing])
  function customize(update:Partial<HelperState>){
    if(!helper)return
    const key=++saving.current
    const next={...helper,...update}
    const {size,alerts}=next
    setHelper(next);setEditing(true);setError('')
    queue.current=queue.current.then(async()=>{
      if(key!==saving.current)return
      try{await api<HelperState>('v1/desktop-pet',{size,alerts},undefined,'PATCH')}
      catch(e){setError((e as Error).message)}
      finally{if(key===saving.current)setEditing(false)}
    })
  }
  async function toggle(enabled:boolean) {
    setPending(true);setError('')
    try {setHelper(await api<HelperState>('v1/desktop-pet',{enabled}))}
    catch(e) {setError((e as Error).message)}
    finally {setPending(false)}
  }
  const pixels=helper?.size??24
  return <div className="desktop-helper">
    <div className="helper-tab" aria-hidden="true">
      <img width={pixels} height={pixels} src="/wood-sprite.png" alt=""/>
    </div>
    <div>
      <label className="switch-row"><span>WOOD helper</span>
        <input type="checkbox" role="switch" disabled={pending||!helper?.available}
          checked={!!helper?.enabled} onChange={e=>toggle(e.target.checked)}/>
      </label>
      <small>{pending?'Updating…':helper&&!helper.available?'Available on Windows.':
        'The logo stays at the top of your screen. Click to chat, hover for shortcuts, or drag to move it.'}</small>
      {helper?.available&&<>
        <div className="helper-size">Logo size</div>
        <div className="helper-presets" role="group" aria-label="Logo size">{[16,24,32,40].map(n=>
          <button type="button" key={n} disabled={pending} aria-pressed={pixels===n}
            onClick={()=>customize({size:n})}>{n} px</button>)}</div>
        <Toggle title="Review & routine alerts" checked={helper.alerts} set={alerts=>customize({alerts})}/>
      </>}
      {error && <small role="alert" className="warning">{error}</small>}
    </div>
  </div>
}

export function SettingsPanel({prefs,scene,motion,modelsFirst,advancedFirst,save,account,turns,onProviders}:Props) {
  const [tab,select] = useState<keyof typeof tabs>(advancedFirst?'Advanced':modelsFirst?'Models':'General')
  const [p,set] = useState(prefs)
  const [background,setBackground] = useState(scene)
  const [animate,setAnimate] = useState(motion)
  const [caps,setCaps] = useState<Capabilities>()
  const [configError,setConfigError] = useState('')
  const edited = useRef(new Set<Exclude<Mode,'local'>>())
  const [status,report] = useState('')
  const [busy,wait] = useState(false)
  const [secret,changeSecret] = useState('')
  const [list,setList] = useState<string[]>([])
  const [filter,setFilter] = useState('')
  const [confirmDelete,confirm] = useState(false)
  const scroll = useRef<HTMLDivElement>(null)
  const {mode,provider} = p
  const cloud = mode!=='local' && mode!=='ollama' && mode!=='magnitude'
  const source = caps?.keys?.[provider] ?? 'missing'
  const keyWarning = caps?.key_warnings?.[provider]
  const publicCatalog = cloud&&caps?.public_catalogs?.includes(provider)
  const autoCloud = cloud&&p.auto&&!p.compare
  const freeKey = cloud&&caps?.free_key_providers?.includes(provider)
  const useSaved = !!freeKey&&!secret.trim()&&(source==='json'||source==='windows')
  const routed = autoPreferences(p,caps)
  const activeModels = routed.autoModels.filter(t=>t.provider===provider)
  const filtered = list.filter(m=>m.toLowerCase().includes(filter.trim().toLowerCase()))
  const model = mode==='local' ? '' : p.models[mode]
  const patch = (values:Partial<Preferences>)=>set(old=>({...old,...values}))
  const setModel = (name:string)=>{
    if(mode==='local')return
    edited.current.add(mode)
    patch({models:{...p.models,[mode]:name}})
  }
  const switchTab = (next:keyof typeof tabs)=>{
    select(next);report('');scroll.current?.scrollTo(0,0)
  }
  useEffect(()=>{
    api<Capabilities>('v1/providers').then(result=>{
      setCaps(result);onProviders?.(result)
      set(old=>({...old,models:{...old.models,...result.models}}))
    }).catch(e=>setConfigError(e.message))
  },[])
  function choose(next:Mode) {
    if(busy || next===mode)return
    changeSecret(''); setList([]); setFilter(''); report(''); confirm(false)
    patch({mode:next,provider:next==='local'||next==='ollama'||next==='magnitude'?provider:next})
  }
  async function refresh() {
    wait(true); report(''); setList([]); setFilter('')
    try {
      const {models} = await api<{models:string[]}>('v1/models',{provider:mode})
      setList(models)
      if(!models.length)report(mode==='ollama'?'No installed local models. Pull a model in Ollama and refresh.':'No models found. Enter a chat model ID manually.')
      else {
        if(!cloud && !model) setModel(models[0])
        report(`${models.length} models found. Choose a chat model below.`)
      }
    } catch(e) { report((e as Error).message) }
    finally { wait(false) }
  }
  async function store(key:string|null,billingDisabled=false) {
    wait(true);report('')
    try {
      const result = await api<Capabilities>('v1/providers/credentials',{provider,key,remove_windows:key===null&&!billingDisabled&&source==='windows',billing_disabled:billingDisabled})
      setCaps(result);onProviders?.(result);changeSecret('');confirm(false);setList([])
      const ready=autoPreferences(p,result).autoModels.some(t=>t.provider===provider)
      if(!key&&!billingDisabled)report(`Removed. ${keySource[result.keys[provider]]}.`)
      else if(billingDisabled&&ready)report(`Auto can use ${hosted[provider]}.`)
      else if(!autoCloud)report('Key saved locally. Refresh models to check it.')
      else if(p.localOnly)report('Key saved. Local inference is required.')
      else report(ready?`Key saved. Auto can use ${hosted[provider]}.`:'Key saved. No eligible free chat models for Auto.')
    } catch(e) { report((e as Error).message) }
    finally { wait(false) }
  }
  async function preview() {
    wait(true); report('')
    try {
      const route=await api<Schema['Selection']>('v1/routing/preview',generation('Hello',routed,[],[],false))
      report(`${route.model} · ${route.reason}. Preview only, no generation.`)
    } catch(e) {report((e as Error).message)}
    finally {wait(false)}
  }
  async function apply() {
    if(p.compare && (p.targets.length<2 || p.targets.length>4 || p.targets.some(t=>!canCompare(t,p,caps)))) {
      switchTab('Models');report('Choose 2–4 available local or free models. Remove unavailable models first.');return
    }
    if(secret.trim() || (!p.auto && ((mode!=='local' && !model.trim()) || (cloud && caps && source==='missing')))) {
      switchTab('Models')
      report(secret.trim()?'Save the key or clear the key field first.':cloud&&source==='missing'?'Add an API key first.':'Enter a model ID or refresh the list.')
      return
    }
    const models={...p.models}
    const changes:Partial<Record<Exclude<Mode,'local'>,string|null>>={}
    for(const id of edited.current) {
      models[id]=models[id].trim()
      if(models[id] && (!/^[\w.:/@-]+$/.test(models[id]) || looksSecret(models[id]))) {
        switchTab('Models');report(`Check the ${modes[id]} model ID.`);return
      }
      changes[id]=models[id] || null
    }
    if(!p.auto && mode!=='local' && !/^[\w.:/@-]+$/.test(model.trim())) {
      switchTab('Models');report('Check the model ID.');return
    }
    if(!p.auto && cloud && (p.localOnly || eligibility(provider,model.trim(),caps)==='blocked')) {
      switchTab('Models');report(p.localOnly?'Local inference is required. Choose Ollama.':'This model is blocked by your server’s zero-paid policy.');return
    }
    wait(true)
    try {
      if(edited.current.size&&!cloudApp&&!android) await api('v1/providers',{models:changes},undefined,'PATCH')
      await save({...p,models},background,animate)
    }
    catch(e) {report((e as Error).message)}
    finally {wait(false)}
  }
  return <div className="preferences">
    <div className="tabbar">{(Object.keys(tabs) as (keyof typeof tabs)[]).map(t=>{
      const Icon=tabs[t]
      return <button key={t} aria-pressed={tab===t} disabled={busy} onClick={()=>switchTab(t)}><Icon/>{t}</button>
    })}</div>
    <div className="settings-body" ref={scroll}>
      {tab==='Account' && <AccountPanel account={account}/>}
      {tab==='General' && <>
        <div className="setting-label">Personalization</div>
        <div className="pair">
          <label>Your name<input maxLength={50} placeholder="Optional" value={p.name} onChange={e=>patch({name:e.target.value})}/></label>
          <label>Reply language<select value={p.language} onChange={e=>patch({language:e.target.value})}>
            <option value="">Match my message</option>{languages.map(l=><option key={l}>{l}</option>)}
          </select></label>
        </div>
        <label>Answer length<select value={p.style} onChange={e=>patch({style:e.target.value})}>
          <option value="concise">Concise</option><option value="balanced">Balanced</option><option value="detailed">Detailed</option>
        </select></label>
        <button className="model-link" onClick={()=>switchTab('Models')}><Cpu/>Assistant model<span>{p.compare?'Compare':p.auto?'Auto':modes[mode]} · Change</span></button>
        <div className="setting-label">Workspace</div>
        {!cloudApp&&!android&&<DesktopHelper/>}
        <div className="mini-scenes">{(Object.keys(scenes) as Scene[]).map(id=>
          <button key={id} aria-pressed={id===background} onClick={()=>setBackground(id)}>
            <img src={`/${id}.png`} alt=""/>{scenes[id]}
          </button>)}</div>
        <Toggle title="Animate WOOD and stars" checked={animate} set={setAnimate}/>
        <Toggle title="Show shortcut buttons" checked={p.showShortcuts} set={showShortcuts=>patch({showShortcuts})}/>
        <Toggle title="Press Enter to send" checked={p.sendOnEnter} set={sendOnEnter=>patch({sendOnEnter})}/>
      </>}
      {tab==='Models' && <>
        {configError && <small role="alert" className="warning">{configError}</small>}
        <div className="strategy">
          <button aria-pressed={p.auto&&!p.compare} onClick={()=>{patch({auto:true,compare:false});report('')}}>Auto</button>
          <button aria-pressed={!p.auto} onClick={()=>{patch({auto:false,compare:false});report('')}}>Manual</button>
          <button aria-pressed={p.compare} onClick={()=>{patch({auto:true,compare:true});report('')}}>Compare</button>
          {!p.compare&&<button className="inline" disabled={busy} onClick={preview}>Preview route</button>}
        </div>
        {p.compare?<CompareModels p={routed} patch={patch} caps={caps} local={account.storage==='local'}/>:
          p.auto && <small>Auto chooses a model for each request. It prefers local chat models and can use eligible free models from your saved API keys.</small>}
        <Toggle title="Require local inference" checked={p.localOnly} set={localOnly=>patch({localOnly})}/>
        {!p.compare&&!cloudApp&&account.storage==='local'&&<>
          <label className="switch-row"><span>Search the web when unsure</span>
            <input type="checkbox" role="switch" disabled={p.localOnly} checked={p.webSearch&&p.webSearchChoice==='granted'&&!p.localOnly}
              onChange={e=>patch({webSearch:e.target.checked,webSearchChoice:e.target.checked?'granted':'denied'})}/>
          </label>
          <small>{p.localOnly?'Web search is off while local inference is required.':
            'If WOOD can’t answer, Talk can send a short question to DuckDuckGo. Chat history, saved memories, attachments and private drafts stay out of the search. Turning this on is your consent.'}</small>
        </>}
        <div className="setting-label">{p.auto?'Configure models':'Run WOOD with'}</div>
        <div className={'sources'+(cloudApp?'':' with-magnitude')}>
          <button aria-pressed={mode==='local'&&(!p.auto||p.compare)} disabled={busy||(p.compare&&account.storage!=='local')} onClick={()=>{choose('local');if(!p.compare)patch({auto:false})}}><Wrench/>{account.storage==='local'?'WOOD Local':'Built-in'}</button>
          <button aria-pressed={mode==='ollama'} disabled={busy} onClick={()=>choose('ollama')}><Monitor/>Ollama</button>
          {!cloudApp&&<button aria-pressed={mode==='magnitude'} disabled={busy} onClick={()=>choose('magnitude')}><Cpu/>Magnitude</button>}
          <button aria-pressed={cloud} disabled={busy} onClick={()=>choose(provider)}><Cloud/>API provider</button>
        </div>
        {mode==='local' && <div className="info-card">
          <strong>{account.storage==='local'?'WOOD · local conversation learning':'Offline tools'}</strong>
          <p>{account.storage==='local'?'WOOD answers from personal facts and similar past conversations, without a provider call. Manage examples in Memory → WOOD Local. Auto can use WOOD when no eligible model is available.':'Use local tools for tasks and memories. Choose an API provider for open-ended conversation.'}</p>
        </div>}
        {mode==='ollama' && <div className="info-card">
          <strong>On this PC · 127.0.0.1:11434</strong>
          <p>Start <a href="https://ollama.com/download/windows" target="_blank" rel="noreferrer">Ollama</a> and install a local model, for example <code>ollama pull llama3.2:3b</code>. Refresh to see installed models. Use Manual or require local inference to prevent cloud fallback.</p>
        </div>}
        {mode==='magnitude'&&<div className="info-card">
          <strong>Local engine · 127.0.0.1:10100</strong>
          <p>Start Magnitude and install a model there. Refresh models below. Use Manual for a fixed model, or add one to Auto. No hosted API key is used.</p>
        </div>}
        {cloud && <>
          <label>API provider<select value={provider} disabled={busy} onChange={e=>choose(e.target.value as Hosted)}>
            {([true,false] as const).map(configured=>{
              const ids=(Object.keys(hosted) as Hosted[]).filter(id=>((caps?.keys[id]??'missing')!=='missing')===configured)
              return ids.length>0&&<optgroup key={String(configured)} label={configured?'Key configured':'Available providers'}>
                {ids.map(id=><option key={id} value={id}>{hosted[id]}</option>)}
              </optgroup>
            })}
          </select></label>
          {provider==='custom' && <small>{caps?.custom_endpoint || 'Set WOOD_CUSTOM_BASE_URL in the server .env to a trusted HTTPS endpoint.'}</small>}
          {provider==='cloudflare' && !caps?.cloudflare_configured && <small>Set WOOD_CLOUDFLARE_ACCOUNT_ID in the server .env.</small>}
          {cloudApp&&<small>Provider credentials are managed by the server owner.</small>}
          {android&&<small>Manage API keys on your PC. Android uses local and free models only.</small>}
          {caps&&!cloudApp&&!android && <>
            <div className="key-caption"><KeyRound/>{keySource[source]}
              {consoles[provider]&&<a href={consoles[provider]} target="_blank" rel="noreferrer">Provider console ↗</a>}
            </div>
            {keyWarning&&<small role="alert" className="warning">{keyWarnings[keyWarning]}</small>}
            <small>On Windows, Save key uses Windows Credential Manager after a verified read-back. If Windows storage is unavailable, WOOD keeps the key in .wood/api-models.json and shows a warning.</small>
            <div className="field-line">
              <input aria-label="API key" type="password" autoComplete="new-password" maxLength={1200} value={secret} disabled={busy}
                onChange={e=>changeSecret(e.target.value)} placeholder={source==='missing'?'Paste API key':'Replace API key'}/>
              <button disabled={(!secret.trim()&&!useSaved)||busy} onClick={()=>store(secret.trim()||null,!!freeKey)}>
                {useSaved?(activeModels.length?'Refresh Auto models':'Enable saved key for Auto'):freeKey?'Save free-tier key':'Save key'}
              </button>
            </div>
            {freeKey&&<>
              <small>Only enable Auto for this key if billing is disabled on the account. WOOD can fetch chat models but cannot verify billing.</small>
              {secret.trim()&&<button className="inline" disabled={busy} onClick={()=>store(secret.trim())}>Save key without enabling Auto</button>}
            </>}
            {(source==='json'||source==='windows') && <div className="key-actions">
              <button disabled={busy} onClick={()=>confirmDelete?store(null):confirm(true)}>{confirmDelete?'Confirm removal':'Remove saved key'}</button>
              {confirmDelete&&<button onClick={()=>confirm(false)}>Cancel</button>}
            </div>}
          </>}
        </>}
        {autoCloud&&<>
          <small>Using {hosted[provider]} sends messages, profile, instructions and selected context to that provider.</small>
          {publicCatalog&&<small>Public model listings do not verify your key.</small>}
          {caps&&!p.localOnly&&source!=='missing'&&<small>{activeModels.length?
            `Auto choices: ${activeModels.map(t=>t.model).join(', ')}`:
            useSaved?'This saved key has no Auto models yet.':'No eligible free chat models. Check your free-tier settings or use OpenRouter.'}</small>}
        </>}
        {mode!=='local' && !autoCloud && <>
          {publicCatalog&&<small>Browse the public catalog without a key. Chat requires a key and an eligible model.</small>}
          <div className="model-caption">Chat model
            <button disabled={busy||!!secret.trim()||(cloud&&!publicCatalog&&source==='missing')} onClick={refresh}><RefreshCw size={15}/>{busy?'Working…':'Refresh models'}</button>
          </div>
          {list.length>12&&<input type="search" aria-label="Filter models" placeholder={`Filter ${list.length} models`} value={filter} onChange={e=>setFilter(e.target.value)}/>}
          {list.length>0 && <select aria-label="Available models" value={filtered.includes(model)?model:''} onChange={e=>setModel(e.target.value)}>
            <option value="" disabled>{filtered.length?'Choose a model':'No matching models'}</option>{filtered.map(m=><option key={m}>{m}</option>)}
          </select>}
          <input aria-label="Model ID" disabled={busy||(!caps&&!configError)} placeholder={mode==='ollama'?'Installed model name:tag':'Enter exact model ID'} maxLength={180} value={model} onChange={e=>setModel(e.target.value)}/>
          {cloud && <small>Using {hosted[provider]} sends messages, profile, instructions and selected context to that provider.</small>}
        </>}
        {!(p.compare&&mode==='local'&&account.storage!=='local')&&<ModelPolicy p={p} patch={patch} caps={caps}/>}
      </>}
      {tab==='Advanced' && <>
        <JobSettings p={p} patch={patch} caps={caps} local={!cloudApp&&account.storage==='local'}/>
        <div className="setting-label">Model behavior</div>
        <div className="info-card reply-controls">
          <strong>Reply preferences</strong>
          <small>Applied to new model replies on this device. Saved examples stay unchanged.</small>
          {(Object.keys(guidanceLabels) as (keyof typeof guidanceLabels)[]).map(k=>
            <Toggle key={k} title={guidanceLabels[k]} checked={p.guidance.includes(k)}
              set={on=>patch({guidance:on?[...p.guidance,k]:p.guidance.filter(v=>v!==k)})}/>)}
          <ReplyCheck turns={turns}/>
        </div>
        <label>Custom instructions<textarea maxLength={2400} value={p.instructions} onChange={e=>patch({instructions:e.target.value})}
          placeholder="For example: Keep replies short. Use Python for code examples."/></label>
        <label>Temperature <output>{p.temperature.toFixed(1)}</output>
          <input type="range" min={0} max={2} step={.1} value={p.temperature} onChange={e=>patch({temperature:+e.target.value})}/>
        </label>
        <small>Lower values favor consistent replies. Some models use a fixed temperature.</small>
        <div className="pair">
          <label>Output token limit<select value={p.maxTokens} onChange={e=>patch({maxTokens:+e.target.value})}>
            {[256,512,1024,2048,4096,8192,16384].map(n=><option key={n}>{n}</option>)}
          </select></label>
          <label>Previous turns<select value={p.history} onChange={e=>patch({history:+e.target.value})}>
            {[0,1,2,4,6,8,12].map(n=><option key={n} value={n}>{n||'Current message only'}</option>)}
          </select></label>
        </div>
        <small>Applies to Ollama and API chat. Only previous exchanges with the same provider in this conversation are included.</small>
        <div className="setting-label">Privacy &amp; actions</div>
        {mode==='local' ? <small>Select a model to configure memory sharing.</small> :
          <Toggle title={`Share relevant memories with ${modes[mode]}`} checked={p.memoryFor.includes(mode)}
            set={value=>patch({memoryFor:value?[...p.memoryFor,mode]:p.memoryFor.filter(m=>m!==mode)})}/>}
        {!cloudApp&&!android&&<><Toggle title="Windows app shortcuts" checked={p.appShortcuts} set={appShortcuts=>patch({appShortcuts})}/>
        <small>WOOD asks before opening Calculator, Notepad or Paint. The model cannot execute commands.</small></>}
        <button className="reset" onClick={()=>patch({instructions:'',guidance:[],temperature:defaults.temperature,maxTokens:defaults.maxTokens,
          history:defaults.history,memoryFor:[],appShortcuts:defaults.appShortcuts})}>Reset advanced options</button>
      </>}
    </div>
    {status && <div className="settings-status" role="status">{status}</div>}
    <div className="save-row"><small>{account.storage==='local'?'Stored on this device':'Profile syncs to Supabase'}</small><button className="pill accent" disabled={busy} onClick={apply}><Check size={17}/>Save changes</button></div>
  </div>
}
