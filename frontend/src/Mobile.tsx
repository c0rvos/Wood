import {useEffect,useRef,useState} from 'react'
import { Smartphone, CheckCheck, Wifi, ShieldCheck } from 'lucide-react'
import {api} from './assistant'
import {android} from './android'
import './mobile.css'

type State={state:'off'|'pair'|'confirm'|'waiting'|'syncing'|'synced'|'offline';addresses?:string[];qr?:string;seconds?:number;host?:string;version?:string;
  tools?:boolean;battery?:number|null;pending?:boolean;launching?:boolean;result?:string;workspace?:boolean}
const tools={camera:'Open camera',calculator:'Open calculator',calendar:'Open calendar',wifi:'Open Wi-Fi settings',share:'Share text…'}
const labels={off:'Pair phone',pair:'Pairing',confirm:'Confirm phone',waiting:'Phone away',syncing:'Syncing…',synced:'Synced',offline:'Offline'}
let refreshPanel:(()=>false|Promise<boolean>)|undefined
export function usePhoneRefresh(refresh:()=>false|Promise<boolean>){
  useEffect(()=>{refreshPanel=refresh;return ()=>{refreshPanel=undefined}},[refresh])
}

export function useMobile(enabled:boolean,details:boolean,blocked:boolean,refresh:()=>Promise<boolean>){
  const [data,setData]=useState<State>({state:'off'})
  const [error,fail]=useState('')
  const [busy,wait]=useState(false)
  const [tick,bump]=useState(0)
  const ack=useRef('')
  const latest=useRef({blocked,refresh})
  latest.current={blocked,refresh}
  const active=data.state!=='off'
  useEffect(()=>{
    if(!enabled||busy)return
    let disposed=false,timer:number
    async function poll(){
      if(android&&document.hidden)return
      try {
        const seen=latest.current.blocked?'':ack.current
        const next=await api<State>(`v1/mobile?ack=${encodeURIComponent(seen)}&details=${details}`,undefined,AbortSignal.timeout(5000))
        if(disposed)return
        setData(next)
        if(next.state==='off'){ack.current='';return}
        if(next.version&&next.version!==ack.current&&!latest.current.blocked&&next.state!=='pair'&&next.state!=='confirm'){
          if(await latest.current.refresh()&&!disposed&&(!refreshPanel||await refreshPanel())&&!disposed){
            ack.current=next.version
            window.dispatchEvent(new Event('wood-reminders'))
          }
        }
      }catch{if(!disposed)setData({state:'offline'})}
      if(!disposed)timer=window.setTimeout(poll,1800)
    }
    const resume=()=>{if(!document.hidden){clearTimeout(timer);void poll()}}
    if(android)document.addEventListener('visibilitychange',resume)
    void poll()
    return ()=>{disposed=true;window.clearTimeout(timer);document.removeEventListener('visibilitychange',resume)}
  },[enabled,details,busy,tick,active])
  async function control(action:string,extra:object={}){
    wait(true);fail('')
    try{await api('v1/mobile',{action,...extra});ack.current=''}
    catch(e){fail((e as Error).message)}
    finally{wait(false);bump(n=>n+1)}
  }
  const state=blocked&&data.state==='synced'?'syncing':data.state
  return {data,state,error,busy,control,retry:()=>bump(n=>n+1)}
}

export function PhoneLink({phone,open}:{phone:ReturnType<typeof useMobile>;open?:()=>void}){
  const {data,state,error,busy,control}=phone
  const [code,setCode]=useState('')
  const [address,select]=useState('')
  const [tool,choose]=useState('camera')
  const [text,write]=useState('')
  const label=labels[state]
  if(open)return <button className="pill sync-pill" data-state={state} title="Phone sync" onClick={open}>
    {state==='synced'?<CheckCheck/>:<Smartphone/>}{label}</button>
  const ip=address||data.addresses?.[0]
  return <div className="pairing">
    <div className="pair-head" data-state={state}><Wifi size={21}/><strong>{label}</strong><small>{data.host||'Private Wi-Fi'}</small></div>
    {state==='off'?<>
      <h3>Take WOOD with you</h3>
      <p>Install WOOD Android on your phone. Connect both devices to the same trusted Wi-Fi and keep WOOD open on this PC.</p>
      {data.addresses?.length?<label>PC address<select value={ip} onChange={e=>select(e.target.value)}>
        {data.addresses.map(a=><option key={a}>{a}</option>)}</select></label>:<p>No private network found. <button className="inline" onClick={phone.retry}>Check again</button></p>}
      <button className="pill accent" disabled={busy||!ip} onClick={()=>control('start',{address:ip})}>Create pairing QR</button>
    </>:state==='pair'?<>
      {data.qr&&<img className="pair-code" alt="Android pairing QR" src={'data:image/png;base64,'+data.qr}/>}
      <p>Tap <b>Scan QR</b> in WOOD Android. Keep this code private. Expires in {data.seconds}s.</p>
    </>:state==='confirm'?<form onSubmit={e=>{e.preventDefault();void control('approve',{code})}}>
      {data.workspace&&<p>This phone can read and change your shared data, including notes, calendar, chats, tasks, memories, runs and routines. It can use local and eligible free models. Synced reminders are saved on the phone.</p>}
      <p>Enter the six digits on your phone to allow access for up to 8 hours. Only approve your own phone.</p>
      <input aria-label="Phone code" autoComplete="off" inputMode="numeric" pattern="[0-9]{6}" placeholder="000000" maxLength={6} value={code} required onChange={e=>setCode(e.target.value)}/>
      <button className="pill accent" disabled={busy||code.length!==6}>Approve phone</button>
    </form>:<p>{state==='synced'?'Your phone and PC are up to date.':state==='waiting'?'Open WOOD on your phone to resume sync.':state==='offline'?'Reconnecting to this PC…':'Checking both devices…'}
      {data.seconds!==undefined&&` Session ends in ${Math.ceil(data.seconds/60)} min.`}</p>}
    {data.tools&&(state==='synced'||state==='syncing')&&<div className="phone-tools info-card">
      <strong>Android actions</strong>{data.battery!=null&&<span>Battery {data.battery}%</span>}
      <small>Confirm each request on your phone within 60 seconds.</small>
      <select aria-label="Android action" value={tool} disabled={data.pending||data.launching} onChange={e=>choose(e.target.value)}>
        {Object.entries(tools).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select>
      {tool==='share'&&<textarea placeholder="Send text to the Android share sheet" value={text} disabled={data.pending||data.launching}
        maxLength={1000} onChange={e=>write(e.target.value)}/>}
      {data.pending?<button className="pill" disabled={busy} onClick={()=>control('cancel')}>Cancel request</button>:
        <button className="pill accent" disabled={busy||data.launching||(tool==='share'&&!text.trim())}
          onClick={()=>control('request',{tool,text:tool==='share'?text:''})}>Request on phone</button>}
      {data.result&&<small role="status">{data.result}</small>}
    </div>}
    <div className="pair-info"><ShieldCheck size={20}/><span>Encrypted link · One phone<br/>One shared database. Windows controls and API keys stay on the PC.</span></div>
    {state!=='off'&&<button className="pill" disabled={busy} onClick={()=>control('stop')}>Disconnect</button>}
    {error&&<p role="alert">{error}</p>}
  </div>
}
