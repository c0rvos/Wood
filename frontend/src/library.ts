import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type Schema } from './assistant'
import type { Conversation, Turn } from './local'

type Summary=Schema['Summary']
type Stored=Schema['Exchange']
const base='v1/conversations'

async function pages<T>(url:string) {
  const rows:T[]=[]
  for(;;) {
    const page=await api<T[]>(url+'?offset='+rows.length)
    rows.push(...page)
    if(page.length<100) return rows
  }
}

function oldChats():Conversation[] {
  try {
    const old=JSON.parse(localStorage.getItem('wood:chats')??'[]')
    return Array.isArray(old)?old.filter(c=>c?.id&&c?.turns?.length):[]
  } catch { return [] }
}

export function useLibrary() {
  const [summaries,setSummaries]=useState<Summary[]>([])
  const [legacy,setLegacy]=useState(oldChats)
  const [turns,setTurns]=useState<Stored[]>([])
  const [current,setCurrent]=useState('')
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState('')
  const [unsaved,setUnsaved]=useState(false)
  const loadId=useRef(0)
  const retryBatch=useRef<Schema['Append']|null>(null)
  const syncId=useRef(0)
  async function synchronize() {
    if(loading||unsaved)return false
    const id=++syncId.current
    const list=await pages<Summary>(base)
    const row=list.find(r=>r.id===current)
    const changed=current&&row?.revision!==turns.length
    const saved=changed&&row?await pages<Stored>(`${base}/${current}/messages`):[]
    if(id!==syncId.current)return false
    setSummaries(list)
    if(changed) {
      if(row&&row.revision!==saved.length)return false
      setTurns(saved)
      if(!row)setCurrent('')
    }
    return true
  }
  const refresh=useCallback(async()=>{
    try {setSummaries(await pages<Summary>(base));setError('')}
    catch(e) {setError((e as Error).message)}
  },[])
  useEffect(()=>{void refresh()},[refresh])

  async function open(id='') {
    if(unsaved && !confirm('This answer has not been saved. Leave this conversation?')) return false
    const ticket=++loadId.current
    syncId.current++
    setLoading(true)
    try {
      const saved=id?await pages<Stored>(`${base}/${id}/messages`):[]
      if(ticket!==loadId.current)return false
      if(id && !saved.length) throw Error('Chat no longer available. Refresh history.')
      retryBatch.current=null
      setUnsaved(false);setCurrent(id);setTurns(saved);setError('')
      return true
    } catch(e) {setError((e as Error).message);return false}
    finally { if(ticket===loadId.current)setLoading(false) }
  }

  async function append(id:string,exchanges:Stored[],learn=false,expected=turns.length,alreadySaved=false) {
    syncId.current++
    const batch:Schema['Append']={expected,turns:exchanges,learn}
    setCurrent(id)
    setTurns([...turns.slice(0,expected),...exchanges])
    setLoading(true)
    try {
      if(!alreadySaved)await api(`${base}/${id}/messages`,batch)
      retryBatch.current=null
      setUnsaved(false);setError('')
      const entry={id,title:(turns[0]??exchanges[0]).question.slice(0,100),revision:expected+exchanges.length,updated_at:new Date().toISOString()}
      setSummaries(old=>[entry,...old.filter(row=>row.id!==id)])
    } catch(e) {
      retryBatch.current=batch
      setUnsaved(true);setError((e as Error).message)
    } finally {setLoading(false)}
  }

  async function remove(row:Summary) {
    if(!confirm('Delete this conversation from history?')) return false
    syncId.current++
    try {
      await api(`${base}/${row.id}?revision=${row.revision}`,undefined,undefined,'DELETE')
      setSummaries(old=>old.filter(c=>c.id!==row.id))
      setError('')
      if(current===row.id) {setUnsaved(false);setCurrent('');setTurns([])}
      return true
    } catch(e) {setError((e as Error).message);return false}
  }

  async function importOld(storage:string) {
    if(!confirm(`Copy ${legacy.length} browser chats to ${storage==='local'?'this PC':'Supabase cloud storage'}? Originals will remain in this browser.`)) return
    setLoading(true)
    try {
      for(const chat of legacy) {
        // Stable identifiers also make a repeated or interrupted import safe.
        for(let i=0;i<chat.turns.length;i++) {
          const t:Turn=chat.turns[i]
          const turn:Stored={turn_id:`00000000-0000-4000-8000-${String(i+1).padStart(12,'0')}`,
            question:t.question,answer:t.answer,provider:t.provider??'local',label:t.label??'Imported'}
          await api(`${base}/${chat.id}/messages`,{expected:i,turns:[turn]})
        }
      }
      setLegacy([]);await refresh()
    } catch(e) {setError((e as Error).message)}
    finally {setLoading(false)}
  }
  return {summaries,open,refresh,synchronize,turns,current,loading,error,unsaved,append,remove,importOld,
    retry:()=>{
      const batch=retryBatch.current
      if(batch)return append(current,batch.turns,batch.learn,batch.expected)
    }, legacyCount:legacy.length}
}
