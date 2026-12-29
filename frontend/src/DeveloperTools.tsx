import {useEffect, useRef, useState} from 'react'
import {GitBranch, Play, RefreshCw, Square} from 'lucide-react'
import {Diff, send, type Controls} from './Developer'

type Repo={repo:boolean;branch:string;changes:{path:string;code:string}[];log:string[];hidden:boolean}
type Props={controls:Controls}

export function Git({controls:{busy,load,review}}:Props){
  const [repo,set]=useState<Repo>()
  const [patch,show]=useState('')
  const [message,write]=useState('')
  function update(value:Repo){set(value);show('')}
  function refresh(){load<Repo>({action:'git'},update)}
  useEffect(refresh,[])
  return <div className="dev-split">
    <div className="dev-stack dev-side">
      <div className="dev-row"><GitBranch/><strong className="grow">{repo?.branch||'Local Git'}</strong>
        <button disabled={busy} onClick={refresh} title="Refresh Git"><RefreshCw/></button></div>
      {repo&&!repo.repo&&<button disabled={busy} onClick={()=>review<Repo>({action:'init'},update)}>Initialize repository</button>}
      {repo?.repo&&<>
        <div className="dev-list">
          {[true,false].map(staged=>{
            const rows=repo.changes.filter(c=>staged?![' ','?'].includes(c.code[0]):c.code[1]!==' ')
            return <div key={String(staged)}>
              <small>{staged?'Staged':'Working tree'} · {rows.length}</small>
              {rows.map(({path,code})=><div className="dev-row" key={path}>
                <button className="grow" disabled={busy} onClick={()=>load<{diff:string}>({action:staged?'staged':'diff',path},data=>show(data.diff))}>
                  {code[staged?0:1]} · {path}</button>
                <button disabled={busy} onClick={()=>review<Repo>({action:staged?'unstage':'stage',path},update)}>{staged?'Unstage':'Stage'}</button>
              </div>)}
            </div>
          })}
          {repo.hidden&&<small>Some paths are excluded from this view.</small>}
        </div>
        <input placeholder="Commit message" value={message} maxLength={200} disabled={busy} onChange={e=>write(e.target.value)}/>
        <button className="primary" disabled={busy||!message.trim()||!repo.changes.some(c=>![' ','?'].includes(c.code[0]))}
          onClick={()=>review<Repo>({action:'commit',text:message.trim()},next=>{update(next);write('')})}>Review commit</button>
      </>}
    </div>
    <div className="dev-stack"><strong>{patch?'Changes':'Recent commits'}</strong>
      {patch?<Diff text={patch}/>:<pre className="dev-output">{repo?.log?.join('\n')||'No commits to display.'}</pre>}
      <small>Choose a path to see its diff. Local commits use saved files, with hooks and signing disabled.</small>
    </div>
  </div>
}

type State={output:string;running:boolean;status:string}
export function Terminal({controls:{busy,review},run}:Props&{run:(running:boolean)=>void}){
  const [job,set]=useState('')
  const [command,type]=useState('')
  const [state,update]=useState<State>()
  const [history,save]=useState('')
  const log=useRef<HTMLPreElement>(null)
  useEffect(()=>{
    if(!job)return
    let active=true
    let timer:number
    async function poll(){
      try{
        const result=await send<State>({action:'poll',ticket:job})
        if(!active)return
        update(result)
        if(result.running)timer=window.setTimeout(poll,400)
        else {set('');run(false)}
      }catch(e){
        if(active){update({status:(e as Error).message,output:'',running:false});set('');run(false)}
      }
    }
    void poll()
    return ()=>{active=false;clearTimeout(timer);void send({action:'stop',ticket:job}).catch(()=>{})}
  },[job])
  useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight},[state?.output])
  function start(){
    if(!command.trim()||job||busy)return
    review<{job:string}>({action:'terminal',text:command},value=>{
      save((history+(state?state.output+'\n'+state.status+'\n':'')+'PS > '+command+'\n').slice(-65000))
      update(undefined);set(value.job);run(true);type('')
    })
  }
  return <div className="dev-stack">
    <div className="dev-row"><strong className="grow">Windows PowerShell · {state?.status??(job?'Running':'Ready')}</strong>
      <button disabled={!!job} onClick={()=>{save('');update(undefined)}}>Clear</button></div>
    <pre className="dev-output" ref={log}>{history||'PS > '}{state?.output}</pre>
    <small>Fresh shell in the project root per command · no interactive prompts · 3 minute limit · last 64 KiB of output. Commands can affect your whole PC.</small>
    <div className="dev-row">
      <textarea className="grow" placeholder="Enter a command · Ctrl+Enter to review" aria-label="PowerShell command" spellCheck={false}
        maxLength={8000} readOnly={!!job||busy} value={command} onChange={e=>type(e.target.value)}
        onKeyDown={e=>{if(e.ctrlKey&&e.key==='Enter')start()}}/>
      {job?<button onClick={()=>void send({action:'stop',ticket:job}).catch(()=>{})}><Square/>Stop</button>:
        <button className="primary" disabled={!command.trim()||busy} onClick={start}><Play/>Review command</button>}
    </div>
  </div>
}

type Tool={name:string;description:string;schema:object}
export function MCP({controls:{busy,load,review}}:Props){
  const [servers,set]=useState<string[]>([])
  const [server,choose]=useState('')
  const [tools,list]=useState<Tool[]>([])
  const [tool,select]=useState<Tool>()
  const [args,write]=useState('{}')
  const [output,show]=useState('')
  const [more,partial]=useState(false)
  function pick(name:string){choose(name);list([]);select(undefined);show('');write('{}');partial(false)}
  function refresh(){load<string[]>({action:'servers'},rows=>{set(rows);pick(rows[0])})}
  useEffect(refresh,[])
  return <div className="dev-split">
    <div className="dev-stack dev-side">
      <div className="dev-row"><strong className="grow">Local MCP servers</strong>
        <button disabled={busy} title="Reload configuration" onClick={refresh}><RefreshCw/></button></div>
      <select value={server} aria-label="MCP server" disabled={busy} onChange={e=>pick(e.target.value)}>
        {servers.map(s=><option key={s}>{s}</option>)}
      </select>
      <button disabled={busy||!server} onClick={()=>review<{tools:Tool[];more:boolean}>({action:'discover',server},data=>{
        pick(server);list(data.tools);partial(data.more);select(data.tools[0]);if(!data.tools.length)show('No tools advertised.')
      })}>Discover tools</button>
      <div className="dev-list">{tools.map(t=><button key={t.name} disabled={busy} aria-pressed={t===tool}
        onClick={()=>{select(t);show('');write('{}')}}>{t.name}</button>)}</div>
      {more&&<small>Showing the first page, up to 100 tools.</small>}
      <small>Add trusted stdio servers in .wood/mcp.json, then refresh. Each discovery or call starts a separate process.</small>
    </div>
    <div className="dev-stack">
      {tool?<><strong>{tool.name}</strong>
        <pre className="dev-output">{tool.description}{'\n\n'}{JSON.stringify(tool.schema,null,2)}</pre>
        <div className="dev-row"><strong className="grow">Arguments · JSON</strong>
          <button disabled={busy} className="primary" onClick={()=>review<{output:string;error:boolean}>(
            {action:'call',server,tool:tool.name,text:args},data=>show((data.error?'Tool error\n':'')+data.output)
          )}>Review call</button></div>
        <textarea aria-label="Tool arguments" value={args} disabled={busy} maxLength={32000} spellCheck={false} onChange={e=>write(e.target.value)}/>
      </>:<strong>Model Context Protocol</strong>}
      <pre className="dev-output">{output||'Tool output stays here. WOOD does not run instructions from a tool result.'}</pre>
    </div>
  </div>
}
