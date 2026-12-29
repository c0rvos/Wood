import { apiError, looksSecret, modes, request, type Preferences, type Schema } from './assistant'
import type { Turn } from './local'

// Keep one exchange per answer for learning, mobile history and atomic batch retries.
const comparisonLabel=/^Compare ([1-4])\/([1-4]) · ([\w.:/@-]{1,180})$/
type Exchange=Schema['Exchange']
export function groupAnswers(turns:Exchange[]) {
  const groups:Exchange[][]=[]
  for(let i=0;i<turns.length;) {
    const match=comparisonLabel.exec(turns[i].label)
    const size=match?Number(match[2]):1
    const batch=turns.slice(i,i+size)
    if(match && batch.length===size && batch.every((t,j)=>t.question===batch[0].question &&
      t.label.startsWith(`Compare ${j+1}/${size} · `) && comparisonLabel.test(t.label))) {
      groups.push(batch.map(t=>({...t,label:comparisonLabel.exec(t.label)![3]})))
      i+=size
    } else groups.push([turns[i++]])
  }
  return groups
}

export function generation(message:string,p:Preferences,turns:Turn[],memories:string[],privateDraft:boolean):Schema['Generation'] {
  const {mode,name,language,instructions,temperature} = p
  const history = p.history ? turns.filter(t=>t.provider!=='analysis'&&t.provider!=='image').slice(-p.history).map(t=>({
    question:t.question, answer:t.answer.slice(0,12000), provider:t.provider ?? 'local',
    comparison_model:comparisonLabel.exec(t.label??'')?.[3],
  })) : []
  const memory_for = p.memoryFor.filter(v=>v!=='local')
  return {
    mode, name, language, instructions, temperature, message,guidance:p.guidance,
    style:p.style as Schema['Generation']['style'], max_tokens:p.maxTokens,
    strategy:p.auto?'auto':'manual', local_only:p.localOnly||privateDraft, web_search:false,job_model:p.jobModel,
    model:mode==='local'?null:p.models[mode]||null,
    candidates:p.auto||p.jobModel?p.autoModels:[],history,memory_for,
    memories:memory_for.length?memories.slice(0,12):[],
  }
}

type StreamEvent = ({type:'route'} & Schema['Selection']) | {type:'delta'|'progress';text:string} |
  {type:'error';code:string} | {type:'search'} | {type:'done'}

async function* stream(path:string,body:object,signal:AbortSignal) {
  const response=await request(path,body,signal)
  if(!response.body) throw apiError('invalid_response')
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending=''
  try {
    while(true) {
      const chunk=await reader.read()
      if(chunk.done) return
      pending+=chunk.value
      const records=pending.split('\n\n')
      pending=records.pop()!
      for(const record of records) {
        if(!record.startsWith('data: ')) continue
        yield JSON.parse(record.slice(6)) as StreamEvent & {slot?:number}
      }
    }
  } finally { await reader.cancel().catch(()=>{}) }
}

export async function ask(body:Schema['Generation'],signal:AbortSignal,update:(text:string,route:Schema['Selection'])=>void,
  team?:{force:boolean;progress:(text:string)=>void}) {
  let answer='',route:Schema['Selection']|undefined
  for await(const event of stream(team?`v1/chat/team?force=${team.force}`:'v1/chat/stream',body,signal)) {
    if(event.type==='progress')team?.progress(event.text)
    if(event.type==='error') throw apiError(event.code)
    if(event.type==='route') { route=event; answer=''; update('',route) }
    if(event.type==='search' && route) update('Searching DuckDuckGo…',route)
    if(event.type==='delta' && route) { answer+=event.text; update(answer,route) }
    if(event.type==='done' && route && answer)
      return {answer,provider:route.provider,label:route.model,reason:route.reason}
  }
  throw apiError('incomplete_response')
}

export type LiveAnswer=Schema['CompareTarget'] & {answer:string;done:boolean;error?:string}

export async function compare(body:Schema['Comparison'],signal:AbortSignal,update:(rows:LiveAnswer[])=>void) {
  const rows:LiveAnswer[]=body.targets.map(t=>({...t,answer:'',done:false}))
  update([...rows])
  try {
    for await(const event of stream('v1/chat/compare',body,signal)) {
      const slot=event.slot
      if(slot===undefined||!rows[slot]||rows[slot].done)throw apiError('invalid_response')
      const row={...rows[slot]}
      if(event.type==='delta')row.answer+=event.text
      if(event.type==='error'||event.type==='done') {
        row.done=true
        if(event.type==='error')row.error=apiError(event.code).message
        else if(!row.answer.trim())row.error=apiError('empty_response').message
        else if(looksSecret(row.answer))row.error=apiError('secret_detected').message
      }
      rows[slot]=row
      update([...rows])
      if(rows.every(r=>r.done))break
    }
  } catch(e) {
    if(signal.aborted||!rows.some(r=>r.done&&!r.error))throw e
  }
  const complete=rows.filter(r=>r.done&&!r.error)
  const errors=rows.filter(r=>!r.done||r.error).map(r=>`${modes[r.provider]} / ${r.model}: ${r.error??apiError('incomplete_response').message}`)
  if(!complete.length)throw Error(errors.join(' · '))
  const exchanges=complete.map(({model,provider,answer},i)=>({
    turn_id:crypto.randomUUID(),question:body.request.message,answer,provider,
    label:`Compare ${i+1}/${complete.length} · ${model}`,
  }))
  return {exchanges,errors}
}
