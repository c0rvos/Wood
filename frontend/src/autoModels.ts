import {hosted, looksSecret, readyAuto, type Capabilities, type Hosted, type Preferences, type Schema} from './assistant'

type Candidate = Schema['Candidate']
type Target = Schema['CompareTarget']
const id = (t:Target)=>`${t.provider}/${t.model}`
const local = (t:Target)=>t.provider==='ollama'||t.provider==='magnitude'||t.provider==='local'

function candidate(provider:Hosted,model:string):Candidate {
  const preset=readyAuto.find(t=>t.provider===provider&&t.model===model)
  if(preset)return preset
  const capabilities:Candidate['capabilities']=['chat']
  if(/cod(e|ing)|devstral|qwen.*(?:coder|3\.8)/i.test(model))capabilities.push('coding')
  if(/reason|think|deepseek-r1|gpt-oss/i.test(model))capabilities.push('reasoning')
  if(/gemini|long|128k|1m-context/i.test(model))capabilities.push('long_context')
  return {provider,model,capabilities,priority:5}
}

// Derive routes from current credentials without saving discovered models as user preferences.
export function autoPreferences(p:Preferences,caps?:Capabilities):Preferences {
  if(!caps)return p
  const free=new Set(caps.free_models)
  const available=(t:Target)=>{
    if(local(t))return true
    const provider=t.provider as Hosted
    if(p.localOnly||!caps.keys[provider]||caps.keys[provider]==='missing'||caps.manual_models.includes(id(t)))return false
    if(provider==='custom'&&!caps.custom_endpoint||provider==='cloudflare'&&!caps.cloudflare_configured)return false
    if(!/^[\w.:/@-]{1,180}$/.test(t.model)||looksSecret(t.model)||/embed|rerank|whisper|speech|audio|tts|image|video|guard|diffusion|flux/i.test(t.model))return false
    if(provider==='openrouter')return t.model==='openrouter/free'||t.model.endsWith(':free')
    return caps.free_configurable.includes(provider)&&free.has(id(t))
  }
  const jobs=Object.fromEntries(Object.entries(p.jobs).filter(([,t])=>available(t)))
  const autoModels=p.autoModels.filter(t=>local(t)).slice(0,12)
  const groups=new Map<Hosted,Candidate[]>()
  const seen=new Set<string>()
  function add(t:Candidate){
    if(local(t)||seen.has(id(t))||!available(t))return
    seen.add(id(t))
    const provider=t.provider as Hosted
    if(!groups.has(provider))groups.set(provider,[])
    groups.get(provider)!.push(t)
  }
  p.autoModels.forEach(add)
  for(const provider of Object.keys(hosted) as Hosted[]){
    if(p.models[provider])add(candidate(provider,p.models[provider]))
  }
  add(candidate('openrouter','openrouter/free'))
  for(const entry of free){
    const slash=entry.indexOf('/')
    const provider=entry.slice(0,slash) as Hosted
    if(slash>0&&Object.hasOwn(hosted,provider))add(candidate(provider,entry.slice(slash+1)))
  }
  // Keep a large catalog from crowding out every other provider in the 12-slot request.
  for(const pool of groups.values())pool.sort((a,b)=>(a.priority??5)-(b.priority??5))
  for(let i=0;i<12&&autoModels.length<12;i++){
    for(const pool of groups.values()){
      if(pool[i]&&autoModels.length<12)autoModels.push(pool[i])
    }
  }
  return {...p,jobs,autoModels}
}
