'use strict'
const $=s=>document.querySelector(s)
const all=s=>[...document.querySelectorAll(s)]
const field=$('form textarea'),source=$('#source')
let attachment=null
let screen='pair',tab='chat',snapshot=null,version='',conversation=null,pending=null,queued=null,timer,notice,stamp
const drafts={}
const labels={synced:'Synced',syncing:'Syncing…',waiting:'Waiting for PC',confirm:'Pairing',offline:'Offline',pair:'Pair phone'}
function status(state){
  $('#status').dataset.state=state
  $('#status span').textContent=$('#deviceState').textContent=labels[state]
  if(state==='synced'){
    stamp=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})
    $('#stamp').textContent='Last checked at '+stamp
  }
}
function show(name){
  screen=name
  all('main').forEach(m=>m.hidden=m.id!==name)
  $('#status').disabled=$('nav').hidden=name!=='home'
  $('#modes').hidden=name!=='home'
  if(name!=='home')$('#attached').hidden=true
  if(name!=='home')$('form').hidden=$('#new').hidden=true
}
function buttons(){
  const busy=!!queued||!!pending&&pending.action!=='sync'
  all('form button, .task, .prompt, #new, #chats button,#fresh,#review,#attached,#openCode,#example').forEach(b=>b.disabled=busy)
  source.readOnly=busy
  field.readOnly=busy
}
function refresh(delay=2000){
  clearTimeout(timer)
  if(!document.hidden&&Phone.linked())timer=setTimeout(sync,delay)
}
function send(cmd){
  if(document.hidden)return
  if(pending){
    if(pending.action==='sync'&&cmd.action!=='sync'&&!queued){queued=cmd;buttons()}
    return
  }
  clearTimeout(timer)
  pending=cmd
  if(cmd.action!=='sync')status('syncing')
  buttons()
  Phone.send(JSON.stringify(cmd))
}
function sync(){send({action:'sync',version,conversation})}
function start(){
  if(!Phone.linked()){show('pair');status('pair');return}
  $('#code').textContent=Phone.code()||'…'
  show('confirm');status('confirm');sync()
}
window.joining=()=>{show('confirm');$('#code').textContent='…';status('confirm')}
window.paired=start
window.unpaired=()=>{
  clearTimeout(timer)
  snapshot=conversation=pending=queued=null;version=field.value=$('#search').value=''
  attachment=null;source.value=$('#findings').textContent=$('#diagnosis').textContent=$('#attached').textContent=''
  $('#findings').hidden=true
  $('#messages').dataset.key=''
  for(const k in drafts)delete drafts[k]
  for(const id of ['messages','list','chats','facts','code'])$('#'+id).replaceChildren()
  show('pair');status('pair')
}
window.problem=text=>{
  if(pending?.action==='review'||queued?.action==='review')$('#findings').textContent=text
  const offline=text.startsWith('Offline')
  const leave=queued?.action==='leave'
  queued=pending=null;buttons()
  if(leave){send({action:'leave'});return}
  if(!Phone.linked()){show('pair');status('pair')}
  else{status(offline?'offline':'syncing');refresh(offline?4000:600)}
  $('aside').hidden=false;$('aside').textContent=text
  clearTimeout(notice);notice=setTimeout(()=>$('aside').hidden=true,5000)
}
window.resumeSync=()=>{if(!pending)refresh(0)}
document.addEventListener('visibilitychange',()=>{if(document.hidden){clearTimeout(timer);if(snapshot)status('syncing')}else window.resumeSync()})
function node(tag,cls,text){
  const n=document.createElement(tag);n.className=cls;n.textContent=text;return n
}
function historyList(){
  const list=$('#chats'),q=$('#search').value.toLowerCase()
  list.replaceChildren()
  for(const c of snapshot.chats.filter(c=>c.title.toLowerCase().includes(q))){
    const item=node('button','card',c.title)
    item.append(node('p','',new Date(c.updated_at).toLocaleDateString()+'  ·  '+c.revision+' replies'))
    item.onclick=()=>openChat(c.id)
    list.append(item)
  }
  if(!list.children.length)list.append(node('p','',q?'No conversations found.':'Your conversations will appear here.'))
}
function render(){
  const data=snapshot
  historyList()
  $('#taskCount').textContent=data.tasks.filter(t=>!t.done).length+' open · '+data.tasks.filter(t=>t.done).length+' completed'
  $('#list').replaceChildren()
  for(const t of data.tasks){
    const item=node('button','card task'+(t.done?' done':''),'')
    const label=node('span','',t.text)
    const info=[t.priority==='high'?'High priority':'',t.due].filter(Boolean)
    if(info.length)label.append(node('small','',info.join('  ·  ')))
    item.append(label)
    item.onclick=()=>send({action:'toggle',task:t.id,done:!t.done})
    $('#list').append(item)
  }
  if(!data.tasks.length)$('#list').append(node('p','card','All clear. Add a task below.'))
  $('#learning').textContent='Shared with WOOD · Learning '+(data.learning?'on':'paused')
  $('#facts').replaceChildren()
  for(const f of data.facts)$('#facts').append(node('div','card',(f.pinned?'★  ':'')+f.text))
  if(!data.facts.length)$('#facts').append(node('p','card','Save a detail for WOOD below.'))
  if(!data.revision)conversation=null
  $('#welcome').hidden=!!conversation
  const messages=$('#messages')
  messages.hidden=!conversation
  const key=(conversation||'')+':'+data.revision
  if(messages.dataset.key!==key){
    messages.dataset.key=key
    messages.replaceChildren()
    if(data.revision>data.turns.length)messages.append(node('p','','Showing latest 30 replies'))
    let previous=''
    for(const turn of data.turns){
      const title=node('div','source',turn.label)
      const img=document.createElement('img');img.src='wood.png';img.alt='';title.prepend(img)
      const reply=node('div','reply','');reply.append(title)
      turn.answer.split(/```[^\n]*\n([\s\S]*?)```/g).forEach((part,i)=>{
        if(i%2){
          const pre=node('pre','',part),copy=node('button','copy','Copy code')
          copy.onclick=()=>{Phone.copy(part);copy.textContent='Copied'}
          reply.append(pre,copy)
        }else reply.append(document.createTextNode(part))
      })
      if(previous!==turn.question||!/^Compare [2-4]\//.test(turn.label))messages.append(node('div','question',turn.question))
      previous=turn.question
      messages.append(reply)
    }
    if(tab==='chat')bottom()
  }
}
function bottom(){requestAnimationFrame(()=>$('#home').scrollTop=$('#home').scrollHeight)}
function screenTab(name){
  drafts[tab]=field.value
  tab=name
  for(const section of all('#home>section'))section.hidden=section.id!==name
  for(const b of all('[data-tab]'))b.setAttribute('aria-current',String(name===b.dataset.tab))
  document.body.classList.toggle('lab',name==='lab')
  $('#fresh').hidden=$('#attach').hidden=name!=='chat'
  $('#attached').hidden=!attachment||name!=='chat'
  $('#new').hidden=name!=='history'
  const hint={chat:'Message WOOD',tasks:'New task',memory:'Remember something'}[name]
  $('form').hidden=!hint
  field.placeholder=hint||''
  field.setAttribute('aria-label',hint||'Message')
  field.maxLength=name==='chat'?8000:500
  field.value=drafts[name]||'';resize()
  $('#home').scrollTop=0
  if(name==='chat'&&conversation)bottom()
}
function openChat(id){
  if(attachment||(tab==='chat'?field.value:drafts.chat)){
    $('aside').hidden=false;$('aside').textContent='Finish your chat draft before switching.'
    clearTimeout(notice);notice=setTimeout(()=>$('aside').hidden=true,4000)
    return
  }
  conversation=id;version=''
  snapshot.revision=0
  $('#messages').replaceChildren();$('#messages').dataset.key=''
  $('#welcome').hidden=!!id
  screenTab('chat');status('syncing');refresh(0)
}
window.received=raw=>{
  const data=JSON.parse(raw),cmd=pending
  pending=null
  if(!cmd)return
  const next=queued;queued=null
  if(next?.action==='leave'){send(next);return}
  if(data.state==='confirm'){refresh(1200);return}
  if(data.workspace&&Phone.openApp){Phone.openApp();return}
  if(cmd.action==='sync'&&data.chats&&Phone.openApp){
    window.problem('Update WOOD on your PC, then disconnect and pair again.')
    return
  }
  if(cmd.action==='sync'){
    if(cmd.conversation!==conversation){refresh(0);return}
    if(data.chats){
      snapshot=data
      if(screen!=='home'){show('home');screenTab('chat')}
      render();version=data.version
    }
    status(data.state)
    if(data.state==='synced')$('aside').hidden=true
    refresh(data.chats?100:2000)
  }else{
    if(data.conversation)conversation=data.conversation
    if(cmd.action==='review')$('#findings').textContent=data.review
    if(cmd.action==='analyze'){attachment=null;$('#attached').hidden=true;$('#attached').textContent=''}
    if(cmd.action!=='review'&&(cmd.text||cmd.action==='analyze')){
      const target={chat:'chat',analyze:'chat',add:'tasks',remember:'memory'}[cmd.action]
      drafts[target]=''
      if(tab===target){field.value='';resize()}
    }
    version='';refresh(0)
  }
  buttons()
  if(next)send(next)
}
function resize(){field.style.height='auto';field.style.height=Math.min(118,field.scrollHeight)+'px'}
field.oninput=resize
$('form').onsubmit=e=>{
  e.preventDefault()
  const text=field.value.trim()
  if(tab==='chat'&&attachment){
    if(!version||!snapshot)return fileNotice('Wait for Synced before sending the attachment.')
    if(text.length>1800)return fileNotice('Keep your attachment question within 1,800 characters.')
    send({action:'analyze',text,conversation,expected:snapshot.revision,attachment})
    return
  }
  if(!text||!version||!snapshot)return
  if(tab==='chat')send({action:'chat',text,conversation,expected:snapshot.revision})
  else send({action:tab==='tasks'?'add':'remember',text})
}
for(const b of all('[data-tab]'))b.onclick=()=>screenTab(b.dataset.tab)
for(const b of all('.prompt'))b.onclick=()=>{
  if(field.value){field.focus();return}
  field.value=b.textContent;resize();$('form').requestSubmit()
}
for(const b of all('.cancel'))b.onclick=()=>send({action:'leave'})
$('#refresh').onclick=()=>{status('syncing');version='';refresh(0)}
$('#search').oninput=historyList
$('#status').onclick=()=>screenTab('device')
$('#new').onclick=()=>openChat(null)
$('#fresh').onclick=()=>openChat(null)
$('#attach').onclick=()=>Phone.pick(false)
$('#attached').onclick=()=>{attachment=null;$('#attached').hidden=true;$('#attached').textContent=''}
$('#openCode').onclick=()=>Phone.pick(true)
$('#copyCode').onclick=()=>{if(source.value){Phone.copy(source.value);$('#diagnosis').textContent='Code copied.'}}
$('#example').onclick=()=>{
  if(source.value)return fileNotice('Clear the editor before loading an example.')
  $('#lang').value='js';source.value='function average(values) {\n  const sum = values.reduce((a, b) => a + b, 0)\n  return sum / values.length\n}\n'
  source.oninput()
}
function fileNotice(text){
  $('aside').hidden=false;$('aside').textContent=text
  clearTimeout(notice);notice=setTimeout(()=>$('aside').hidden=true,4500)
}
window.fileError=()=>fileNotice('Use a document or image up to 2 MB, or a code file up to 64 KB in Code Lab.')
window.fileReady=(name,data,lab)=>{
  if(screen!=='home')return
  const ext=name.split('.').pop().toLowerCase()
  if(lab){
    if(!['py','js','ts','css','html','json'].includes(ext)||data.includes('\0'))return fileNotice('Choose a JS, TS, Python, HTML, CSS or JSON file.')
    if(source.value)return fileNotice('Clear your draft before opening another file.')
    $('#lang').value=ext;source.value=data;source.oninput()
  }else{
    if(!/^(pdf|docx|pptx|xlsx|txt|csv|tsv|md|json|py|js|ts|html|css|png|jpe?g|webp)$/.test(ext))return window.fileError()
    attachment={name,data}
    $('#attached').textContent=`${name} · Send to paired PC for inspection  ×`
    $('#attached').hidden=tab!=='chat'
  }
}
source.oninput=$('#lang').onchange=()=>{
  $('#diagnosis').textContent=`${source.value.split('\n').length} lines · ${source.value.length} characters`
  $('#findings').hidden=true;$('#findings').textContent=''
}
$('#check').onclick=()=>{
  if(!source.value)return fileNotice('Write some code or try Example.')
  const result=window.checkSyntax($('#lang').value,source.value)
  $('#diagnosis').textContent=result.message
  if(result.first!==undefined){source.focus();source.setSelectionRange(result.first,result.first)}
}
$('#review').onclick=()=>{
  if(!source.value.trim()||source.value.length>8000)return fileNotice('Enter 1–8,000 characters for review.')
  $('#findings').hidden=false;$('#findings').textContent='Reviewing on your PC…'
  send({action:'review',text:source.value});bottom()
}
$('#scan').onclick=()=>Phone.scan()
$('#dictate').onclick=()=>$('dialog').showModal()
$('#cancelMic').onclick=()=>$('dialog').close()
$('#speak').onclick=()=>{$('dialog').close();Phone.dictate()}
window.dictated=text=>{
  if(screen==='home'&&!$('form').hidden){
    field.value=(field.value+' '+text).trim().slice(0,field.maxLength)
    resize();field.focus()
  }
}
$('#image').onclick=()=>Phone.image()
$('#offlineLab').onclick=()=>Phone.scratchpad()
if(location.hash==='#lab'){
  show('home');screenTab('lab')
  $('#status').hidden=$('nav').hidden=$('#modes').hidden=true
  $('#closeLab').hidden=false
  $('#closeLab').onclick=()=>Phone.closeLab()
  $('#review').disabled=!Phone.linked()||!!Phone.code()
  $('#review').nextElementSibling.textContent=$('#review').disabled?'Pair your PC to request AI reviews.':'Reviews use local or free models via the paired PC.'
  window.resumeSync=()=>{}
}else start()
