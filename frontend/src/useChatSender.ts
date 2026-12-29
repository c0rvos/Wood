import type { Dispatch, SetStateAction } from 'react'
import {android} from './android'
import {
  api, cloudApp, computerCommand, looksSecret, modelName, modes, searchConsentNeeded,
  webSearchAllowed, webSearchConsentMessage,
  type AppName, type ComputerTab, type Preferences, type Schema,
} from './assistant'
import { addItem, brief, localDate, taskCommand, type Item, type useTimer } from './local'
import { ask, compare, generation, type LiveAnswer } from './chat'
import { complexWork, specialize } from './skills'
import { addFollowUp, fileJob as savedJob, instruction, nextJob, replyLabel, routeFor } from './jobs'
import { research } from './Creation'
import { analyze, hostedAnalysis, type Attachment } from './Attachments'
import { daySummary } from './Personal'
import { desktop, readRun, type useVoice } from './VoiceControls'
import type { Run, WorkMode } from './Agent'
import type { Panel } from './Panels'
import type { Account } from './Account'
import type { useLibrary } from './library'

type Voice = ReturnType<typeof useVoice>
type Options = {
  library: ReturnType<typeof useLibrary>
  account: Account
  turns: Schema['Exchange'][]
  current: string
  draft: string
  pending: string
  files: Attachment[]
  reading: boolean
  listening: boolean
  work: WorkMode
  actionCard: Run | null
  deciding: boolean
  choice: string
  recentJob: { id: string; kind: string } | undefined
  prefs: Preferences
  automatic: Preferences
  privateDraft: boolean
  localLearning: boolean
  localTools: boolean
  shape: 'square' | 'landscape' | 'portrait'
  team: 'solo' | 'auto' | 'always'
  interpret: boolean
  timer: ReturnType<typeof useTimer>
  request: { current: AbortController | null }
  input: { current: HTMLTextAreaElement | null }
  voiceRef: { current: Voice | null }
  setPrefs: Dispatch<SetStateAction<Preferences>>
  saveDevice: (prefs: Partial<Preferences>) => void
  setFailure: Dispatch<SetStateAction<string>>
  show: Dispatch<SetStateAction<Panel | null>>
  notify: (message: string) => void
  openRun: (run: Run | null) => void
  setWork: Dispatch<SetStateAction<WorkMode>>
  setRun: Dispatch<SetStateAction<Run | null>>
  setActionCard: Dispatch<SetStateAction<Run | null>>
  setPending: Dispatch<SetStateAction<string>>
  write: Dispatch<SetStateAction<string>>
  streamText: Dispatch<SetStateAction<string>>
  setLive: Dispatch<SetStateAction<LiveAnswer[]>>
  selected: Dispatch<SetStateAction<Schema['Selection'] | undefined>>
  markPrivate: Dispatch<SetStateAction<boolean>>
  chooseJob: Dispatch<SetStateAction<string>>
  rememberJob: Dispatch<SetStateAction<{ id: string; kind: string } | undefined>>
  setFiles: Dispatch<SetStateAction<Attachment[]>>
  setComputerTab: Dispatch<SetStateAction<ComputerTab>>
  openWood: (example?: { question: string; answer: string }) => void
  schedule: (item?: Item) => void
  openHistory: () => void
  launch: (app: AppName) => void
  jobSettings: () => void
  describeRoutine: Dispatch<SetStateAction<string>>
  searchNotes: Dispatch<SetStateAction<string>>
}

export function useChatSender(o: Options) {
  const {
    library, account, turns, current, draft, pending, files, reading, listening, work,
    actionCard, deciding, choice, recentJob, prefs, automatic, privateDraft, localLearning,
    localTools, shape, team, interpret, timer, request, input, voiceRef, setPrefs, saveDevice,
    setFailure, show, notify, openRun, setWork, setRun, setActionCard, setPending, write,
    streamText, setLive, selected, markPrivate, chooseJob, rememberJob, setFiles, setComputerTab,
    openWood, schedule, openHistory, launch, jobSettings, describeRoutine, searchNotes,
  } = o
  const { mode } = prefs
  const last = turns.at(-1)
  const priorJob = recentJob && recentJob.id === last?.turn_id ? recentJob.kind : undefined
  const fileJob = files.some(file => !!file.preview) ? 'vision' : 'files'
  const attachmentPrefs = routeFor(fileJob, prefs, privateDraft)

  function rememberWebSearchChoice(allowed: boolean, config: Preferences): Preferences {
    const webSearchChoice = allowed ? 'granted' : 'denied'
    setPrefs(old => ({ ...old, webSearch: allowed, webSearchChoice }))
    const { name: _name, language: _language, style: _style, instructions: _instructions, ...device } = prefs
    saveDevice({ ...device, webSearch: allowed, webSearchChoice })
    return { ...config, webSearch: allowed, webSearchChoice }
  }

  function consentForSearch(config: Preferences, question: string, explicit = false): Preferences {
    if (config.localOnly || privateDraft) return { ...config, webSearch: false }
    if (config.webSearchChoice !== 'unknown')
      return config.webSearchChoice === 'granted' ? config : { ...config, webSearch: false }
    if (!searchConsentNeeded(config, question, explicit, privateDraft)) return { ...config, webSearch: false }
    return rememberWebSearchChoice(confirm(webSearchConsentMessage), config)
  }

  function cancelResponse(restore = true) {
    request.current?.abort()
    if (restore) write(pending)
    setPending('')
    streamText('')
    setLive([])
    selected(undefined)
  }

  function abortRequest() {
    request.current?.abort()
  }

  async function localReply(question: string) {
    const task = !localTools || !interpret ? taskCommand(question) : undefined
    if (task) {
      await api('v1/tasks', { items: [addItem(task.text, task.due)] })
      return (task.due === localDate() ? 'Added to your day: ' : 'Added to Tasks: ') + task.text
    }
    if (/^(?:show |list )?(?:my )?(?:tasks|todos)\??$/i.test(question)) return brief(await api<Item[]>('v1/tasks'))
    if (/^(?:show )?(?:my )?(?:day|today)\??$/i.test(question)) return daySummary()
    if (/^(start )?(focus|focus timer)$/i.test(question)) {
      if (!timer.running) timer.toggle()
      return `Your focus timer is running.`
    }
    const teachIt = localLearning && question.match(/^teach\s+wood\s*:\s*(.+?)\s*(?:=>|\|)\s*(.+)$/i)
    if (teachIt) {
      await api('v1/wood', { question: teachIt[1], answer: teachIt[2] })
      return `Learned! When you ask “${teachIt[1].slice(0, 80)}” in WOOD Local, I’ll use that answer.`
    }
    if (mode !== 'local') return
    if (/what(?:’s|'s| is)? (?:the )?(time|date)|what time is it/i.test(question)) return new Date().toLocaleString()
    if (/^plan my day\??$/i.test(question)) return daySummary()
  }

  async function send(spoken?: string, spokenMode: WorkMode = work, retry?: Schema['Exchange']) {
    const voice = voiceRef.current!
    if (retry && (draft || files.length || privateDraft)) return notify('Finish your current draft before retrying.')
    const question = (retry?.question ?? spoken ?? draft).trim() || (files.length ? 'Analyze the attached material.' : '')
    if (!question || pending || deciding || reading || listening || library.loading || library.unsaved) return
    if (!spoken && question === '/models') { write(''); show('mode'); return }
    if (looksSecret(question)) return setFailure('Possible credential detected. Remove secrets before sending.')
    const kind = retry?.provider === 'image' ? 'image' : retry?.provider === 'web' ? 'search':
      savedJob(retry?.label) ?? (retry && choice === 'auto' && retry.turn_id === recentJob?.id ? recentJob.kind : nextJob(question, choice, prefs, last, priorJob))
    const explicit = choice !== 'auto' || !!retry || prefs.customJobs.some(c => c.id === kind)
    const task = routeFor(kind, automatic, privateDraft)
    if (retry && ['ollama', 'magnitude'].includes(retry.provider) && !task.localOnly) {
      const remote = task.compare ? task.targets : task.auto ? task.autoModels : [{ provider: task.mode }]
      if (remote.some(t => !['ollama', 'magnitude', 'local'].includes(t.provider)) &&
          !confirm('The previous reply used a local model. Retry with the current settings, which allow hosted models?')) return
    }
    const directChat = explicit || ['image', 'document', 'debug', 'tests', 'search', 'translate', 'summary', 'email', 'writing', 'edit', 'creative', 'slides', 'sheet'].includes(kind) ||
      (kind === 'code' && !/\bcode (?:lab|workspace)\b/i.test(question))
    const allowActions = !directChat && !privateDraft
    const followUp = allowActions && interpret && localTools && spokenMode === 'talk' && !files.length && addFollowUp.test(question)
    if (actionCard?.state === 'review' && !followUp) notify('The previous proposal is still waiting in Runs.')
    setActionCard(null)
    if (files.length) {
      if (spoken || spokenMode !== 'talk') return notify('Review your attachment in Talk and press Send.')
      if (question.length > 1800) return setFailure('Keep the question within 1,800 characters for attachments.')
      if (privateDraft && account.storage === 'supabase' && !confirm('This conversation syncs to Supabase. Include this analysis in your cloud history?')) return
      const hosted = hostedAnalysis(attachmentPrefs)
      const share = !!hosted && !privateDraft && confirm(`Share the question, extracted excerpts and resized images with ${hosted} / ${modelName(attachmentPrefs)} once? Cancel uses local inspection.`)
      const controller = new AbortController()
      request.current = controller
      voice.stop(); setFailure(''); setPending(question); write(''); selected(undefined); streamText('Analyzing attachments…')
      try {
        const result = await analyze(files, question, attachmentPrefs, controller.signal, share)
        if (controller.signal.aborted) return
        const title = files.map(f => f.name).join(', ')
        setFiles([]); markPrivate(false); setPending(''); streamText('')
        await library.append(current || crypto.randomUUID(), [{ turn_id: crypto.randomUUID(), question: `${question}\n📎 ${title}`,
          answer: result.answer, provider: 'analysis', label: result.label }], false)
      } catch (e) {
        if (!controller.signal.aborted) { setPending(''); streamText(''); write(question); setFailure((e as Error).message) }
      }
      return
    }
    if (!spoken && voice.running) voice.stop()
    if (spoken && spokenMode !== work) { setWork(spokenMode); setRun(null) }
    const needsReview = spokenMode === 'talk' && allowActions && (( (!localLearning || cloudApp || !interpret) && /^(?:schedule|remind me to)[: ]/i.test(question)) ||
      (!!spoken && /^(?:remember|save memory)[: ]/i.test(question)))
    if (spokenMode !== 'talk' || needsReview) {
      if (needsReview) { setWork('build'); setRun(null) }
      const controller = new AbortController()
      request.current = controller
      setFailure(''); setPending(question); write('')
      try {
        const result = await api<Run>('v1/agent/runs', {
          mode: needsReview ? 'build' : spokenMode, request: generation(question, routeFor('agent', automatic, privateDraft), [], [], privateDraft)
        }, controller.signal)
        if (!controller.signal.aborted) { openRun(result); markPrivate(false); voice.reply(readRun(result)) }
      } catch (e) {
        if (!controller.signal.aborted) { voice.stop(); write(question); setFailure((e as Error).message) }
      } finally { if (!controller.signal.aborted) setPending('') }
      return
    }
    if (privateDraft && account.storage === 'supabase' &&
       !confirm('This conversation syncs to Supabase. Include this draft in your cloud history?')) return
    setFailure('')
    if (allowActions && /^(?:(?:show |list )?(?:my )?(?:memories|memory)|what do you (?:know|remember) about me)\??$/i.test(question)) {
      show('memory'); write(''); return
    }
    if (allowActions) {
      if (desktop && localLearning && /^(?:pair (?:my )?phone|phone sync|sync (?:my )?phone)[.!]?$/i.test(question)) {
        show('mobile'); write(''); return
      }
      if (localLearning && /^(?:open |show )?(?:wood local|wood learning|learned answers)[.!]?$/i.test(question)) {
        openWood(); write(''); return
      }
      if (/^(?:open |show )?(?:my )?(?:workflows|routines|automation)[.!]?$/i.test(question)) {
        show('workflows'); write(''); return
      }
      if (desktop && /^(?:open |show )?(?:developer workspace|code workspace)\.?$/i.test(question)) {
        show('developer'); write(''); return
      }
      const control = computerCommand(question)
      if (control && !cloudApp&&!android) { setComputerTab(control); show('computer'); write(''); return }
      const note = question.match(/^(?:(?:search|find|show|open) (?:my )?(?:knowledge|notes)\b(?:\s*:\s*|\s+)?(.*)|(?:my )?(?:knowledge|notes))$/i)
      if (note) { searchNotes(note[1] || ''); show('knowledge'); write(''); return }
      if (/^(?:(?:show|open) )?(?:my )?calendar\??$/i.test(question)) { schedule(); write(''); return }
      if (/^(?:(?:show|open) )?(?:my )?(?:reminders|notifications)\??$/i.test(question)) { show('notifications'); write(''); return }
    }
    const app = question.match(/^(?:open|launch|start) (calculator|notepad|paint)[.!]?$/i)
    if (app && allowActions && !cloudApp&&!android) {
      if (!prefs.appShortcuts) return notify('Windows shortcuts are off in Advanced settings.')
      launch(app[1].toLowerCase() as AppName)
      write('')
      return
    }
    const controller = new AbortController()
    request.current = controller
    const id = current || crypto.randomUUID()
    setPending(question); write(''); streamText(''); setLive([]); selected(undefined)
    let result: { answer: string; provider: string; label: string }
    let fallback: string | undefined
    async function finish(reply: typeof result) {
      if (controller.signal.aborted) return
      setPending(''); streamText(''); markPrivate(false); chooseJob('auto')
      voice.reply(reply.provider === 'web' ? reply.answer.split('\n\n**Web sources**')[0] : reply.answer)
      const turn_id = crypto.randomUUID()
      rememberJob({ id: turn_id, kind })
      const label=reply.provider==='local'?reply.label:replyLabel(kind,reply.label)
      await library.append(id, [{ turn_id, question, answer: reply.answer, provider: reply.provider, label }],
        localLearning && !privateDraft && reply.provider !== 'local' && reply.provider !== 'web')
      requestAnimationFrame(() => input.current?.focus())
    }
    try {
      if (kind === 'image') {
        if (!localTools) throw Error('Image generation requires local WOOD storage on the PC.')
        if (question.length > 1800) throw Error('Keep the image prompt within 1,800 characters.')
        const hosted = prefs.picture.engine === 'cloudflare'
        if (hosted && (privateDraft || prefs.localOnly)) throw Error('Choose a local image engine for this private request.')
        if (hosted && !confirm(`Send just this image prompt to Cloudflare / ${prefs.picture.model} once?`)) {
          cancelResponse(false); write(question); return
        }
        streamText(hosted?'Creating your image…':'Creating your image on this PC. This may take a couple of minutes…')
        const body: Schema['Picture'] = { ...prefs.picture, prompt: question, shape, conversation: id, expected: turns.length, share: hosted, local_only: !hosted }
        const image = await api<Schema['Exchange']>('v1/images', body, controller.signal)
        if (controller.signal.aborted) return
        setPending(''); streamText(''); markPrivate(false); chooseJob('auto')
        await library.append(id, [image], false, turns.length, true)
        return
      }
      if (kind === 'search') {
        if (!localTools || privateDraft) throw Error('Search needs a public question in local Talk.')
        const searchPrefs = consentForSearch(automatic, question, true)
        return finish(await research(question, searchPrefs, controller.signal, streamText, undefined, privateDraft))
      }
      let local = allowActions ? await localReply(question) : undefined
      if (!local && interpret && allowActions && localTools &&
        !/^(?:remember(?: that)?[: ]|teach wood:)/i.test(question)) {
        const body: Schema['TalkRequest'] = {
          message: question, semantic: kind === 'chat' && !prefs.compare && (prefs.auto || mode === 'ollama' || mode === 'magnitude'),
          previous_question: followUp && !actionCard ? last?.question ?? '' : '',
          review_id: followUp ? actionCard?.id : undefined,
        }
        const intent = await api<{ panel?: Panel; run?: Run; clarify?: string; goal?: string; answer?: string; saved?: string }>(
          'v1/assistant/resolve', body, controller.signal)
        if (controller.signal.aborted) return
        if (intent.run) {
          setPending(''); setActionCard(intent.run); voice.reply(readRun(intent.run)); return
        }
        if (intent.clarify) {
          if (followUp) setActionCard(actionCard)
          setPending(''); write(followUp ? '' : question + ' '); setFailure(intent.clarify); voice.reply(intent.clarify); input.current?.focus(); return
        }
        if (intent.panel && (desktop || intent.panel !== 'mobile')) {
          setPending('')
          if(android&&intent.panel==='developer'){android.scratchpad();return}
          if(android&&intent.panel==='computer'){notify('Computer controls are available on your PC.');return}
          if (intent.panel === 'calendar') schedule()
          else if (intent.panel === 'history') openHistory()
          else {
            if (intent.panel === 'workflows') describeRoutine(intent.goal || '')
            if (intent.panel === 'knowledge') searchNotes('')
            show(intent.panel)
          }
          return
        }
        local = intent.answer
        if(intent.saved)window.dispatchEvent(new Event('wood-reminders'))
      }
      const notebook = local || privateDraft || directChat ? null : await api<{
        reply: string | null; fallback: string | null; learned: boolean; context: string[]
      }>('v1/companion', { message: question }, controller.signal)
      if (notebook?.learned) notify('WOOD saved a detail. Review it in Memory.')
      fallback = notebook?.fallback ?? undefined
      const direct = local || notebook?.reply || (!localLearning && !task.auto && task.mode === 'local' && fallback)
      const skilled = { ...task, instructions: [instruction(kind, task), specialize(question, task.instructions)].filter(Boolean).join('\n').slice(0, 2400) }
      const previous = retry ? turns.slice(0, turns.findIndex(t => t.turn_id === retry.turn_id)) : turns
      if (task.compare && !direct) {
        const batch = await compare({
          request: generation(question, skilled, previous, notebook?.context ?? [], privateDraft), targets: task.targets,
        }, controller.signal, rows => { if (!controller.signal.aborted) setLive(rows) })
        if (controller.signal.aborted) return
        setPending(''); setLive([]); markPrivate(false); chooseJob('auto')
        if (batch.errors.length) setFailure(batch.errors.join(' · '))
        voice.reply(batch.exchanges[0].answer)
        await library.append(id, batch.exchanges, localLearning && !privateDraft)
        requestAnimationFrame(() => input.current?.focus())
        return
      }
      const useTeam = localTools && !privateDraft && task.auto && team !== 'solo' &&
        (team === 'always' || complexWork(question))
      const remote = task.localOnly ? [] : task.autoModels.filter(t => !['ollama', 'magnitude'].includes(t.provider))
      const coordinate = !direct && useTeam && (!remote.length || confirm(`Let the supervisor share this question and specialist replies among your approved free models (${remote.map(t => t.provider).join(', ')})? Cancel keeps normal single-model Auto.`))
      let searchPreferences = automatic
      const generate = async (config: Preferences) => {
        const maySearch = !!(localTools && !directChat && !privateDraft && !notebook?.learned)
        const searchConfig = maySearch ? consentForSearch(config, question) : { ...config, webSearch: false }
        searchPreferences = searchConfig
        return ask({
          ...generation(question, searchConfig, previous, notebook?.context ?? [], privateDraft),
          web_search: maySearch && webSearchAllowed(searchConfig, privateDraft)
        }, controller.signal, (text, route) => {
          if (!controller.signal.aborted) { selected(route); streamText(text) }
        }, coordinate && config.auto ? { force: team === 'always', progress: streamText } : undefined)
      }
      result = direct ? { answer: direct, provider: 'local', label: local && !localLearning ? 'Built-in' : 'WOOD · local' } :
        await generate(skilled).catch(e => {
          if (localLearning && task.auto && !privateDraft && !controller.signal.aborted && ['no_eligible_model', 'no_private_model'].includes(e.code))
            return generate({ ...prefs, mode: 'local', auto: false })
          throw e
        })
      if (result.provider === 'web' && task.jobs.search && !controller.signal.aborted)
        result = await research(question, searchPreferences, controller.signal, streamText, result.answer, privateDraft)
    } catch (e) {
      if (fallback && task.auto && ['no_eligible_model', 'no_private_model'].includes((e as { code: string }).code)) {
        result = { answer: fallback, provider: 'local', label: 'WOOD · local' }
      } else {
        if (controller.signal.aborted) return
        voice.stop(); setPending(''); setLive([]); write(question); setFailure((e as Error).message)
        return
      }
    }
    await finish(result)
  }

  return { send, cancelResponse, abortRequest }
}
