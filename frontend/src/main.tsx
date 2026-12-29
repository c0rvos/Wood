import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Bell, CalendarDays, Check, ChevronDown, History as HistoryIcon, Image as ImageIcon,
  Plus, Settings, X, AudioLines, VolumeX, PanelLeft,
} from 'lucide-react'
import { Pixel, type Shortcut } from './Pixels'
import { Dialog, History, TaskPanel, MemoryPanel, shortcuts } from './Panels'
import { RunHistory, type WorkMode } from './Agent'
import { Personal, useReminders } from './Personal'
import { playLake, scenes, useSaved, useTimer, type Item, type Scene } from './local'
import { api, apps, preferences, withReadyLineup, type ComputerTab, type Preferences, type Schema, type AppName } from './assistant'
import { groupAnswers, type LiveAnswer } from './chat'
import { autoPreferences } from './autoModels'
import { discoverLocal, nextJob, routeFor, targetFor } from './jobs'
import { AccountGate, type Account } from './Account'
import { useLibrary } from './library'
import { PhoneLink, useMobile } from './Mobile'
import { Sidebar } from './Sidebar'
import { cloudApp } from './assistant'
import {android} from './android'
import { Tools } from './Tools'
import { Recognition } from './voice'
import { desktop, useVoice, VoicePanel } from './VoiceControls'
import { useAttachments } from './useAttachments'
import { useChatSender } from './useChatSender'
import { useDictation } from './useDictation'
import { usePanels } from './usePanels'
import { useRunModes } from './useRunModes'
import { ChatLog } from './ChatLog'
import { Composer } from './Composer'
import '@fontsource-variable/dm-sans'
import '@fontsource-variable/fraunces'
import './style.css'
import './preferences.css'
import './desktop.css'
import './creation.css'

const Computer=lazy(()=>import('./Computer'))
const Developer=lazy(()=>import('./Developer'))
const Workflows=lazy(()=>import('./Workflows'))
const WoodLocal=lazy(()=>import('./WoodLocal'))
const SettingsPanel=lazy(()=>import('./Settings').then(m=>({default:m.SettingsPanel})))

function App({account}:{account:Account}) {
  const [scene, setScene] = useSaved<Scene>('scene','lake')
  const [motion, setMotion] = useSaved('motion', true)
  const [compact, setCompact] = useSaved('compact-sidebar',false)
  const [work,setWork]=useState<WorkMode>('talk')
  const library=useLibrary()
  const {turns,current}=library
  const groups=useMemo(()=>groupAnswers(turns),[turns])
  const input=useRef<HTMLTextAreaElement|null>(null)
  const {panel,show}=usePanels({desktop,input})
  const [lesson,teach]=useState<{question:string;answer:string}>()
  const localLearning=account.storage==='local'
  const localTools=localLearning&&!cloudApp
  function openWood(example?:{question:string;answer:string}){
    teach(example);show('wood')
  }
  const [computerTab,setComputerTab]=useState<ComputerTab>('Desktop')
  const [notice, notify] = useState('')
  const reminders=useReminders(notify)
  const [unread,setUnread]=useState(0)
  const [routineGoal,describeRoutine]=useState('')
  const [team,setTeam]=useSaved<'solo'|'auto'|'always'>('team','auto')
  const [interpret,enableInterpret]=useSaved('interpret',true)
  useEffect(()=>{
    let active=true
    const sync=()=>api<{count:number}>('v1/workflows/unread').then(({count})=>{
      if(active)setUnread(count)
    }).catch(()=>{})
    void sync()
    const interval=window.setInterval(sync,30000)
    return ()=>{active=false;clearInterval(interval)}
  },[])
  const seen=useRef(0)
  useEffect(()=>{
    if(unread>seen.current)notify('A routine finished. Open Tools → Workflows → Inbox.')
    seen.current=unread
  },[unread])
  const [linked,link]=useState<Item>()
  const [lookup,searchNotes]=useState('')
  function schedule(item?:Item) {link(item);show('calendar')}
  const [devicePrefs, saveDevice] = useSaved<Partial<Preferences>>('preferences', {})
  const [migrateJobs] = useState(()=>{
    try { return localStorage.getItem('wood:ready-jobs-v1')!=='1' } catch { return false }
  })
  const [providers,setProviders]=useState(account.providers)
  const [savedPrefs, setPrefs] = useState(()=>{
    const base=migrateJobs?withReadyLineup(devicePrefs):devicePrefs
    const initial=preferences({...base,...(account.profile??{})})
    return {...initial,models:{...initial.models,...account.providers?.models}}
  })
  const prefs=useMemo(()=>autoPreferences(savedPrefs,providers),[savedPrefs,providers])
  useEffect(()=>{
    if(!migrateJobs)return
    try { localStorage.setItem('wood:ready-jobs-v1','1') } catch { return }
    saveDevice(withReadyLineup(devicePrefs))
  },[])
  const [privateDraft,markPrivate]=useState(false)
  const [pending,setPending]=useState('')
  const [failure,setFailure]=useState('')
  const fileAnalysis=localLearning&&!cloudApp&&work==='talk'
  const {files,setFiles,reading,attach}=useAttachments({enabled:fileAnalysis,pending:!!pending,setFailure})
  const [choice,chooseJob]=useState('auto')
  const [shape,resize]=useState<'square'|'landscape'|'portrait'>('square')
  const [advancedFirst,setAdvanced]=useState(false)
  const [snippet,setSnippet]=useState<{text:string;filename:string}>()
  useEffect(()=>{if(panel!=='developer')setSnippet(undefined)},[panel])
  const [installed,install]=useState<Schema['CompareTarget'][]>([])
  useEffect(()=>{if(!panel)setAdvanced(false)},[panel])
  useEffect(()=>{
    if(localTools&&prefs.auto)void discoverLocal().then(install)
  },[localTools,prefs.auto])
  function jobSettings(){setAdvanced(true);show('settings')}
  function pickJob(next:string){chooseJob(next);requestAnimationFrame(()=>input.current?.focus())}
  const fileJob=files.some(f=>!!f.preview)?'vision':'files'
  const attachmentPrefs=routeFor(fileJob,prefs,privateDraft)
  const automatic=useMemo(()=>{
    if(!prefs.auto||!localTools)return prefs
    const local=installed.filter(t=>t.provider==='magnitude').slice(0,6)
      .map(t=>({provider:'magnitude' as const,model:t.model,priority:0,capabilities:['chat' as const]}))
    if(!local.length)return prefs
    const seen=new Set(local.map(t=>t.provider+'/'+t.model))
    return {...prefs,autoModels:[...local,...prefs.autoModels.filter(t=>!seen.has(t.provider+'/'+t.model))].slice(0,12)}
  },[installed,prefs,localTools])
  const [partial,streamText]=useState('')
  const [live,setLive]=useState<LiveAnswer[]>([])
  const comparing=prefs.compare&&work==='talk'
  const [selection,selected]=useState<Schema['Selection']>()
  const [target, setTarget] = useState<AppName>('calculator')
  const [returnToDesktop,backToDesktop]=useState(false)
  const {run,setRun,actionCard,setActionCard,deciding,setDeciding,chooseMode,openRun}=useRunModes({
    work,setWork,hasFiles:!!files.length,pending:!!pending,notify,setFailure,
    clearSelection:()=>selected(undefined),show,
  })
  const { mode } = prefs
  const [draft, write] = useState('')
  const [recentJob,rememberJob]=useState<{id:string;kind:string}>()
  const last=turns.at(-1)
  const priorJob=recentJob&&recentJob.id===last?.turn_id?recentJob.kind:undefined
  const job=nextJob(draft,choice,prefs,last,priorJob)
  const displayJob=work!=='talk'?'agent':files.length?fileJob:job
  const chosen=targetFor(displayJob,prefs)
  const imageMode=work==='talk'&&!files.length&&job==='image'&&localTools
  const phone=useMobile((desktop||!!android)&&localLearning,panel==='mobile',!!pending||library.loading||library.unsaved,library.synchronize)
  useEffect(()=>{
    if(!android)return
    const dictated=(event:Event)=>write(old=>(old+' '+(event as CustomEvent<string>).detail).trim().slice(0,8000))
    window.addEventListener('wood-dictated',dictated)
    return ()=>window.removeEventListener('wood-dictated',dictated)
  },[])
  const [audio, setAudio] = useState(false)
  const timer = useTimer()
  const stopAudio = useRef<()=>void>(undefined)
  const request = useRef<AbortController|null>(null)
  const file = useRef<HTMLInputElement>(null)
  const log = useRef<HTMLDivElement>(null)
  const dictation=useDictation({show,write,notify})
  const listening=dictation.listening
  useEffect(()=>{
    const el=input.current
    if(!el)return
    el.style.height=''
    if(draft&&el.scrollHeight>el.clientHeight+2)el.style.height=`${Math.min(el.scrollHeight+3,Math.max(86,innerHeight*.23))}px`
  },[draft,work,turns.length])
  const active = (work==='talk'?!!turns.length||!!actionCard:!!run) || !!pending
  const voiceBlocked=deciding||library.loading||library.unsaved
  const voiceRef=useRef<ReturnType<typeof useVoice>|null>(null)
  const {send,cancelResponse,abortRequest}=useChatSender({
    library,account,turns,current,draft,pending,files,reading,listening,work,actionCard,deciding,
    choice,recentJob,prefs,automatic,privateDraft,localLearning,localTools,shape,team,interpret,timer,
    request,input,voiceRef,setPrefs,saveDevice:device=>saveDevice({...device,jobs:savedPrefs.jobs,autoModels:savedPrefs.autoModels}),
    setFailure,show,notify,openRun,setWork,setRun,setActionCard,
    setPending,write,streamText,setLive,selected,markPrivate,chooseJob,rememberJob,setFiles,setComputerTab,
    openWood,schedule,openHistory,launch,jobSettings,describeRoutine,searchNotes,
  })
  const voice=useVoice({
    pending:!!pending,blocked:voiceBlocked,panel,draft,work,run,last:turns.at(-1)?.answer??'',
    write,notify,choose:chooseMode,send,close:()=>show(null),cancel:cancelResponse,
  })
  voiceRef.current=voice
  useEffect(()=>()=>{request.current?.abort()},[])

  function launch(app:AppName) {
    backToDesktop(panel==='computer')
    setTarget(app)
    show('launch')
  }
  function closePanel() {
    if(panel==='workflows')describeRoutine('')
    if(panel==='launch'&&returnToDesktop){setComputerTab('Desktop');show('computer')}
    else show(null)
  }
  function insertPrivate(text:string) {
    if(pending||deciding){alert('Wait for the current response to finish before inserting text.');return}
    const next=(draft+'\n'+text).trim()
    if(next.length>(work==='talk'?8000:6000)){alert('This text is too long for the current draft.');return}
    write(next);markPrivate(true);show(null);requestAnimationFrame(()=>input.current?.focus())
  }
  useEffect(()=>{
    const onKey = (e: KeyboardEvent) => {
      if(desktop&&e.ctrlKey&&e.shiftKey&&e.code==='KeyD'&&!document.querySelector('dialog')){
        e.preventDefault();show('developer')
      }
      if(desktop&&e.ctrlKey&&e.shiftKey&&e.code==='Space'&&!document.querySelector('dialog')){
        e.preventDefault();show('voice')
      }
      if (e.key==='/' && !document.querySelector('dialog') && document.activeElement!==input.current) {
        e.preventDefault(); input.current?.focus()
      }
      if (e.key==='Escape') dictation.stop()
    }
    const storageError = () => notify('Browser storage unavailable. Changes may not persist.')
    window.addEventListener('keydown', onKey)
    window.addEventListener('storage-full', storageError)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('storage-full', storageError)
      stopAudio.current?.()
    }
  },[])
  useEffect(()=>{
    if(!notice) return
    const timeout = setTimeout(()=>notify(''), 3800)
    return ()=>clearTimeout(timeout)
  },[notice])
  useEffect(()=>{
    if(log.current) log.current.scrollTop=log.current.scrollHeight
  },[turns.length,pending,current,failure,partial,live.length,actionCard])
  useEffect(()=>{
    document.title = timer.running ? timer.label+' · WOOD' : 'WOOD · Personal assistant'
  },[timer.label,timer.running])
  useEffect(()=>{
    if(timer.finished) notify('Focus complete. Time for a break!')
  },[timer.finished])

  async function switchChat(id='') {
    if(library.loading||deciding||reading)return
    voice.stop()
    abortRequest()
    dictation.stop()
    setPending('');streamText('');setLive([])
    if(!await library.open(id))return
    setWork('talk');setRun(null);setActionCard(null)
    chooseJob('auto')
    write('');setFiles([]);show(null);setFailure('');markPrivate(false);selected(undefined)
    requestAnimationFrame(()=>input.current?.focus())
  }

  function openHistory(){void library.refresh();show('history')}

  const pills = (Object.keys(shortcuts) as Shortcut[]).map(key=>
    <button className="pill shortcut" key={key} onClick={()=>show(key)}>
      <Pixel id={key}/>{key==='focus' && timer.running ? timer.label : shortcuts[key]}
    </button>)

  return <div className={`app ${motion?'':'still'} ${active?'chatting':''} ${desktop?'desktop':''} ${compact?'compact':''}`}>
    {desktop&&<Sidebar chats={library.summaries} current={current} busy={!!pending||deciding||library.loading}
      unread={unread} history={openHistory} load={switchChat} open={id=>id==='calendar'?schedule():show(id)}/>}
    <picture className="landscape">
      <source media="(max-aspect-ratio: 1/1)" srcSet={`/${scene}-mobile.png`}/>
      <img src={`/${scene}.png`} alt=""/>
    </picture>
    <div className="stars" aria-hidden="true">{Array.from({length:18},(_,i)=>
      <i key={i} style={{left:`${(i*61+11)%98}%`,top:`${(i*17+8)%42}%`,animationDelay:`-${i*.61}s`}}/>)}</div>
    <header>
      {desktop?<div className="desk-head">
        <button className="icon" aria-label="Toggle sidebar" title="Toggle sidebar" aria-expanded={!compact}
          onClick={()=>setCompact(!compact)}><PanelLeft/></button>
        <button className="desk-date" onClick={()=>show('today')} title="Open today's agenda">
          {new Date().toLocaleDateString('en-US',{weekday:'long',month:'short',day:'numeric'})}
        </button>
      </div>:<button className="brand" onClick={()=>switchChat()}><img className="brand-logo" src="/wood.png" alt="" width="30" height="30"/>WOOD</button>}
      {desktop&&localLearning&&<PhoneLink phone={phone} open={()=>show('mobile')}/>}
      <nav aria-label="Conversation">
        {!desktop&&<>
        <button className="pill new" aria-label="New chat" onClick={()=>{switchChat(); if(!active)notify('Ready for a new chat.')}}><Plus/><span>New chat</span></button>
        <button className="pill icon" aria-label="Calendar" title="Calendar" onClick={()=>schedule()}><CalendarDays/></button>
        </>}
        <button className="pill icon alert-button" aria-label={`Notifications (${reminders.due.length})`} title="Notifications" onClick={()=>show('notifications')}>
          <Bell/>{reminders.due.length>0&&<i/>}
        </button>
        {!desktop&&<>
        <button className="pill icon" aria-label="Chat history" title="Chat history" disabled={!!pending}
          onClick={openHistory}><HistoryIcon/></button>
        <button className="pill icon" aria-label="Settings" title="Settings" onClick={()=>show('settings')}><Settings/></button>
        </>}
      </nav>
    </header>
    <div className="stage"><main>
      <ChatLog active={active} work={work} notify={notify} run={run} actionCard={actionCard}
        pending={pending} deciding={deciding} groups={groups} draft={draft} live={live} partial={partial}
        selection={selection} library={library} failure={failure} imageMode={imageMode} log={log}
        voice={voice} desktop={desktop} localLearning={localLearning} openRun={openRun}
        setActionCard={setActionCard} setDeciding={setDeciding} setFailure={setFailure}
        setSnippet={setSnippet} show={show} write={write} markPrivate={markPrivate}
        pickJob={pickJob} send={send} openWood={openWood} jobSettings={jobSettings}/>
      <Composer work={work} pending={pending} deciding={deciding} reading={reading}
        files={files} choice={choice} prefs={prefs} shape={shape} imageMode={imageMode}
        desktop={desktop} account={account} privateDraft={privateDraft} attachmentPrefs={attachmentPrefs}
        comparing={comparing} job={job} displayJob={displayJob} chosen={chosen} localTools={localTools}
        fileAnalysis={fileAnalysis} listening={listening} unread={unread} draft={draft} mode={mode}
        chooseMode={chooseMode} show={show} pickJob={pickJob} jobSettings={jobSettings}
        attach={attach} setFiles={setFiles} markPrivate={markPrivate} write={write} notify={notify}
        send={send} cancelResponse={cancelResponse} voice={voice} dictation={dictation}
        input={input} file={file} library={library} resize={resize}/>
      {prefs.showShortcuts && <div className="shortcuts">{pills}</div>}
    </main></div>
    <footer>
      <button className="pill ambient" aria-pressed={audio} onClick={()=>{
        try {
          if(audio)stopAudio.current?.()
          else stopAudio.current=playLake()
          setAudio(!audio)
        } catch { notify('Audio is unavailable in this browser.') }
      }}>{audio?<AudioLines/>:<VolumeX/>}Ambience</button>
      <button className="pill scenery" onClick={()=>show('scene')}><ImageIcon/>{scenes[scene]}<ChevronDown size={15}/></button>
    </footer>
    {notice && <div className="toast" role="status">{notice}<button onClick={()=>notify('')} aria-label="Dismiss"><X size={16}/></button></div>}
    {panel && <Dialog key={panel} panel={panel} close={closePanel}>
      {panel==='mobile'&&<PhoneLink phone={phone}/>}
      {panel==='workflows'&&<Suspense fallback={<p>Loading routines…</p>}><Workflows open={openRun} unread={setUnread} goal={routineGoal} ai={localLearning&&!cloudApp}/></Suspense>}
      {panel==='developer'&&<Suspense fallback={<p>Opening Code Lab…</p>}><Developer prefs={prefs} snippet={snippet} team={localLearning&&!cloudApp?team:undefined}/></Suspense>}
      {panel==='computer'&&<Suspense fallback={<p>Opening controls…</p>}>
        <Computer initial={computerTab} allowApps={prefs.appShortcuts} launch={launch} attach={insertPrivate}/>
      </Suspense>}
      {panel==='memory' && <MemoryPanel wood={localLearning?()=>openWood():undefined} knowledge={()=>{searchNotes('');show('knowledge')}}/>}
      {panel==='wood'&&localLearning&&<Suspense fallback={<p>Opening WOOD Local…</p>}>
        <WoodLocal example={lesson} back={()=>show('memory')}/>
      </Suspense>}
      {(panel==='calendar'||panel==='knowledge'||panel==='notifications')&&
        <Personal tab={panel} reminders={reminders} task={linked} query={lookup}
          open={tab=>{link(undefined);searchNotes('');show(tab)}}
          attach={insertPrivate}/>}
      {panel==='runs' && <><div className="pair">{(['plan','build'] as const).map(next=>
        <button key={next} className="pill" disabled={!!files.length} onClick={()=>{show(null);void chooseMode(next)}}>{next==='plan'?'Plan a task':'Build with approval'}</button>)}</div>
        <RunHistory open={openRun}/></>}
      {(panel==='tasks'||panel==='today') && <TaskPanel kind={panel} openTasks={()=>show('tasks')} schedule={schedule}/>}
      {panel==='history' && <History library={library} storage={account.storage} load={switchChat}/>}
      {panel==='scene' && (Object.keys(scenes) as Scene[]).map(key=>
        <button className="option" key={key} onClick={()=>{setScene(key); show(null)}}>
          <img className="preview" src={`/${key}.png`} alt=""/><span className="grow">{scenes[key]}</span>{scene===key && <Check/>}
        </button>)}
      {panel==='focus' && <div className="timer">
        <output>{timer.label}</output>
        <p>{timer.finished ? 'Session complete!' : timer.running?'Focus session in progress':'Choose a session length'}</p>
        <div>{[15,25,45,60].map(n=><button className="pill" key={n} aria-pressed={timer.minutes===n} onClick={()=>timer.reset(n)}>{n}m</button>)}</div>
        <div><button className="pill" onClick={()=>timer.reset()}>Reset</button><button className="pill accent" onClick={timer.toggle}>{timer.running?'Pause':'Start'}</button></div>
      </div>}
      {(panel==='settings'||panel==='mode') && <Suspense fallback={<p>Loading settings…</p>}><SettingsPanel account={account} turns={turns} prefs={savedPrefs} onProviders={setProviders} scene={scene} motion={motion} modelsFirst={panel==='mode'} advancedFirst={advancedFirst}
        save={async(next,background,animate)=>{
          const {name,language,style,instructions,...device}=next
          await api('v1/settings',{name,language,style,instructions},undefined,'PATCH')
          saveDevice(device);setPrefs(next);setMotion(animate);setScene(background);setFailure('');show(null);notify('Settings saved.')
        }}/></Suspense>}
      {panel==='tools'&&localLearning&&!cloudApp&&<div className="assistant-policy">
        {android&&<><strong>{phone.state==='synced'?'Connected to your PC':phone.state==='offline'?'PC offline':'Connecting to your PC…'}</strong>
          <small>Chats, tasks, calendar and notes share your PC’s database. Manage the connection in Settings → Account.</small></>}
        <label>Supervisor · Auto models<select value={team} onChange={e=>setTeam(e.target.value as typeof team)}>
          <option value="solo">Solo</option><option value="auto">Complex requests</option><option value="always">Every request</option>
        </select></label>
        <small>Uses two eligible models and up to four calls. Hosted collaboration asks first. Compare stays independent.</small>
        <label>Understand app requests locally<input type="checkbox" checked={interpret} onChange={e=>enableInterpret(e.target.checked)}/></label>
        {interpret&&<small>Direct task, calendar and reminder requests in Talk save immediately. Inferred actions still ask for review.</small>}
      </div>}
      {panel==='tools' && <Tools local={localTools} unread={unread} builtIn={!prefs.auto&&mode==='local'} allowApps={!cloudApp&&!android&&prefs.appShortcuts} launch={launch} open={id=>{setComputerTab('Desktop');show(id)}}
        models={()=>show('mode')} insert={text=>{write(old=>(text+old).slice(0,8000));show(null);requestAnimationFrame(()=>input.current?.focus())}}/>}
      {panel==='launch' && <><p>Allow WOOD to open {apps[target]} on this PC once?</p>
        <div className="app-list"><button className="pill" onClick={closePanel}>Cancel</button>
          <button className="pill accent" onClick={async()=>{
            closePanel()
            try { await api('launch',{app:target,confirmed:true});notify(`Asked Windows to open ${apps[target]}.`) }
            catch(e) { notify((e as Error).message) }
          }}>Open {apps[target]}</button></div>
      </>}
      {panel==='voice' && (android?<><p>Android may send audio to your speech provider. Review your draft before sending.</p>
        <button className="wide accent" onClick={()=>{show(null);android?.dictate()}}>Dictate message</button></>:desktop?<VoicePanel voice={voice} blocked={voiceBlocked||!!pending} hasDraft={!!draft.trim()||privateDraft}/>:Recognition ? <>
        <p>Your browser may send audio to its speech service. WOOD listens for one phrase, then puts the text in your draft for review.</p>
        <button className="wide accent" onClick={dictation.dictate}>Start listening</button>
      </> : <p>Speech recognition is unavailable here. Use keyboard dictation or type a message.</p>)}
    </Dialog>}
  </div>
}

createRoot(document.getElementById('root')!).render(<AccountGate>{account=><App account={account}/>}</AccountGate>)
if(cloudApp&&'serviceWorker' in navigator)void navigator.serviceWorker.register('/sw.js').catch(()=>{})
