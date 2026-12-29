import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Pencil, Trash2 } from 'lucide-react'
import { api } from './assistant'

type Lesson={id:string;question:string;answer:string;category:string;provider:string;updated:string}
type State={count:number;items:Lesson[];learning:boolean}

const labels:Record<string,string>={user:'About you',feedback:'Preference / feedback',project:'Project',reference:'Knowledge'}

export default function WoodLocal({example,back}:{example?:{question:string;answer:string};back:()=>void}) {
  const [data,setData]=useState<State>()
  const [question,setQuestion]=useState(example?.question??'')
  const [answer,setAnswer]=useState(example?.answer??'')
  const [editing,setEditing]=useState<string>()
  const [query,setQuery]=useState('')
  const [search,setSearch]=useState('')
  const [offset,setOffset]=useState(0)
  const [busy,setBusy]=useState(false)
  const [note,setNote]=useState(example?'Review the reply below and save your preferred answer. WOOD prioritizes lessons you teach.':'')
  const [error,setError]=useState('')
  const formRef=useRef<HTMLFormElement>(null)

  const load=useCallback(async(q:string,start:number)=>{
    try {setData(await api<State>(`v1/wood?offset=${start}&query=${encodeURIComponent(q)}`));setError('')}
    catch(e) {setError((e as Error).message)}
  },[])
  useEffect(()=>{
    const timer=window.setTimeout(()=>{setOffset(0);void load(search,0)},search?200:0)
    return ()=>window.clearTimeout(timer)
  },[search,load])

  async function save(e:FormEvent) {
    e.preventDefault()
    setBusy(true);setError('');setNote('')
    try {
      await api('v1/wood',{question,answer,...(editing?{id:editing}:{})})
      setQuestion('');setAnswer('');setEditing(undefined)
      setNote('Saved on this PC. Switch to WOOD Local in Models to try it.')
      await load(search,offset)
    } catch(err) {setError((err as Error).message)}
    finally {setBusy(false)}
  }

  async function forget(item:Lesson) {
    if(!confirm(`Forget “${item.question.slice(0,80)}”?`))return
    try {await api(`v1/wood/${item.id}`,undefined,undefined,'DELETE');await load(search,offset)}
    catch(e) {setError((e as Error).message)}
  }

  async function clearChats() {
    if(!confirm('Forget all examples learned from chat? Answers you personally taught WOOD are kept. Chat history itself is not deleted.'))return
    try {
      await api('v1/wood',undefined,undefined,'DELETE')
      setOffset(0);setSearch('');setQuery('');await load('',0)
      setNote('Cleared chat-learned examples.')
    } catch(e) {setError((e as Error).message)}
  }

  return <div>
    <p>WOOD learns privately from your completed Ollama and API conversations on this PC. It recalls relevant answers offline instead of calling a provider, and never sends your notebook back to train those services. Personal facts live in <button className="inline" onClick={back}>Memory</button>.</p>
    {error&&<p role="alert">{error}</p>}
    {note&&<p role="status">{note}</p>}
    <form onSubmit={save} ref={formRef}>
      <h3>{editing?'Correct this lesson':example?'Teach WOOD from this reply':'Teach WOOD directly'}</h3>
      <label>When you ask…
        <input required maxLength={1200} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="How should I name my branches?"/>
      </label>
      <label>WOOD should answer…
        <textarea required rows={4} maxLength={12000} value={answer} onChange={e=>setAnswer(e.target.value)} placeholder="Use short feature/<topic> branches."/>
      </label>
      <div className="personal-actions">
        <button className="pill accent" disabled={busy} type="submit">{editing?'Save correction':'Teach WOOD'}</button>
        {(editing||question||answer)&&<button className="pill" type="button" onClick={()=>{setEditing(undefined);setQuestion('');setAnswer('')}}>Clear</button>}
      </div>
      <small>Tip: you can also type or say “Teach WOOD: question =&gt; answer” in chat. Avoid passwords, keys or private numbers.</small>
    </form>
    <hr/>
    <div className="history-actions">
      <input aria-label="Search learned answers" placeholder="Search learned answers…" value={query}
        onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();setSearch(query)}}}/>
      <button className="pill" onClick={()=>setSearch(query)}>Search</button>
      {search&&<button className="inline" onClick={()=>{setQuery('');setSearch('')}}>Reset</button>}
    </div>
    {data&&<>
      <p><small>{data.count} saved {data.count===1?'example':'examples'} · Automatic learning {data.learning?'on (controlled in Memory)':'paused'} · You can always teach directly.</small></p>
      {data.items.map(item=><div className="run-step" key={item.id}>
        <div className="grow">
          <div className="step-heading"><b>{item.question}</b></div>
          <small>{labels[item.category]??item.category} · {item.provider==='owner'?'Taught by you':`Learned from ${item.provider}`} · {new Date(item.updated).toLocaleDateString()}</small>
          <div className="step-text">{item.answer}</div>
          <div className="personal-actions">
            <button className="pill" onClick={()=>{setEditing(item.id);setQuestion(item.question);setAnswer(item.answer);setNote('');formRef.current?.scrollIntoView({behavior:'smooth',block:'start'})}}>
              <Pencil size={14}/>Edit</button>
            <button className="pill" onClick={()=>void forget(item)}><Trash2 size={14}/>Forget</button>
          </div>
        </div>
      </div>)}
      {!data.items.length&&<p>{search?'No lessons match that search.':'Nothing learned here yet. Chat with Ollama or an API model, or teach WOOD above.'}</p>}
      <div className="personal-actions">
        <button className="pill" disabled={offset===0} onClick={()=>{const next=Math.max(0,offset-15);setOffset(next);void load(search,next)}}>Newer</button>
        <button className="pill" disabled={offset+15>=data.count} onClick={()=>{const next=offset+15;setOffset(next);void load(search,next)}}>Older</button>
      </div>
      {!!data.count&&!search&&<button className="inline" onClick={()=>void clearChats()}>Forget all chat-learned examples</button>}
    </>}
  </div>
}
