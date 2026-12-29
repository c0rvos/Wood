import { useEffect, useState, type ReactNode } from 'react'
import { api, cloudApp, request, type Capabilities, type Schema } from './assistant'
import { download } from './exports'
import {android} from './android'

type AccountState = {storage:'local'|'supabase';authenticated:boolean}
export type Account = AccountState & {profile:Schema['Profile']|null;providers?:Capabilities}

export function AccountGate({children}:{children:(account:Account)=>ReactNode}) {
  const [account,setAccount]=useState<Account>()
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(true)
  async function start(credentials?:Schema['SignIn']) {
    setBusy(true);setError('')
    try {
      const auth=await api<AccountState>(credentials?'v1/auth/sign-in':'v1/auth/me',credentials)
      const [data,providers]=auth.authenticated?await Promise.all([
        api<{profile:Account['profile']}>('v1/settings'),api<Capabilities>('v1/providers').catch(()=>null)
      ]):[{profile:null},null]
      setAccount({...auth,...data,providers:providers??undefined})
    } catch(e) {setError((e as Error).message)}
    finally {setBusy(false)}
  }
  useEffect(()=>{
    void start()
    const end=()=>{setAccount({authenticated:false,storage:'supabase',profile:null});setBusy(false)}
    window.addEventListener('wood-sign-out',end)
    return ()=>window.removeEventListener('wood-sign-out',end)
  },[])
  if(account?.authenticated) return children(account)
  return <div className="signin">
    <form className="composer" onSubmit={e=>{
      e.preventDefault()
      const data=new FormData(e.currentTarget)
      void start({email:String(data.get('email')),password:String(data.get('password'))})
    }}>
      <img src="/wood.png" alt="" width="76"/>
      <h2>WOOD</h2>
      {account && <>
        <p>Sign in to sync conversations and your assistant profile with Supabase.</p>
        <input type="email" name="email" required autoComplete="username" placeholder="Owner email" aria-label="Email"/>
        <input type="password" name="password" required autoComplete="current-password" placeholder="Password" aria-label="Password"/>
        <button className="pill accent" disabled={busy}>{busy?'Signing in…':'Sign in'}</button>
      </>}
      {!account && busy && <p>Connecting to WOOD…</p>}
      {error && <p role="alert">{error}</p>}
      {!account && !busy && <button className="pill" type="button" onClick={()=>start()}>Reconnect</button>}
      {android&&!busy&&<button type="button" className="pill" onClick={()=>android?.disconnect()}>Disconnect phone</button>}
    </form>
  </div>
}

export function AccountPanel({account}:{account:Account}) {
  const [usage,setUsage]=useState<Schema['Usage'][]>()
  const [error,setError]=useState('')
  const [backingUp,setBackingUp]=useState(false)
  async function backup(){
    setBackingUp(true);setError('')
    try {
      const result=await request('v1/backup',{},AbortSignal.timeout(180000))
      download(await result.blob(),`WOOD-${new Date().toISOString().slice(0,10)}.wood-backup.zip`)
    }catch(e){setError((e as Error).message)}
    finally{setBackingUp(false)}
  }
  useEffect(()=>{api<Schema['Usage'][]>('v1/usage').then(setUsage).catch(e=>setError(e.message))},[])
  const counted=usage?.filter(u=>u.input_tokens!=null || u.output_tokens!=null)??[]
  const tokens=counted.reduce((n,u)=>n+(u.input_tokens??0)+(u.output_tokens??0),0)
  return <>
    <div className="setting-label">Conversation storage</div>
    <div className="info-card">
      {account.storage==='local'?<>
        <strong>{android?'Shared with your PC':'On this PC'} · SQLite</strong>
        {android?<><p>Your chats, tasks, calendar, notes and memories use the same databases as WOOD on your PC. Keep both devices on the same Wi-Fi.</p>
          <button className="pill" onClick={()=>{if(confirm('Disconnect and clear synced reminders from this phone?'))android?.disconnect()}}>Disconnect phone</button></>:
          <p>Your chats and profile are stored locally. For optional sync, configure Supabase in the server .env and restart WOOD.</p>}
        {!cloudApp&&document.querySelector('meta[name="wood-desktop"]')&&<>
          <button className="pill" disabled={backingUp} onClick={backup}>{backingUp?'Preparing backup…':'Download local backup'}</button>
          <small>This unencrypted ZIP contains your chats, images, tasks and memories. API keys and model files are excluded. Keep it private. Close WOOD before restoring.</small>
        </>}
      </>:<>
        <strong>Supabase · Signed in</strong>
        <p>Conversations, profile and usage sync to your account. Tasks, workflows and memories stay on the current WOOD server.</p>
        <button className="pill" onClick={async()=>{
          try {await api('v1/auth/sign-out',{});window.dispatchEvent(new Event('wood-sign-out'))}
          catch(e){setError((e as Error).message)}
        }}>Sign out</button>
      </>}
    </div>
    <div className="setting-label">Usage · latest 100 attempts</div>
    {error && <p role="alert">{error}</p>}
    {usage && <><div className="usage-grid">
      <div>{usage.length}<small>Requests</small></div>
      <div>{counted.length?tokens.toLocaleString():'—'}<small>Reported tokens</small></div>
      <div>{usage.length?Math.round(usage.reduce((n,u)=>n+u.elapsed_ms,0)/usage.length)+' ms':'—'}<small>Average time</small></div>
    </div>
    <small>Only counts reported by providers are included. No message text is logged here.</small>
    {usage.map((u,i)=><div className="stat-row" key={i}><span>{u.model}<small>{u.provider} · {u.status}</small></span>
      <span>{u.elapsed_ms} ms<small>{u.input_tokens??'—'} in · {u.output_tokens??'—'} out</small></span></div>)}</>}
  </>
}
