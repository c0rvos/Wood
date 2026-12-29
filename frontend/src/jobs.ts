import {api, looksSecret, type Preferences, type Schema} from './assistant'

export const jobs:Record<string,string>={
  chat:'General chat',image:'Create image',document:'Create document',code:'Coding',search:'Web search',
  debug:'Debug & review',tests:'Write tests',design:'UI & design',math:'Math',reason:'Reasoning',
  data:'Data analysis',sheet:'Spreadsheets',slides:'Presentations',writing:'Writing',edit:'Editing',
  email:'Email',translate:'Translation',summary:'Summaries',meeting:'Meeting notes',study:'Tutoring',
  ideas:'Brainstorming',plan:'Project planning',decision:'Decisions',research:'Research & fact-checking',
  creative:'Creative writing',business:'Business & marketing',career:'Résumés & careers',travel:'Travel',
  recipe:'Cooking',vision:'Analyze images',files:'Analyze files',agent:'Runs · Plan & Build',
}
export const manualOnly=['vision','files','agent']
const fileLabels={document:'Document · ',sheet:'Spreadsheet · ',slides:'Presentation · '}
export type FileJob=keyof typeof fileLabels
export function fileJob(label?:string){
  return (Object.keys(fileLabels) as FileJob[]).find(key=>label?.startsWith(fileLabels[key]))
}
export function replyLabel(kind:string,model:string){
  return Object.hasOwn(fileLabels,kind)?(fileLabels[kind as FileJob]+model).slice(0,200):model
}
const rules:[string,RegExp][]=[
  ['image',/^(?:(?:please|wood|hey wood|can you|could you|would you|i want|i need|i['’]d like|help me)[,\s]+){0,4}(?:draw\b|paint\b|illustrate\b|imagine\b|(?:(?:create|make|generate|render|design|give|produce|show|send)(?: me)?\s+)?(?:(?:an?|some|the|new|my|another)\s+)?(?:[\w-]+ ){0,4}(?:photographs?|photos?|pictures?|images?|illustrations?|posters?|logos?|wallpapers?|portraits?|artwork|drawings?)\b(?:\s+(?:of|with|for|showing|depicting|from|in|that|featuring)|$|[,:.!?]))/i],
  ['search',/^(?:(?:please|can you|could you|would you) )*(?:search(?: the web| online| the internet)?|look up|google|browse the web|find online)\b(?! (?:my |the )?(?:notes|knowledge|tasks)\b)/i],
  ['sheet',/\b(?:create|build|make|export|download|generate|prepare)\b.{0,45}\b(?:spreadsheet|xlsx|excel|google sheets)\b/i],
  ['slides',/\b(?:create|build|make|export|download|generate|prepare)\b.{0,45}\b(?:presentation|slides|pptx|powerpoint|pitch deck)\b/i],
  ['document',/\b(?:docx|word document|downloadable document|pdf document)\b|\b(?:create|build|prepare|draft|make|generate|write|give|need|want|produce|export|download)\b.{0,60}\b(?:documents?|proposal|report|white ?paper|manual|handbook|letter|contract|invoice|memo|brief|pdf|resume|résumé|cv)\b/i],
  ['tests',/\b(?:unit tests?|integration tests?|write tests?|test suite|pytest|jest)\b/i],
  ['debug',/\b(?:debug|traceback|bug|refactor|code review|compile error|review (?:my |this )?code|fix this error)\b/i],
  ['code',/\b(?:code|coding|programming|python|typescript|javascript|rust|sql|html|css|react|function|regex|program|script|api endpoint|implement|build (?:an? |me )?(?:app|website|game))\b/i],
  ['translate',/\b(?:translate|translation|locali[sz]e)\b/i],
  ['summary',/\b(?:summari[sz]e|summary|tl;dr|key points)\b/i],
  ['meeting',/\b(?:meeting notes|transcript|action items)\b/i],
  ['email',/\b(?:e-?mail|subject line)\b/i],
  ['sheet',/\b(?:spreadsheets?|xlsx|excel|csv|google sheets)\b/i],
  ['slides',/\b(?:presentations?|slides?|pitch deck|pptx|powerpoint)\b/i],
  ['data',/\b(?:dataset|charts?|data analysis|analy[sz]e|metrics|statistics|trends?)\b/i],
  ['edit',/\b(?:edit|proofread|rewrite|rephrase|polish|grammar)\b/i],
  ['creative',/\b(?:story|poem|fiction|novel|character dialogue)\b/i],
  ['career',/\b(?:resume|résumé|cv|cover letter|job interview|career)\b/i],
  ['design',/\b(?:ui|ux|layout|wireframe|color palette|typography)\b/i],
  ['math',/\b(?:math|algebra|equation|calculus|integral|derivative|calculate|geometry)\b/i],
  ['reason',/\b(?:logic|reasoning|puzzle|prove|deduce)\b/i],
  ['study',/\b(?:teach|quiz|tutor|study|learn|explain)\b/i],
  ['research',/\b(?:research|fact[- ]?check|verify|sources?|citations?)\b/i],
  ['decision',/\b(?:compare|choose between|trade-?offs?|versus|which is better)\b/i],
  ['ideas',/\b(?:brainstorm|ideas|creative approaches)\b/i],
  ['plan',/\b(?:roadmap|milestones?|project plan|implementation plan|strategy)\b/i],
  ['business',/\b(?:marketing|brand|sales|business|advertising|campaign)\b/i],
  ['travel',/\b(?:travel|itinerary|vacation|trip)\b/i],
  ['recipe',/\b(?:recipe|cook|bake|ingredients)\b/i],
  ['writing',/\b(?:write|draft|blog|article|essay|caption)\b/i],
]
export const addFollowUp=/^(?:(?:hey )?wood[, ]+|please |(?:can|could|would) you |i (?:want|need) you to )*(?:add|schedule|save) (?:it|that|this)(?: (?:please|now))?[.!?]*$/i

export function detect(text:string,p:Preferences){
  const q=text.trim()
  if(!q)return 'chat'
  if(addFollowUp.test(q)||/[, .!]+(?:please )?(?:remind|rememm?ber) me(?: please)?[.!?]*$/i.test(q))return 'chat'
  if(/^(?:(?:hey )?wood[, ]+|please |(?:can|could|would) you |i (?:want|need) you to )*(?:schedule|book|remind me|(?:make|create|add|set)(?: me)? (?:an? )?(?:task|to-?do|date|appointment|meeting|event|reminder|calendar event))\b/i.test(q))return 'chat'
  if(/^(?:please )?(?:add (?:a )?task|task|todo|jot down|write down|save a note|remember|remind me|teach wood|schedule|every (?:weekday|day|morning)|open (?:my |the )?(?:code lab|code workspace))\b/i.test(q))return 'chat'
  const custom=p.customJobs.find(c=>c.keywords.split(',').some(k=>k.trim()&&q.toLowerCase().includes(k.trim().toLowerCase())))
  if(custom)return custom.id
  for(const [key,test] of rules){
    if(key==='image'&&(!/^(?:photo|image|picture|portrait|illustration|poster|logo|wallpaper|draw|paint|illustrate|imagine|create|generate|make|design|give|show|render|produce|send|please|wood|hey wood|can you|could you|would you|i want|i need|i['’]d like|help me)\b/i.test(q)||
      /\b(?:explain|describe|caption|analy[sz]e|translate|how to|prompt for|code for|write|debug|do not|don['’]t)\b/i.test(q)))continue
    if(test.test(q))return key
  }
  return 'chat'
}

export function nextJob(text:string,choice:string,p:Preferences,previous?:Schema['Exchange'],lastJob?:string){
  if(choice!=='auto')return choice
  const id=detect(text,p)
  if(!previous||id!=='chat'||!/^(?:please )?(?:continue|try again|expand (?:on )?(?:it|that|this)|make (?:it|this|that)|shorten it|add (?:a |an )?(?:section|paragraph|chapter)|now (?:make|add|change|use)|change (?:the|it)|revise (?:it|this))\b/i.test(text.trim()))return id
  const prior=lastJob||fileJob(previous.label)||detect(previous.question,p)
  return ['image','search','files','vision','agent'].includes(prior)?id:prior
}
export function jobName(id:string,p:Preferences){
  return jobs[id]||p.customJobs.find(c=>c.id===id)?.name||'General chat'
}
export function targetFor(id:string,p:Preferences){
  return p.jobs[id]??(['debug','tests'].includes(id)?p.jobs.code:undefined)
}
export function routeFor(id:string,p:Preferences,privateDraft=false){
  const t=targetFor(id,p)
  if(!t||p.compare&&id!=='agent'&&id!=='files'&&id!=='vision')return p
  if((privateDraft||p.localOnly)&&!['ollama','magnitude','local'].includes(t.provider))
    return {...p,localOnly:true,auto:true,compare:false}
  return {...p,auto:false,compare:false,mode:t.provider,jobModel:true,models:{...p.models,[t.provider]:t.model}}
}
export function instruction(id:string,p:Preferences){
  if(id==='chat')return ''
  if(id==='sheet')return 'For a spreadsheet request, return a short # title and a Markdown pipe table with column headers and a separator row. Use one row per record, plain numbers for numeric cells, and units in headers. Do not invent missing values. Use a ## heading for each additional sheet. Omit code fences, links and commentary. WOOD creates the Excel file.'
  if(id==='slides')return 'For a presentation request, write the complete slides in Markdown. Use one # title for the deck and a ## heading for each content slide, followed by 2–5 concise bullets. No slide numbers, horizontal rules, fenced blocks, download links or preamble. WOOD creates an editable PowerPoint file.'
  if(id==='document')return 'Write the complete, polished document itself. Start with a short # title in the requested language, then use ## headings, paragraphs, lists and simple Markdown tables where useful. Use only supplied facts for names, amounts and dates. Omit preambles, download links, HTML, outer code fences and closing commentary. WOOD creates the Word and PDF files.'
  if(['code','debug','tests'].includes(id))return 'For code requests, provide complete usable code in fenced blocks with the language after the opening fence. Keep each file separate. Do not claim execution.'
  return p.customJobs.find(c=>c.id===id)?.instruction||`Specialty: ${jobName(id,p)}.`
}
export async function discoverLocal(){
  const choices:Schema['CompareTarget'][]=[]
  await Promise.all((['ollama','magnitude'] as const).map(async provider=>{
    try{
      const result=await api<{models:string[]}>('v1/models',{provider},AbortSignal.timeout(4500))
      for(const model of result.models)if(/^[\w.:/@-]{1,180}$/.test(model)&&!/embed|rerank|cloud/i.test(model)&&!looksSecret(model))
        choices.push({model,provider})
    }catch{/* The other engine may still be available. */}
  }))
  return choices
}
