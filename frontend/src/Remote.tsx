import {useEffect, useRef, useState} from 'react'
import { ShieldCheck, Smartphone, Unplug } from 'lucide-react'
import {api, type Schema} from './assistant'

export const mediaLabels={quieter:'Volume −',louder:'Volume +',mute:'Mute / unmute',play_pause:'Play / pause'}
const endpoint='v1/computer/remote'
const results={approved:'Sent to Windows.',rejected:'Request declined.',expired:'Request expired.',failed:'Windows could not perform the action.'}
type State={
  state:'waiting'|'verify'|'paired'|'off';peer?:string;url?:string;qr?:string;seconds:number;fingerprint?:string
  pending?:{id:string;action:keyof typeof mediaLabels};result:keyof typeof results
}
export const fingerprintLabel=(value:string)=>value.match(/.{2}/g)?.join(':').toUpperCase()??value

export function Remote(){
  const [networks,list]=useState<string[]>()
  const [address,select]=useState('')
  const [status,update]=useState<State>()
  const [code,type]=useState('')
  const [error,fail]=useState('')
  const [busy,wait]=useState(false)
  const session=useRef('')
  const sequence=useRef(0)
  const active=!!status

  useEffect(()=>{
    api<string[]>(endpoint).then(items=>{list(items);select(items[0]||'')}).catch(e=>fail(e.message))
    return ()=>{
      sequence.current++
      if(session.current)void api(endpoint,{action:'stop',session:session.current}).catch(()=>{})
    }
  },[])
  async function send(action:Schema['OwnerAction']['action']){
    if(action==='start')session.current=crypto.randomUUID()
    if(!session.current)return
    const id=++sequence.current
    if(action!=='check'){wait(true);fail('')}
    try {
      const result=await api<State>(endpoint,{session:session.current,action,
        address:action==='start'?address:undefined,code:action==='pair'?code:undefined,
        request:['approve','reject'].includes(action)?status?.pending?.id:undefined
      },AbortSignal.timeout(7000))
      if(sequence.current!==id)return
      if(result.state==='off'){
        session.current='';update(undefined);type('')
      } else {
        update(prev=>({...prev,...result}))
        if(result.state==='paired')type('')
      }
    }catch(e){
      if(sequence.current!==id)return
      const err=e as Error&{code?:string}
      fail(err.message)
      if(action==='start'||action==='check'||err.code==='remote_expired'){
        session.current='';update(undefined);type('')
      }
    }finally{if(sequence.current===id)wait(false)}
  }
  useEffect(()=>{
    if(!active||busy)return
    const timer=window.setTimeout(()=>void send('check'),1500)
    return ()=>window.clearTimeout(timer)
  },[status,busy,active])

  return <>
    {error&&<p role="alert">{error}</p>}
    {!status?<>
      <div className="pc-feature"><Smartphone/><div><strong>Pair a media remote</strong>
        <small>One device · 15 minutes · Approve every request here</small></div></div>
      <p>Use trusted private Wi-Fi only. Pairing temporarily opens an HTTPS page with a self-signed certificate on this network. If your phone browser warns, compare its certificate fingerprint with the PC fingerprint before continuing.</p>
      <p>Only play, pause, mute and volume requests are available. The remote cannot see your screen, files or chats.</p>
      {networks?.length===0?<p role="alert">No private IPv4 address found. Connect to your home network and reopen Remote.</p>:
        <label>PC network address<select disabled={busy} value={address} onChange={e=>select(e.target.value)}>
          {networks?.map(ip=><option key={ip}>{ip}</option>)}</select></label>}
      <button className="wide accent" disabled={busy||!address} onClick={()=>send('start')}>Start pairing</button>
    </>:<>
      <div className="pc-feature"><ShieldCheck/><div className="grow">
        <strong>{status.state==='paired'?'Paired':status.state==='verify'?'Verify device':'Waiting for a device'}</strong>
        <small>{status.peer&&`${status.peer} · `}{Math.floor(status.seconds/60)}:{String(status.seconds%60).padStart(2,'0')} remaining</small>
      </div><button className="pill" disabled={busy} onClick={()=>send('stop')}><Unplug/>Stop</button></div>
      {status.fingerprint&&<div className="info-card certificate-fingerprint">
        <strong>TLS certificate · SHA-256</strong>
        <code>{fingerprintLabel(status.fingerprint)}</code>
        <small>If the phone browser warns about this self-signed certificate, open its certificate details and compare the fingerprint with this value. Do not continue if they differ.</small>
      </div>}
      {status.state==='waiting'&&<>
        <p>Scan this code with a device on the same network, or enter the address in its browser. Tap <b>Request pairing</b>.</p>
        <img className="pair-qr" alt="Remote pairing address" src={'data:image/png;base64,'+status.qr}/>
        <code className="pair-url">{status.url}</code>
      </>}
      {status.state==='verify'&&<form onSubmit={e=>{e.preventDefault();void send('pair')}}>
        <p>Enter the six digits shown on your device. If you don’t recognize this request, stop the session.</p>
        <label>Pairing code<input autoFocus required inputMode="numeric" autoComplete="off" pattern="[0-9]{6}" maxLength={6} value={code}
          onChange={e=>type(e.target.value.replace(/\D/g,''))}/></label>
        <button className="wide accent" disabled={busy||code.length!==6}>Approve pairing</button>
      </form>}
      {status.state==='paired'&&(status.pending?<div role="status" className="pc-request">
        <strong>Allow “{mediaLabels[status.pending.action]}” once?</strong>
        <p>Requests expire after 30 seconds.</p>
        <div className="pc-actions">
          <button className="pill" disabled={busy} onClick={()=>send('reject')}>Decline</button>
          <button className="pill accent" disabled={busy} onClick={()=>send('approve')}>Allow once</button>
        </div>
      </div>:<p role="status">{results[status.result]} Waiting for a media request.</p>)}
      <small>Stay on this tab. Closing it ends the session. If the connection is lost, access expires within 20 seconds.</small>
    </>}
  </>
}
