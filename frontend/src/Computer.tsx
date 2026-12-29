import { useEffect, useRef, useState } from 'react'
import {
  Archive, ArchiveRestore, ArrowDown, ArrowLeft, ArrowUp, ChevronRight, Download, FilePlus2,
  FileText, FolderOpen, Globe, ImagePlus, Monitor, RefreshCw, ScanText, Search, Smartphone, X,
} from 'lucide-react'
import { api, apps, type AppName, type ComputerTab, type Schema } from './assistant'
import { DesktopHelper } from './Settings'
import { Remote, mediaLabels } from './Remote'
import './computer.css'

const tabs={Desktop:Monitor,Screen:ScanText,Files:FolderOpen,Browser:Globe,Remote:Smartphone}
type Attach={attach:(text:string)=>void}
type DesktopProps={launch:(name:AppName)=>void;allowApps:boolean}
const base='v1/computer/'

export default function Computer({initial,allowApps,launch,attach}:DesktopProps&Attach&{initial:ComputerTab}) {
  const [tab,select]=useState(initial)
  const panel=useRef<HTMLDivElement>(null)
  function change(name:ComputerTab) {
    if(name===tab)return
    if(panel.current?.querySelector('[data-unsaved=true]')&&!confirm('Discard unsaved changes?'))return
    select(name)
  }
  return <div className="computer preferences" ref={panel}>
    <div className="tabbar">
      {(Object.keys(tabs) as ComputerTab[]).map(name=>{
        const Icon=tabs[name]
        return <button key={name} aria-pressed={name===tab} onClick={()=>change(name)}><Icon/>{name}</button>
      })}
    </div>
    <div key={tab} className="settings-body">
      {tab==='Desktop'&&<Desktop allowApps={allowApps} launch={launch}/>}
      {tab==='Screen'&&<Screen attach={attach}/>}
      {tab==='Files'&&<Files attach={attach}/>}
      {tab==='Browser'&&<Research attach={attach}/>}
      {tab==='Remote'&&<Remote/>}
    </div>
  </div>
}

function useAction() {
  const [busy,setBusy]=useState(false)
  const [error,fail]=useState('')
  const [message,tell]=useState('')
  async function run(fn:()=>Promise<void>) {
    if(busy)return
    setBusy(true);fail('');tell('')
    try {await fn()} catch(e){fail((e as Error).message)}
    finally{setBusy(false)}
  }
  const status=error?<p role="alert">{error}</p>:message?<p role="status">{message}</p>:null
  return {busy,run,status,tell}
}

type AppWindow={handle:number;pid:number;app:string;minimized:boolean}
function Desktop({allowApps,launch}:DesktopProps) {
  const [windows,list]=useState<AppWindow[]>([])
  const {busy,run,status,tell}=useAction()
  async function refresh(){list(await api<AppWindow[]>(base+'windows'))}
  useEffect(()=>{if(allowApps)void run(refresh)},[allowApps])
  function adjust(w:AppWindow,action:Schema['WindowAction']['action']) {
    if(!confirm(`Allow WOOD to ${action} ${w.app} on this PC?`))return
    void run(async()=>{
      await api(base+'windows',{action,handle:w.handle,pid:w.pid,confirmed:true})
      tell(`Asked Windows to ${action} ${w.app}.`);await refresh()
    })
  }
  return <>
    <DesktopHelper/>
    {status}
    {allowApps?<>
      <div className="setting-label">Open on this PC</div>
      <div className="pc-actions">{(Object.keys(apps) as AppName[]).map(key=>
        <button key={key} className="pill" onClick={()=>launch(key)}>{apps[key]}</button>)}</div>
      <div className="pc-heading"><div className="setting-label">Supported windows</div>
        <button className="icon" aria-label="Refresh windows" disabled={busy} onClick={()=>run(refresh)}><RefreshCw/></button></div>
      {!windows.length&&<small>No supported windows found. Open an app above, then refresh.</small>}
      {windows.map(w=><div className="row" key={w.handle}>
        <div className="grow">{w.app}<small>#{w.handle}{w.minimized?' · Minimized':''}</small></div>
        <div className="pc-actions">{(['minimize','restore','maximize'] as const).map(a=>
          <button className="pill" key={a} disabled={busy} onClick={()=>adjust(w,a)}>{a[0].toUpperCase()+a.slice(1)}</button>)}</div>
      </div>)}
    </>:<p>Enable Windows app shortcuts in Advanced settings to manage apps.</p>}
    <div className="setting-label">Windows media</div>
    <div className="pc-actions">{Object.entries(mediaLabels).map(([action,label])=>
      <button className="pill" key={action} disabled={busy} onClick={()=>run(async()=>{
        await api(base+'media',{action,confirmed:true});tell(`Sent “${label}” to Windows.`)
      })}>{label}</button>)}</div>
    <small>Media buttons act immediately on this PC.</small>
  </>
}

type Analysis={width:number;height:number;colors:string[];text:string;ocr:'ok'|'private'|'unavailable'}
function snapshot(source:CanvasImageSource,width:number,height:number) {
  const scale=Math.min(1,2560/Math.max(width,height))
  const canvas=document.createElement('canvas')
  canvas.width=Math.round(width*scale);canvas.height=Math.round(height*scale)
  const ctx=canvas.getContext('2d')!
  ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height)
  ctx.drawImage(source,0,0,canvas.width,canvas.height)
  for(const quality of [.94,.82,.65,.45]) {
    const url=canvas.toDataURL('image/jpeg',quality)
    if(url.length<1800000&&url.startsWith('data:image/jpeg'))return url
  }
  throw Error('Choose a smaller image or window.')
}

function Screen({attach}:Attach) {
  const [frame,preview]=useState('')
  const [result,show]=useState<Analysis>()
  const file=useRef<HTMLInputElement>(null)
  const {busy,run,status}=useAction()
  const stream=useRef<MediaStream|null>(null)
  const active=useRef(true)
  function stop(){stream.current?.getTracks().forEach(t=>t.stop());stream.current=null}
  useEffect(()=>{active.current=true;return ()=>{active.current=false;stop()}},[])
  async function capture(){
    if(!navigator.mediaDevices?.getDisplayMedia)throw Error('Screen sharing is unavailable here. Select an image instead.')
    try {
      stream.current=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false})
      if(!active.current)return
      const video=document.createElement('video')
      video.muted=true;video.srcObject=stream.current
      await Promise.race([video.play(),new Promise((_,reject)=>{
        setTimeout(()=>reject(Error('Capture timed out. Select an image instead.')),5000)
      })])
      preview(snapshot(video,video.videoWidth,video.videoHeight));show(undefined)
    } catch(e) {
      if((e as Error).name!=='NotAllowedError')throw e
    } finally {stop()}
  }
  async function load(image:File) {
    if(image.size>12*1024*1024||!['image/jpeg','image/png'].includes(image.type))throw Error('Choose a PNG or JPEG up to 12 MB.')
    const bitmap=await createImageBitmap(image)
    try {preview(snapshot(bitmap,bitmap.width,bitmap.height));show(undefined)}
    finally {bitmap.close()}
  }
  return <>
    <p>Pick a window, tab or screen for one snapshot. Sharing stops after capture. Review the preview before running Windows text recognition.</p>
    <div className="pc-actions">
      <button className="pill" disabled={busy} onClick={()=>run(capture)}><Monitor/>Pick screen</button>
      <input type="file" ref={file} aria-label="Screen image" hidden accept="image/png,image/jpeg" onChange={e=>{
        const image=e.target.files?.[0];e.target.value=''
        if(image)void run(()=>load(image))
      }}/>
      <button className="pill" disabled={busy} onClick={()=>file.current?.click()}><ImagePlus/>Choose image</button>
      {frame&&<button className="pill" disabled={busy} onClick={()=>{preview('');show(undefined)}}>Clear</button>}
    </div>
    {status}
    {frame&&<>
      <img className="frame" alt="Snapshot preview" src={frame}/>
      {!result&&<button className="wide accent" disabled={busy} onClick={()=>run(async()=>{
        show(await api<Analysis>(base+'analyze',{image:frame.split(',')[1]}))
      })}><ScanText/>{busy?'Reading…':'Analyze locally'}</button>}
      <small>The image stays on this PC. WOOD does not save it.</small>
    </>}
    {result&&<>
      <div className="pc-actions palette">{result.width} × {result.height}
        {result.colors.map(color=><i key={color} style={{background:color}} title={color}/>)}</div>
      {result.text?<Extract text={result.text} label="Recognized text" attach={attach}/>:<p>{
        result.ocr==='unavailable'?'Windows OCR is unavailable. Check the installed language packs.':
        result.ocr==='private'?'Text hidden because it may contain credentials.':'No text detected. Try a closer view.'
      }</p>}
    </>}
  </>
}

function Extract({text,label,attach}:Attach&{text:string;label:string}) {
  const [draft,edit]=useState(text)
  useEffect(()=>edit(text),[text])
  return <>
    <label>{label}<textarea value={draft} onChange={e=>edit(e.target.value)}/></label>
    <small>Review the text first. Inserting it sets your draft to local inference.</small>
    <button className="pill" disabled={!draft.trim()} onClick={()=>attach(draft)}>Insert into draft</button>
  </>
}

type Entry={name:string;size:number;version:string;archived:boolean}
type Document=Partial<Entry>&{name:string;text:string}
function Files({attach}:Attach) {
  const [items,list]=useState<Entry[]>([])
  const [archived,toggle]=useState(false)
  const [draft,edit]=useState<Document>()
  const [saved,remember]=useState('')
  const dirty=!!draft&&(draft.version?draft.text!==saved:!!(draft.name||draft.text))
  const [target,rename]=useState('')
  const {busy,run,status,tell}=useAction()
  const url=base+'files'
  const visible=items.filter(f=>f.archived===archived)
  async function refresh(){list(await api<Entry[]>(url))}
  useEffect(()=>{void run(refresh)},[])
  async function apply(action:Schema['FileAction']['action'],item:Entry|Document) {
    if(action==='read'){
      const data=await api<Document>(url,{action,name:item.name})
      edit(data);remember(data.text);rename('');return
    }
    const name=item.name.trim()
    const destination=action==='rename'||action==='copy'?target.trim():''
    if(!confirm(`${action[0].toUpperCase()+action.slice(1)} “${name}”${destination?` as “${destination}”`:''}?`))return
    await api(url,{action,name,version:item.version,target:destination,confirmed:true,
      text:(action==='create'||action==='save')&&'text' in item?item.text:''})
    edit(undefined);tell('Workspace updated.');await refresh()
  }
  function download(doc:Document) {
    const link=document.createElement('a')
    link.href=URL.createObjectURL(new Blob([doc.text],{type:'text/plain;charset=utf-8'}))
    link.download=doc.name;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  return <>
    <p>WOOD workspace · UTF-8 text up to 128 KiB. Supported: .txt, .md, .csv and .json.</p>
    {status}
    {draft?<>
      <label>File name<input disabled={!!draft.version} maxLength={100} placeholder="notes.md" value={draft.name}
        onChange={e=>edit({...draft,name:e.target.value})}/></label>
      <label>Contents<textarea data-unsaved={dirty} className="file-editor" maxLength={131072} value={draft.text}
        onChange={e=>edit({...draft,text:e.target.value})}/></label>
      <div className="pc-actions">
        <button disabled={busy||!draft.name.trim()} className="pill accent" onClick={()=>run(()=>apply(draft.version?'save':'create',draft))}>
          {draft.version?'Save changes':'Create file'}</button>
        <button className="pill" disabled={busy} onClick={()=>{if(!dirty||confirm('Discard unsaved changes?'))edit(undefined)}}>Cancel</button>
        {draft.version&&<button className="pill" onClick={()=>download(draft)}><Download/>Download</button>}
        {draft.text&&<button className="pill" onClick={()=>{if(!dirty||confirm('Move the unsaved text to your chat draft and close this editor?'))attach(draft.text)}}>Insert into draft</button>}
      </div>
      {draft.version&&<>
        <label>New file name<input maxLength={100} value={target} onChange={e=>rename(e.target.value)}/></label>
        <div className="pc-actions">{(['rename','copy'] as const).map(a=>
          <button key={a} disabled={busy||dirty||!target.trim()} className="pill" onClick={()=>run(()=>apply(a,draft))}>{a==='rename'?'Rename':'Copy'}</button>)}</div>
        <small>Copy and rename use the saved version. Save your edits first.</small>
      </>}
    </>:<>
      <div className="pc-actions">
        {!archived&&<button className="pill accent" disabled={busy} onClick={()=>edit({name:'',text:''})}><FilePlus2/>New file</button>}
        <button className="pill" disabled={busy} onClick={()=>toggle(!archived)}>{archived?<FolderOpen/>:<Archive/>}{archived?'Workspace':'Archive'}</button>
        <button className="icon" aria-label="Refresh files" disabled={busy} onClick={()=>run(refresh)}><RefreshCw/></button>
      </div>
      {visible.length===0&&<p className="empty">{archived?'The archive is empty.':'No files yet.'}</p>}
      {visible.map(item=><div className="row" key={item.name}>
        <button disabled={busy||archived} className="grow left" onClick={()=>run(()=>apply('read',item))}><FileText/>{item.name}</button>
        <small>{item.size.toLocaleString()} B</small>
        <button className="icon" aria-label={archived?'Restore file':'Archive file'} title={archived?'Restore':'Archive'}
          disabled={busy} onClick={()=>run(()=>apply(archived?'restore':'archive',item))}>{archived?<ArchiveRestore/>:<Archive/>}</button>
      </div>)}
      <small>Archive moves a file out of the workspace. Restore it at any time.</small>
    </>}
  </>
}

type Page={title:string;url:string;text:string;links:{url:string;label:string}[]}
function Research({attach}:Attach) {
  const [session]=useState(()=>crypto.randomUUID())
  const [query,type]=useState('')
  const [site,choose]=useState('python')
  const [page,setPage]=useState<Page>()
  const {busy,run,status,tell}=useAction()
  const started=useRef(false)
  const url=base+'browser'
  useEffect(()=>()=>{if(started.current)void api(url,{session,action:'close'}).catch(()=>{})},[session])
  function browse(action:Schema['BrowserAction']['action'],link?:string){
    void run(async()=>{
      started.current=true
      const data=await api<Page>(url,{session,action,link,...(action==='search'?{query,site}:{})})
      if(action==='close'){started.current=false;setPage(undefined);tell('Browser closed.')}
      else setPage(data)
    })
  }
  return <>
    <p>Search public reference sites in a separate, visible Edge or Chrome window. Queries go to the selected site. Leave this tab to close the session.</p>
    <form onSubmit={e=>{e.preventDefault();browse('search')}}>
      <label>Reference site<select value={site} disabled={busy} onChange={e=>choose(e.target.value)}>
        <option value="python">Python documentation</option><option value="mdn">MDN Web Docs</option>
      </select></label>
      <div className="field-line">
        <input required aria-label="Search reference site" maxLength={200} placeholder="Search public pages" value={query} onChange={e=>type(e.target.value)}/>
        <button disabled={busy||!query.trim()}><Search/>{busy?'Working…':'Search'}</button>
      </div>
    </form>
    {status}
    {page&&<>
      <div className="pc-actions">
        <button className="pill" disabled={busy} onClick={()=>browse('back')}><ArrowLeft/>Back</button>
        <button className="pill" disabled={busy} onClick={()=>browse('up')}><ArrowUp/>Up</button>
        <button className="pill" disabled={busy} onClick={()=>browse('down')}><ArrowDown/>Down</button>
        <button className="pill" disabled={busy} onClick={()=>browse('read')}><RefreshCw/>Read</button>
        <button className="pill" disabled={busy} onClick={()=>browse('close')}><X/>End</button>
      </div>
      <strong>{page.title}</strong><small>{page.url}</small>
      <Extract text={page.text} label="Page text · first 6,000 characters" attach={attach}/>
      {page.links.length>0&&<div className="setting-label">Follow a link</div>}
      {page.links.map(l=><button key={l.url} title={l.url} className="option" disabled={busy} onClick={()=>browse('follow',l.url)}>
        <span className="grow">{l.label}<small>{new URL(l.url).hostname}</small></span><ChevronRight/></button>)}
    </>}
  </>
}
