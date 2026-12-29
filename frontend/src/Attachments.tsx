import {FileText, X} from 'lucide-react'
import {api, modes, type Preferences, type Schema} from './assistant'
import {generation} from './chat'

export const accept='.pdf,.docx,.xlsx,.pptx,.png,.jpg,.jpeg,.webp,.txt,.md,.csv,.tsv,.json,.log,.xml,.html,.css,.js,.mjs,.jsx,.ts,.tsx,.py,.java,.cpp,.c,.cs,.h,.rs,.go,.sql,.yaml,.yml,.toml,.rb,.php,.sh,.kt,.swift'
export type Attachment=Schema['Upload'] & {size:number;preview?:string}

export async function loadFiles(files:File[],current:Attachment[]) {
  if(current.length+files.length>3||[...files,...current].reduce((n,f)=>n+f.size,0)>8_000_000)
    throw Error('Attach up to three files, 8 MB total.')
  return Promise.all(files.map(file=>new Promise<Attachment>((resolve,reject)=>{
    const ext=file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
    if(!accept.split(',').includes(ext)||!file.size||file.name.length>180)
      return reject(Error('Choose a nonempty document, image, UTF-8 text or code file.'))
    const reader=new FileReader()
    reader.onerror=()=>reject(Error('Could not read this file.'))
    reader.onload=()=>{
      const data=String(reader.result).split(',')[1]
      const preview=/^\.(png|jpe?g|webp)$/.test(ext)?`data:image/${ext.slice(1)};base64,${data}`:undefined
      resolve({name:file.name,size:file.size,data,preview})
    }
    reader.readAsDataURL(file)
  })))
}

export function Attachments({items,remove,busy,remote}:{items:Attachment[];remove:(i:number)=>void;busy:boolean;remote?:string}) {
  return <div className="attached">
    {items.map((f,i)=><button key={i} type="button" disabled={busy} aria-label={`Remove ${f.name}`} onClick={()=>remove(i)}>
      {f.preview?<img alt="" src={f.preview}/>:<FileText size={18}/>}<span>{f.name}</span><X size={14}/>
    </button>)}
    <small>{remote?`Ask before sharing with ${remote}`:'Local analysis'} · Excerpts only · Replies saved in history</small>
  </div>
}

export function hostedAnalysis(p:Preferences) {
  return !p.auto&&!p.localOnly&&!['local','magnitude','ollama'].includes(p.mode)?modes[p.mode]:undefined
}

export async function analyze(files:Attachment[],question:string,p:Preferences,signal:AbortSignal,share:boolean) {
  const prefs=hostedAnalysis(p)&&!share?{...p,mode:'local' as const}:p
  const body:Schema['Analysis']={files:files.map(({name,data})=>({name,data})),share,
    request:generation(question,prefs,[],[],!share)}
  return api<{answer:string;label:string}>('v1/analyze',body,signal)
}
