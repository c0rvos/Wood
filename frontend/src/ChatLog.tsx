import type { Dispatch, RefObject, SetStateAction } from 'react'
import { FileSpreadsheet, FileText, ImagePlus, Presentation, X } from 'lucide-react'
import { Mascot } from './Pixels'
import { Picture } from './Creation'
import { Answer, ComparisonCards } from './Tools'
import { RunPanel, type Run, type WorkMode } from './Agent'
import { cloudApp, type Schema } from './assistant'
import { fileJob } from './jobs'
import type { LiveAnswer } from './chat'
import type { useLibrary } from './library'
import type { Panel } from './Panels'
import type { useVoice } from './VoiceControls'

type Send = (spoken?: string, mode?: WorkMode, retry?: Schema['Exchange']) => Promise<void>
type Props = {
  active: boolean
  work: WorkMode
  notify: (message: string) => void
  run: Run | null
  actionCard: Run | null
  pending: string
  deciding: boolean
  groups: Schema['Exchange'][][]
  draft: string
  live: LiveAnswer[]
  partial: string
  selection: Schema['Selection'] | undefined
  library: ReturnType<typeof useLibrary>
  failure: string
  imageMode: boolean
  log: RefObject<HTMLDivElement | null>
  voice: ReturnType<typeof useVoice>
  desktop: boolean
  localLearning: boolean
  openRun: (run: Run | null) => void
  setActionCard: Dispatch<SetStateAction<Run | null>>
  setDeciding: Dispatch<SetStateAction<boolean>>
  setFailure: Dispatch<SetStateAction<string>>
  setSnippet: Dispatch<SetStateAction<{ text: string; filename: string } | undefined>>
  show: Dispatch<SetStateAction<Panel | null>>
  write: Dispatch<SetStateAction<string>>
  markPrivate: Dispatch<SetStateAction<boolean>>
  pickJob: (next: string) => void
  send: Send
  openWood: (example?: { question: string; answer: string }) => void
  jobSettings: () => void
}

export function ChatLog(p: Props) {
  const {
    active, work, notify, run, actionCard, pending, deciding, groups, draft, live, partial,
    selection, library, failure, imageMode, log, voice, desktop, localLearning, openRun,
    setActionCard, setDeciding, setFailure, setSnippet, show, write, markPrivate, pickJob,
    send, openWood, jobSettings,
  } = p
  return <>
    {!active ? <div className="welcome">
      <Mascot greet={()=>notify('Hi, I’m WOOD! 🌱')}/>
      <h1>{work==='talk'?'What’s on your mind?':work==='plan'?'What’s the goal?':'What shall we build?'}</h1>
      {work==='talk'&&<div className="create-actions">
        {localLearning&&!cloudApp&&<button className="pill" onClick={()=>pickJob('image')}><ImagePlus/>Create photo</button>}
        <button className="pill" onClick={()=>pickJob('document')}><FileText/>Create document</button>
        <button className="pill" onClick={()=>pickJob('sheet')}><FileSpreadsheet/>Spreadsheet</button>
        <button className="pill" onClick={()=>pickJob('slides')}><Presentation/>Presentation</button>
      </div>}
    </div> :
    work!=='talk'?<div className="log agent-log">
      {pending?<div role="status">Preparing a proposal for review…</div>:
        run&&<RunPanel key={run.id} run={run} change={openRun} busy={deciding} wait={setDeciding} tasks={()=>show('tasks')}/>}
    </div>:
    <div className="log" ref={log} role="log" aria-live="polite">
      {groups.map(group=>{
        const turn=group[0]
        return <div className="turn" key={turn.turn_id}>
          <div className="user">{turn.question}
            {turn.provider!=='analysis'&&<button className="edit-message" aria-label="Edit prompt" title="Edit as a new message" disabled={!!pending} onClick={()=>{
              if(draft&&!confirm('Replace the current draft?'))return
              write(turn.question);pickJob(turn.provider==='image'?'image':fileJob(turn.label)??'auto')
              if(['ollama','magnitude'].includes(turn.provider))markPrivate(true)
            }}>Edit</button>}
          </div>
          {turn.provider==='image'?<Picture turn={turn} again={()=>void send(undefined,'talk',turn)}/>:
            group.length>1?<ComparisonCards saved={group} speak={desktop?voice.speak:undefined} teach={localLearning?openWood:undefined}/>:
            <Answer turn={turn} speak={desktop?voice.speak:undefined}
              openCode={turn.provider==='analysis'?undefined:(text,filename)=>{setSnippet({text,filename});show('developer')}}
              again={!pending&&turn.provider!=='analysis'&&turn.provider!=='local'?()=>void send(undefined,'talk',turn):undefined}
              teach={localLearning&&turn.provider!=='web'&&turn.provider!=='analysis'&&(turn.provider!=='local'||turn.label==='WOOD')?()=>openWood({question:turn.question,answer:turn.answer}):undefined}/>}
        </div>
      })}
      {actionCard&&<div className="agent-log">
        <RunPanel key={actionCard.id} run={actionCard} change={setActionCard} busy={deciding} wait={setDeciding} tasks={()=>show('tasks')}/>
      </div>}
      {pending && <><div className="user">{pending}</div>
        {live.length?<ComparisonCards live={live}/>:<div className="reply"><img src="/wood.png" alt="WOOD"/><div className="live-text">{partial||'Thinking…'}</div></div>}
      </>}
    </div>}
    {selection && active && work==='talk' && <div className="route-label">{selection.provider} / {selection.model} · {selection.reason}</div>}
    {library.unsaved && <div className="chat-error" role="alert">Not saved. {library.error}
      <button onClick={library.retry} disabled={library.loading}>Retry save</button></div>}
    {failure && <div className="chat-error" role="alert">{failure}
      <button onClick={()=>imageMode?jobSettings():show('mode')}>Models</button><button aria-label="Dismiss error" onClick={()=>setFailure('')}><X size={16}/></button></div>}
  </>
}
