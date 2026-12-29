import type { components } from './contracts'
import {android,phoneRequest} from './android'

export type Schema = components['schemas']
export const cloudApp=!!document.querySelector('meta[name="wood-cloud"]')
export const hosted = {
  anthropic:'Anthropic · Claude', cerebras:'Cerebras', cloudflare:'Cloudflare Workers AI',
  cohere:'Cohere', deepseek:'DeepSeek', fireworks:'Fireworks AI', gemini:'Google Gemini',
  groq:'Groq', huggingface:'Hugging Face', mistral:'Mistral', nvidia:'NVIDIA NIM',
  openai:'OpenAI', openrouter:'OpenRouter', sambanova:'SambaNova', together:'Together AI',
  xai:'xAI · Grok', zai:'Z.ai · GLM', custom:'Custom API',
} satisfies Record<Schema['CredentialChange']['provider'],string>
export const modes = { local:cloudApp?'Built-in':'WOOD Local', ollama:'Ollama', magnitude:'Magnitude', ...hosted }
export type Hosted = keyof typeof hosted
export type Mode = keyof typeof modes
export type WebSearchChoice = 'unknown' | 'granted' | 'denied'
export const webSearchConsentMessage = 'WOOD may send a short version of your question to DuckDuckGo for a web search. Chat history, saved memories, attachments and private drafts are not included. Allow web search?'
export const apps = { notepad:'Notepad', calculator:'Calculator', paint:'Paint' }
export type AppName = keyof typeof apps
export type ComputerTab='Desktop'|'Screen'|'Files'|'Browser'|'Remote'
export function computerCommand(text:string):ComputerTab|undefined {
  const command=text.toLowerCase().replace(/[.?!]$/,'').replace(/^(?:open|show) (?:my )?/,'')
  if(/^(?:computer control|desktop controls?|windows controls?)$/.test(command))return 'Desktop'
  if(/^(?:analy[sz]e (?:my |the )?screen|read (?:my |the )?screen|screen analysis)$/.test(command))return 'Screen'
  if(/^(?:wood files|files|file manager)$/.test(command))return 'Files'
  if(/^(?:research browser|browser automation)$/.test(command))return 'Browser'
  if(/^(?:pair (?:a |my )?(?:device|phone)|media remote|remote control)$/.test(command))return 'Remote'
}
export type Capabilities = {
  keys: Record<Hosted,'missing'|'windows'|'env'|'json'>
  key_warnings?: Partial<Record<Hosted,'windows_unavailable'|'windows_verification_failed'|'provider_storage_unavailable'>>
  windows: boolean
  models: Partial<Record<Exclude<Mode,'local'>,string>>
  free_models: string[]
  free_configurable: Hosted[]
  free_key_providers?: Hosted[]
  public_catalogs: Hosted[]
  manual_models: string[]
  custom_endpoint?: string
  cloudflare_configured: boolean
}
export const defaults = {
  mode:'local' as Mode, provider:'groq' as Hosted,
  models:{...(Object.fromEntries(Object.keys(hosted).map(id=>[id,''])) as Record<Hosted,string>),
    ollama:'', magnitude:'', openrouter:'openrouter/free'},
  auto:true, autoModels:[] as Schema['Candidate'][], localOnly:false, webSearch:false,
  webSearchChoice:'unknown' as WebSearchChoice,
  jobs:{} as Record<string,Schema['CompareTarget']>, jobModel:false,
  customJobs:[] as {id:string;name:string;keywords:string;instruction:string}[],
  picture:{engine:'auto' as Schema['Picture']['engine'],model:''},
  compare:false, targets:[] as Schema['CompareTarget'][],
  name:'', language:'', style:'balanced', instructions:'',
  guidance:[] as NonNullable<Schema['Generation']['guidance']>,
  temperature:.7, maxTokens:2048, history:6,
  memoryFor:[] as Mode[], sendOnEnter:true, showShortcuts:true, appShortcuts:true,
}
export type Preferences = typeof defaults

// Ready-made lineup built only from models live-tested as free on the owner's keys.
// Every entry can be overridden per job in Advanced -> Models by job; choosing Auto clears an override.
export const readyJobs: Record<string, Schema['CompareTarget']> = {
  chat:{provider:'groq',model:'openai/gpt-oss-120b'},
  math:{provider:'groq',model:'openai/gpt-oss-120b'},
  reason:{provider:'groq',model:'openai/gpt-oss-120b'},
  data:{provider:'groq',model:'openai/gpt-oss-120b'},
  plan:{provider:'groq',model:'openai/gpt-oss-120b'},
  decision:{provider:'groq',model:'openai/gpt-oss-120b'},
  code:{provider:'groq',model:'qwen/qwen3.8-27b'},
  // debug and tests inherit the coding model through targetFor unless explicitly assigned.
  document:{provider:'gemini',model:'gemini-2.5-flash'},
  writing:{provider:'gemini',model:'gemini-2.5-flash'},
  edit:{provider:'gemini',model:'gemini-2.5-flash'},
  creative:{provider:'gemini',model:'gemini-2.5-flash'},
  career:{provider:'gemini',model:'gemini-2.5-flash'},
  business:{provider:'gemini',model:'gemini-2.5-flash'},
  research:{provider:'gemini',model:'gemini-2.5-flash'},
  design:{provider:'gemini',model:'gemini-2.5-flash'},
  translate:{provider:'gemini',model:'gemini-2.5-flash'},
  vision:{provider:'gemini',model:'gemini-2.5-flash'},
  files:{provider:'gemini',model:'gemini-2.5-flash'},
  search:{provider:'groq',model:'openai/gpt-oss-20b'},
  summary:{provider:'groq',model:'openai/gpt-oss-20b'},
  ideas:{provider:'groq',model:'openai/gpt-oss-20b'},
  email:{provider:'gemini',model:'gemini-3.5-flash-lite'},
  meeting:{provider:'gemini',model:'gemini-3.5-flash-lite'},
  study:{provider:'gemini',model:'gemini-3.5-flash-lite'},
  slides:{provider:'gemini',model:'gemini-3.5-flash-lite'},
  travel:{provider:'gemini',model:'gemini-3.5-flash-lite'},
  recipe:{provider:'gemini',model:'gemini-3.5-flash-lite'},
}
export const readyAuto: Schema['Candidate'][] = [
  {provider:'groq',model:'openai/gpt-oss-120b',priority:0,capabilities:['chat','reasoning']},
  {provider:'groq',model:'qwen/qwen3.8-27b',priority:1,capabilities:['chat','coding']},
  {provider:'gemini',model:'gemini-2.5-flash',priority:2,capabilities:['chat','long_context']},
  {provider:'groq',model:'openai/gpt-oss-20b',priority:3,capabilities:['chat']},
  {provider:'gemini',model:'gemini-3.5-flash-lite',priority:4,capabilities:['chat']},
  {provider:'openrouter',model:'openrouter/free',priority:5,capabilities:['chat']},
]
export function withReadyLineup(saved: Partial<Preferences>): Partial<Preferences> {
  return { ...saved, jobs: {...readyJobs, ...(saved.jobs ?? {})},
    autoModels: saved.autoModels?.length ? saved.autoModels : readyAuto }
}
export const looksSecret = (text:string) =>
  /-----begin [^-]*private key|(?:password|api[_ -]?key|access[_ -]?token)\s*(?::|=|\bis\b)\s*['"]?[^\s'"]{4,}|(?:sk-|gsk_|ghp_|AIza|AQ\.)[\w-]{15,}|(?:nvapi-|xai-|csk-|fw_|github_pat_)[\w-]{24,}|bearer\s+[a-z0-9._-]{12,}/i.test(text)

const errors: Record<string,string> = {
  image_offline:'Choose an image engine in Advanced → Models by job. For local Windows photos, run .venv-win\\Scripts\\python.exe -m backend.photo in the project folder.',
  photo_missing:'Install DreamShaper from the project folder with .venv-win\\Scripts\\python.exe -m backend.photo (2.2 GB).',
  image_missing:'This image or checkpoint is unavailable. Refresh the image models in Advanced.',
  image_failed:'The image engine could not produce a valid picture. Try another prompt or model.',
  image_busy:'An image is still being generated. Please try again when it finishes.',
  search_private:'Use a short public search, without personal details or links.',
  search_empty:'No reliable results came back. Try another search or check your connection.',
  analysis_prompt:'Keep your file question within 1,800 characters.',
  unsupported_file:'Choose a PDF, Office document, PNG, JPEG, WebP or text file.',
  unreadable_file:'Could not extract this file. Try a text-based PDF, an unlocked Office document, an image or UTF-8 text under 1 MB.',
  magnitude_offline:'Start Magnitude on this PC (port 10100), then refresh models.',
  magnitude_missing:'Choose an installed model from Magnitude and try again.',
  invalid_lesson:'Use a more specific question and remove any sensitive information.',
  lesson_missing:'That example has already been removed. Reopen WOOD Local.',
  invalid_workflow:'Check step inputs. Events use HH:MM followed by a title. Keep tasks and memories under 500 characters.',
  workflow_changed:'This workflow changed. Refresh Routines before trying again.',
  workflow_limit:'Use at most 12 expanded steps or proposed actions.',
  workflow_csv:'Use a UTF-8 CSV with Task or CONTENT and optional Due (YYYY-MM-DD). Include 1–12 open tasks, without formulas or secrets.',
  plugin_missing:'This plugin is missing. Edit the workflow to choose an installed plugin.',
  plugin_used:'Remove this plugin from saved workflows before uninstalling.',
  desktop_required:'Open the WOOD desktop app using run.bat to use this feature.',
  backup_busy:'Another backup is being prepared. Try again shortly.',
  backup_failed:'Could not create the backup. Check available disk space and database access.',
  project_denied:'Choose an accessible local project folder. Protected folders and links are excluded.',
  source_denied:'Choose a supported UTF-8 source file up to 256 KiB. Hidden files, sensitive names, links and reserved paths are excluded.',
  source_unchanged:'The file already matches your draft.',
  review_expired:'The review expired or its contents changed. Review the action again.',
  git_missing:'Install Git for Windows and restart WOOD.',
  git_config:'This repository uses filters, includes or a redirected worktree. Use a standard repository for Git controls.',
  git_large:'The Git output exceeds 2 MB. Narrow your changes using the terminal.',
  git_changed:'Refresh Git. The change is missing or cannot be reviewed as text.',
  git_failed:'Git could not complete the operation. Check the repository and its permissions.',
  git_identity:'Set user.name and user.email for this repository before committing.',
  terminal_busy:'Stop the current command before starting another.',
  terminal_failed:'Could not run this PowerShell job. Check Windows permissions and try again.',
  mcp_config:'Check .wood/mcp.json. Use absolute local executable paths and an array of arguments.',
  mcp_changed:'The MCP configuration changed. Discover tools again.',
  mcp_arguments:'Enter tool arguments as a JSON object.',
  mcp_failed:'Check the MCP executable, tool schema and arguments. Calls time out after 25 seconds.',
  voice_unavailable:'Windows speech is unavailable. Open the desktop app and check your installed speech languages.',
  voice_private:'This text may contain credentials. Reading stopped.',
  window_missing:'That window changed. Refresh the window list.',
  file_denied:'Use one plain UTF-8 file name ending in .txt, .md, .json or .csv. Links and paths are blocked.',
  file_too_large:'Choose a file up to 128 KiB.',
  file_exists:'That name is in use. Choose another name.',
  file_changed:'This file changed or moved. Reopen it before saving.',
  file_confirmation:'Confirm the file operation first.',
  invalid_frame:'Choose a smaller PNG or JPEG image.',
  browser_missing:'Install Microsoft Edge or Google Chrome to use the research browser.',
  browser_busy:'Another WOOD tab is using the research browser. End that session first.',
  browser_failed:'Could not load the page. Check the connection and try a new search.',
  invalid_search:'Enter a short search without credentials.',
  browser_expired:'This session has ended. Start another search.',
  link_unavailable:'That link is unavailable in this browser session.',
  remote_expired:'The remote session ended. Start a new pairing to reconnect.',
  remote_unavailable:'Could not start the remote. Check your private network connection.',
  remote_busy:'A remote session is already open. Stop it in the original tab.',
  pairing_code:'The pairing code did not match. Three incorrect attempts end the session.',
  mobile_code:'Code mismatch. Start pairing again.',
  phone_unavailable:'Open WOOD on Android, finish any pending request and remove sensitive text.',
  mobile_unavailable:'Could not start phone sync. Check your private Wi-Fi address and try again.',
  remote_changed:'That request is no longer waiting for approval.',
  schedule_conflict:'That time overlaps another event.',
  schedule_format:'Try “Schedule study tomorrow at 18:00 for 45 minutes” or “Remind me to stretch in 20 minutes”.',
  task_missing:'This task was removed. Choose another task or unlink it.',
  invalid_calendar:'Choose a valid .ics file with 1 to 1,000 events.',
  invalid_agent_plan:'Could not create a valid plan. Try up to 12 short steps, one per line.',
  run_changed:'This run changed. Reload before approving.',
  run_missing:'This run was deleted.',
  approval_required:'Move the plan into Build to review actions before approval.',
  unauthorized:'Check WOOD_API_TOKEN and restart both servers.',
  missing_key:'Save an API key in Settings → Models.',
  invalid_key:'This key was not accepted. Check your provider and API key.',
  invalid_nvidia_key:'NVIDIA NIM requires an API key starting with nvapi-. Get a key from the NVIDIA provider console.',
  vault_unavailable:'Windows Credential Manager could not complete the change. Your saved key was not deleted; check Windows Credential Manager.',
  invalid_provider_config:'Check .wood/api-models.json for invalid JSON, provider names, keys or model IDs. No changes were made.',
  provider_storage_unavailable:'Cannot access .wood/api-models.json. Check the file and folder permissions.',
  access_denied:'This account cannot use the selected model.',
  model_missing:'Select an available chat model in Settings → Models.',
  rate_limit:'The provider limit was reached. Try later or select another model.',
  billing_required:'This provider requires credit. No other model was contacted.',
  model_timeout:'The model timed out. Try a smaller model or less history.',
  free_only:'This model is outside the server’s free usage policy. Choose an eligible model.',
  no_private_model:'No local chat model is available. Install one in Ollama to keep this request local.',
  private_only:'This request requires local inference. Choose Ollama or remove sensitive information.',
  no_eligible_model:'Auto found no available model. Start Ollama or save a free provider key in Models.',
  no_chat_models:'No eligible chat models were found. Your saved key was left unchanged.',
  context_limit:'The message exceeds this model’s configured context limit.',
  incomplete_response:'The stream ended early. The incomplete reply was not saved.',
  response_limit:'The reply exceeded the message limit.',
  endpoint_missing:'Configure the account ID or custom endpoint in the server .env.',
  storage_unavailable:'Conversation storage is unavailable. Check your connection and database configuration.',
  revision_conflict:'This chat changed on another device. Reopen the chat to see the latest version.',
  invalid_session:'Sign-in failed. Check the owner account and password.',
  secret_detected:'Possible credential detected. WOOD did not save this content.',
  memory_length:'Use between 1 and 500 characters for a memory.',
  memory_conflict:'This memory changed or already exists. Reopen Memory to review it.',
  sign_in_required:'Your session expired. Sign in again.',
  auth_rate_limit:'Too many attempts. Please try again later.',
  auth_unavailable:'Supabase Auth is unavailable.',
  invalid_options:'The model rejected the request. Check the model ID, token limit and context length.',
  provider_offline:'Could not reach the API provider.',
  ollama_offline:'Ollama is not reachable on 127.0.0.1:11434. Start Ollama and refresh.',
  ollama_missing:'This model is not installed locally. Refresh the Ollama model list.',
  empty_response:'No answer returned. Try increasing the output token limit.',
  invalid_response:'The provider did not return a text response.',
  provider_error:'The provider could not complete this request.',
  invalid_request:'Check the model ID and message length.',
  app_unavailable:'This Windows app is unavailable.',
  pet_unavailable:'Could not switch the WOOD helper on or off. Check Windows desktop access and your WOOD installation.',
}

export function apiError(code:string) {
  if(code==='sign_in_required') window.dispatchEvent(new Event('wood-sign-out'))
  return Object.assign(Error(errors[code] ?? 'WOOD could not complete this request.'),{code})
}

export async function request(route:string, body?:object, signal?:AbortSignal,method?:string) {
  const offline = android?'Check Wi-Fi and keep WOOD open on your paired PC.':cloudApp?'Cannot reach WOOD. Check your connection and reconnect.':'Cannot reach WOOD. Start the local backend and try again.'
  let response: Response
  try {
    response = android?await phoneRequest(route,method??(body?'POST':'GET'),JSON.stringify(body??{}),signal??AbortSignal.timeout(30000)):await fetch('/api/'+route, {
      headers:{'X-Wood-Client':'local','Content-Type':'application/json'},
      method:method ?? (body?'POST':'GET'), body:JSON.stringify(body), signal:signal ?? AbortSignal.timeout(30000),
    })
  } catch { throw Error(offline) }
  if(!response.ok) {
    const data = await response.json().catch(()=>null)
    if(data?.error) throw apiError(data.error)
    throw Error(offline)
  }
  return response
}

export async function api<T>(route:string, body?:object, signal?:AbortSignal, method?:string): Promise<T> {
  return (await request(route,body,signal,method)).json()
}

export function modelName(prefs:Preferences) {
  return prefs.auto ? 'Auto · local first' : prefs.mode==='local' ? modes.local : prefs.models[prefs.mode] || modes[prefs.mode]
}

export function webSearchAllowed(p:Preferences, privateDraft=false) {
  return !!p.webSearch && p.webSearchChoice==='granted' && !p.localOnly && !privateDraft
}

export function searchConsentNeeded(p:Preferences,question:string,explicit=false,privateDraft=false) {
  return !p.localOnly && !privateDraft && p.webSearchChoice==='unknown' && (explicit||/\?\s*$/.test(question))
}

export function preferences(saved:Partial<Preferences>):Preferences {
  const hasSavedSearch=Object.hasOwn(saved,'webSearch')
  const webSearch=hasSavedSearch ? !!saved.webSearch : false
  const webSearchChoice=saved.webSearchChoice ?? (hasSavedSearch?(webSearch?'granted':'denied'):'unknown')
  return {...defaults, ...saved, webSearch, webSearchChoice,
    auto:saved.auto ?? (!saved.mode || saved.mode==='local'),
    models:{...defaults.models,...saved.models}}
}
