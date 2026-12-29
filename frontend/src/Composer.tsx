import type { Dispatch, RefObject, SetStateAction } from 'react'
import { ArrowUp, ChevronDown, LayoutGrid, Mic, Paperclip, Square } from 'lucide-react'
import { ModeBar, type WorkMode } from './Agent'
import { ImageOptions, JobPicker } from './Creation'
import { accept, Attachments, hostedAnalysis, type Attachment } from './Attachments'
import type { Account } from './Account'
import { jobName } from './jobs'
import { modelName, modes, type Preferences, type Schema } from './assistant'
import type { useLibrary } from './library'
import type { Panel } from './Panels'
import { VoiceStrip, type useVoice } from './VoiceControls'

type Send = (spoken?: string, mode?: WorkMode, retry?: Schema['Exchange']) => Promise<void>
type Props = {
  work: WorkMode
  pending: string
  deciding: boolean
  reading: boolean
  files: Attachment[]
  choice: string
  prefs: Preferences
  shape: 'square' | 'landscape' | 'portrait'
  imageMode: boolean
  desktop: boolean
  account: Account
  privateDraft: boolean
  attachmentPrefs: Preferences
  comparing: boolean
  job: string
  displayJob: string
  chosen: Schema['CompareTarget'] | undefined
  localTools: boolean
  fileAnalysis: boolean
  listening: boolean
  unread: number
  draft: string
  mode: Preferences['mode']
  chooseMode: (mode: WorkMode) => void
  show: Dispatch<SetStateAction<Panel | null>>
  pickJob: (next: string) => void
  jobSettings: () => void
  attach: (files: File[]) => Promise<void>
  setFiles: Dispatch<SetStateAction<Attachment[]>>
  markPrivate: Dispatch<SetStateAction<boolean>>
  write: Dispatch<SetStateAction<string>>
  notify: (message: string) => void
  send: Send
  cancelResponse: (restore?: boolean) => void
  voice: ReturnType<typeof useVoice>
  dictation: { stop: () => void }
  input: RefObject<HTMLTextAreaElement | null>
  file: RefObject<HTMLInputElement | null>
  library: ReturnType<typeof useLibrary>
  resize: Dispatch<SetStateAction<'square' | 'landscape' | 'portrait'>>
}

export function Composer(p: Props) {
  const {
    work, pending, deciding, reading, files, choice, prefs, shape, imageMode, desktop,
    account, privateDraft, attachmentPrefs, comparing, job, displayJob, chosen, localTools,
    fileAnalysis, listening, unread, draft, mode, chooseMode, show, pickJob, jobSettings,
    attach, setFiles, markPrivate, write, notify, send, cancelResponse, voice, dictation,
    input, file, library, resize,
  } = p
  return <form className="composer" onSubmit={e=>{e.preventDefault(); void send()}}
    onDragOver={e=>{if(fileAnalysis)e.preventDefault()}}
    onDrop={e=>{e.preventDefault();void attach(Array.from(e.dataTransfer.files))}}>
    <ModeBar mode={work} disabled={!!pending||deciding||reading} choose={chooseMode} history={()=>show('runs')} lab={()=>show('developer')}>
      {work==='talk'&&!files.length&&<JobPicker p={prefs} choice={choice} choose={pickJob} settings={jobSettings} local={localTools} disabled={!!pending||reading||deciding}/>}
    </ModeBar>
    {imageMode&&<ImageOptions shape={shape} resize={resize} p={prefs} settings={jobSettings}/>}
    {work==='talk'&&job==='document'&&!files.length&&<small className="agent-hint">Your document will be available as a Word file and a PDF.</small>}
    {work==='talk'&&job==='sheet'&&!files.length&&<small className="agent-hint">Download tables as an Excel workbook.</small>}
    {work==='talk'&&job==='slides'&&!files.length&&<small className="agent-hint">Download your slides as an editable PowerPoint presentation.</small>}
    {desktop&&<VoiceStrip voice={voice} open={()=>show('voice')}/>}
    {work!=='talk'&&<small className="agent-hint">{work==='plan'?'Draft a plan. No tools run here.':'Review each action before it runs.'} Your selected model may receive the goal.</small>}
    {account.storage==='supabase' && work==='talk' && <div className="private-note">History syncs to Supabase</div>}
    {!!files.length&&<Attachments items={files} remove={i=>setFiles(files.filter((_,n)=>n!==i))} busy={!!pending||reading}
      remote={privateDraft?undefined:hostedAnalysis(attachmentPrefs)}/>}
    {comparing&&!files.length&&!imageMode&&job!=='search'&&<button type="button" className="compare-line" onClick={()=>show('mode')} disabled={!!pending}>
      {prefs.targets.map(t=><span key={`${t.provider}/${t.model}`} title={`${modes[t.provider]} / ${t.model}`}>
        {t.provider==='local'?modes.local:`${modes[t.provider]} / ${t.model}`}
      </span>)}
    </button>}
    {privateDraft && <div className="private-note">Local inference for this draft
      <button type="button" onClick={()=>{if(confirm('Allow this draft to use your approved hosted models?'))markPrivate(false)}}>Change</button></div>}
    <textarea ref={input} value={draft} readOnly={!!pending} aria-label="Message WOOD" rows={2} maxLength={8000}
      onPaste={e=>{if(fileAnalysis&&e.clipboardData.files.length){e.preventDefault();void attach(Array.from(e.clipboardData.files))}}}
      onChange={e=>write(e.target.value)} placeholder={listening?'Listening…':files.length?'Ask about these files or send to analyze…':imageMode?'Describe the subject, lighting and style…':
        work==='talk'&&choice==='sheet'?'Describe the columns and data for your spreadsheet…':work==='talk'&&choice==='slides'?'Describe the topic, audience and number of slides…':
        work==='talk'&&choice==='document'?'Describe the document and its audience…':work==='talk'&&choice==='search'?'Search the public web…':
        work==='talk'&&choice==='code'?'What should the code do?':work==='talk'?'Ask WOOD anything…':
        work==='plan'?'Plan a weekend trip…':'Add task: Buy tea tomorrow; list tasks'}
      onKeyDown={e=>{if(e.key==='Enter'&&(prefs.sendOnEnter||e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void send()}}}/>
    <div className="controls">
      <input ref={file} type="file" hidden multiple={fileAnalysis} accept={fileAnalysis?accept:'.txt,.md,.csv,.json,.py,.js,.jsx,.ts,.tsx,.css,.html,.java,.cpp,.rs,.go,.sql,.yaml,.yml'} onChange={async e=>{
        if(fileAnalysis){void attach(Array.from(e.target.files??[]));e.target.value='';return}
        const f=e.target.files?.[0];e.target.value=''
        if(!f)return
        if(f.size>32000||!/\.(txt|md|csv|json|py|jsx?|tsx?|css|html|java|cpp|rs|go|sql|ya?ml)$/i.test(f.name))return notify('Choose a small text or source code file.')
        try {
          const next=(draft+'\n'+await f.text()).trim()
          if(next.length>8000) return notify('The message limit is 8,000 characters.')
          markPrivate(true);write(next);input.current?.focus()
        } catch { notify('Could not read this file.') }
      }}/>
      <button type="button" className="icon attach" disabled={!!pending||reading} aria-label={fileAnalysis?'Attach files':'Insert text file'} title={fileAnalysis?'Analyze documents, images or code · up to 3 files, 8 MB':'Insert text file'} onClick={()=>file.current?.click()}><Paperclip/></button>
      <span className="divider"/>
      <button type="button" className="mode select-model" title={imageMode?'Image settings':comparing?'Compare models':chosen?`${jobName(displayJob,prefs)} · ${chosen.model}`:modelName(prefs)} onClick={()=>imageMode||chosen&&!comparing?jobSettings():show('mode')}>
        <span className="dot"/><span>{imageMode?'Image':comparing&&job!=='search'&&!files.length?`Compare · ${prefs.targets.length}`:chosen&&(!(privateDraft||prefs.localOnly)||['ollama','magnitude'].includes(chosen.provider))?chosen.model:prefs.auto?'Auto':modes[mode]}</span><ChevronDown size={15}/></button>
      {work==='talk'&&<button type="button" className="mode tools" aria-label="Assistant tools" onClick={()=>show('tools')}><LayoutGrid size={16}/><span>Tools{unread?' •':''}</span></button>}
      <div className="grow"/>
      <button type="button" className={`${desktop?'mode':'icon'} mic ${listening||voice.running?'live':''}`} aria-label={listening?'Stop listening':'Voice input'} title={desktop?'Voice controls · Ctrl+Shift+Space':'Voice controls'} onClick={()=>listening ? dictation.stop() : show('voice')}><Mic/>{desktop&&'Voice'}</button>
      {pending ? <button key="stop" type="button" className="icon accent send" aria-label="Stop response" onClick={e=>{
        e.preventDefault();voice.stop();cancelResponse()
      }}><Square fill="currentColor"/></button> :
      <button type="submit" className="icon accent send" aria-label="Send message" disabled={reading||deciding || listening || library.loading || library.unsaved || (!draft.trim()&&!files.length)}><ArrowUp/></button>}
    </div>
  </form>
}
