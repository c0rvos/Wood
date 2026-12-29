import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createRef } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, hosted, preferences, type Capabilities, type Schema } from '../src/assistant'
import type { Account } from '../src/Account'
import type { Item } from '../src/local'
import type { useLibrary } from '../src/library'
import type { useVoice } from '../src/VoiceControls'
import { ChatLog } from '../src/ChatLog'
import { Composer } from '../src/Composer'
import { MemoryPanel, TaskPanel } from '../src/Panels'
import { SettingsPanel } from '../src/Settings'
import { autoPreferences } from '../src/autoModels'
import { nextJob, routeFor } from '../src/jobs'

vi.mock('../src/assistant', async importOriginal => {
  const actual = await importOriginal<typeof import('../src/assistant')>()
  return { ...actual, api: vi.fn() }
})

const apiMock = vi.mocked(api)
const account: Account = { storage: 'local', authenticated: true, profile: null }
const library = {
  loading: false, unsaved: false, error: '', retry: vi.fn(),
} as unknown as ReturnType<typeof useLibrary>
const voice = {
  running: false, speak: vi.fn(), stop: vi.fn(),
} as unknown as ReturnType<typeof useVoice>

function capabilities(): Capabilities {
  const keys = Object.fromEntries(Object.keys(hosted).map(id => [id, 'missing'])) as Capabilities['keys']
  return {
    keys, windows: false, models: {}, free_models: [], free_configurable: [],
    public_catalogs: [], manual_models: [], cloudflare_configured: false,
  }
}

function chatProps(): Parameters<typeof ChatLog>[0] {
  const turn: Schema['Exchange'] = {
    turn_id: 'turn-1', question: 'Hello WOOD', answer: 'A local answer',
    provider: 'local', label: 'WOOD · local',
  }
  return {
    active: true, work: 'talk', notify: vi.fn(), run: null, actionCard: null,
    pending: '', deciding: false, groups: [[turn]], draft: '', live: [], partial: '',
    selection: undefined, library, failure: '', imageMode: false,
    log: createRef<HTMLDivElement>(), voice, desktop: false, localLearning: true,
    openRun: vi.fn(), setActionCard: vi.fn(), setDeciding: vi.fn(), setFailure: vi.fn(),
    setSnippet: vi.fn(), show: vi.fn(), write: vi.fn(), markPrivate: vi.fn(),
    pickJob: vi.fn(), send: vi.fn().mockResolvedValue(undefined), openWood: vi.fn(), jobSettings: vi.fn(),
  }
}

function composerProps(): Parameters<typeof Composer>[0] {
  const prefs = preferences({})
  return {
    work: 'talk', pending: '', deciding: false, reading: false, files: [], choice: 'auto',
    prefs, shape: 'square', imageMode: false, desktop: false, account, privateDraft: false,
    attachmentPrefs: prefs, comparing: false, job: 'chat', displayJob: 'chat', chosen: undefined,
    localTools: true, fileAnalysis: true, listening: false, unread: 0, draft: 'Hello', mode: prefs.mode,
    chooseMode: vi.fn(), show: vi.fn(), pickJob: vi.fn(), jobSettings: vi.fn(),
    attach: vi.fn().mockResolvedValue(undefined), setFiles: vi.fn(), markPrivate: vi.fn(),
    write: vi.fn(), notify: vi.fn(), send: vi.fn().mockResolvedValue(undefined), cancelResponse: vi.fn(),
    voice, dictation: { stop: vi.fn() }, input: createRef<HTMLTextAreaElement>(),
    file: createRef<HTMLInputElement>(), library, resize: vi.fn(),
  }
}

function settingsProps(): Parameters<typeof SettingsPanel>[0] {
  return {
    prefs: preferences({}), scene: 'lake', motion: true, modelsFirst: false, advancedFirst: false,
    save: vi.fn().mockResolvedValue(undefined), account, turns: [],
  }
}

beforeEach(() => {
  localStorage.clear()
  apiMock.mockReset()
  apiMock.mockImplementation(route => {
    if (route === 'v1/providers') return Promise.resolve(capabilities())
    if (route === 'v1/desktop-pet') return Promise.resolve({ available: false, enabled: false, size: 24, alerts: false })
    return Promise.reject(new Error(`Unexpected API route: ${route}`))
  })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('messaging', () => {
  it('routes reminder requests and add-it follow-ups through local Talk', () => {
    const prefs = preferences({})
    for (const message of ['I need to email Sam on Friday, remind me!', 'work on the python script tomorrow rememmber me', 'add it']) {
      expect(nextJob(message, 'auto', prefs)).toBe('chat')
    }
    expect(nextJob('add it', 'writing', prefs)).toBe('writing')
  })

  it('offers photo and document creation and shows saved document downloads', () => {
    const props=chatProps()
    const page=render(<ChatLog {...props} active={false}/>)
    fireEvent.click(screen.getByRole('button',{name:'Create photo'}))
    expect(props.pickJob).toHaveBeenCalledWith('image')
    fireEvent.click(screen.getByRole('button',{name:'Create document'}))
    expect(props.pickJob).toHaveBeenCalledWith('document')
    page.rerender(<ChatLog {...props} groups={[[{...props.groups[0][0],provider:'gemini',label:'Document · gemini-2.5-flash',answer:'# Quarterly report\n\nResults'}]]}/>)
    expect(screen.getByRole('button',{name:'Word (.docx)'})).toBeTruthy()
    expect(screen.getByRole('button',{name:'PDF'})).toBeTruthy()
  })

  it('renders a message and edits it as a new prompt', () => {
    const props = chatProps()
    render(<ChatLog {...props} />)
    expect(screen.getByText('A local answer')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Edit prompt' }))
    expect(props.write).toHaveBeenCalledWith('Hello WOOD')
    expect(props.pickJob).toHaveBeenCalledWith('auto')
  })

  it('submits the composer message', () => {
    const props = composerProps()
    render(<Composer {...props} />)
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
    expect(props.send).toHaveBeenCalledTimes(1)
  })
})

describe('tasks and memories', () => {
  it('adds a task through the API', async () => {
    let items: Item[] = [{ id: 'task-1', text: 'Existing task', done: false, due: '', priority: 'normal' }]
    apiMock.mockImplementation((route, body, _signal, method) => {
      if (route === 'v1/tasks' && method === 'GET') return Promise.resolve(items)
      if (route === 'v1/tasks' && method === 'POST') {
        items = [...items, ...(body as { items: Item[] }).items]
        return Promise.resolve(items)
      }
      return Promise.reject(new Error(`Unexpected task request: ${method}`))
    })
    render(<TaskPanel kind="tasks" openTasks={vi.fn()} schedule={vi.fn()} />)
    expect(await screen.findByText('Existing task')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('New task'), { target: { value: 'Buy tea' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(items.some(item => item.text === 'Buy tea')).toBe(true))
    const post = apiMock.mock.calls.find(call => call[3] === 'POST')
    expect(post?.[1]).toMatchObject({ items: [expect.objectContaining({ text: 'Buy tea' })] })
  })

  it('updates memory learning and pin preferences', async () => {
    let data = {
      learning: false,
      items: [{ id: 'memory-1', text: 'I like tea', learned: 0, pinned: 0 }],
    }
    apiMock.mockImplementation((route, body, _signal, method) => {
      if (route === 'v1/memories' && method === 'GET') return Promise.resolve(data)
      if (route === 'v1/memories' && method === 'PATCH') {
        data = { ...data, learning: (body as { learning: boolean }).learning }
        return Promise.resolve(data)
      }
      if (route === 'v1/memories/memory-1' && method === 'PATCH') {
        data = { ...data, items: data.items.map(item => ({ ...item, pinned: (body as { pinned: boolean | number }).pinned ? 1 : 0 })) }
        return Promise.resolve(data)
      }
      return Promise.reject(new Error(`Unexpected memory request: ${route}`))
    })
    render(<MemoryPanel knowledge={vi.fn()} />)
    expect(await screen.findByText('I like tea')).toBeTruthy()
    fireEvent.click(screen.getByRole('switch', { name: 'Learn from my messages' }))
    await waitFor(() => expect(data.learning).toBe(true))
    fireEvent.click(screen.getByRole('button', { name: 'Pin memory' }))
    await waitFor(() => expect(data.items[0].pinned).toBe(1))
  })
})

describe('settings and credential warnings', () => {
  it('enables an existing Windows key without requesting removal or asking for it again', async () => {
    const caps=capabilities()
    caps.keys.groq='windows'
    caps.free_configurable=caps.free_key_providers=['groq']
    const enabled={...caps,free_models:['groq/openai/gpt-oss-120b']}
    apiMock.mockImplementation(route=>Promise.resolve(route==='v1/providers'?caps:enabled))
    render(<SettingsPanel {...settingsProps()} prefs={preferences({auto:true,mode:'groq'})} modelsFirst/>)
    fireEvent.click(await screen.findByRole('button',{name:'Enable saved key for Auto'}))
    expect(await screen.findByText(/Auto choices: openai\/gpt-oss-120b/)).toBeTruthy()
    expect(apiMock).toHaveBeenCalledWith('v1/providers/credentials',{
      provider:'groq',key:null,billing_disabled:true,remove_windows:false,
    })
  })

  it('uses a saved free-tier key without a model picker or separate approval', async () => {
    const caps = capabilities()
    caps.free_configurable = caps.free_key_providers = ['groq']
    const saved = {...caps,keys:{...caps.keys,groq:'windows' as const},free_models:['groq/org/code-chat']}
    apiMock.mockImplementation(route => Promise.resolve(route==='v1/providers'?caps:saved))
    const onProviders = vi.fn()
    render(<SettingsPanel {...settingsProps()} prefs={preferences({auto:true,mode:'groq'})} modelsFirst onProviders={onProviders}/>)
    fireEvent.change(await screen.findByLabelText('API key'), {target:{value:'test-only-key'}})
    fireEvent.click(screen.getByRole('button',{name:'Save free-tier key'}))
    expect(await screen.findByText(/Auto choices: org\/code-chat/)).toBeTruthy()
    expect(screen.queryByLabelText('Model ID')).toBeNull()
    expect(apiMock).toHaveBeenCalledWith('v1/providers/credentials', expect.objectContaining({billing_disabled:true}))
    expect(onProviders).toHaveBeenLastCalledWith(saved)
  })

  it('uses available providers when a preset is missing and respects privacy and cost', () => {
    const caps = capabilities()
    caps.keys.groq = 'windows'
    caps.keys.openrouter = 'env'
    caps.free_configurable = ['groq','gemini']
    caps.free_models = ['groq/org/coder','groq/paid','groq/whisper','gemini/missing']
    caps.manual_models = ['groq/paid']
    const p = preferences({auto:true,jobs:{chat:{provider:'gemini',model:'missing'}}})
    const active = autoPreferences(p,caps)
    expect(routeFor('chat',active).auto).toBe(true)
    expect(active.autoModels.map(t=>t.model).sort()).toEqual(['openrouter/free','org/coder'])
    expect(active.autoModels.find(t=>t.provider==='groq')?.capabilities).toContain('coding')
    expect(autoPreferences({...p,localOnly:true},caps).autoModels).toEqual([])
    expect(p.jobs.chat.model).toBe('missing')
    caps.keys.groq = 'missing'
    expect(autoPreferences(p,caps).autoModels.map(t=>t.model)).toEqual(['openrouter/free'])
  })

  it('saves changed general preferences', async () => {
    const save = vi.fn().mockResolvedValue(undefined)
    render(<SettingsPanel {...settingsProps()} save={save} />)
    const enter = await screen.findByRole('switch', { name: 'Press Enter to send' })
    fireEvent.click(enter)
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1))
    expect(save.mock.calls[0][0].sendOnEnter).toBe(false)
  })

  it('shows the Windows credential fallback warning', async () => {
    const caps = capabilities()
    caps.keys.groq = 'windows'
    caps.key_warnings = { groq: 'windows_unavailable' }
    caps.models = { groq: 'test-model' }
    caps.free_configurable = ['groq']
    caps.free_models = ['groq/test-model']
    apiMock.mockImplementation(route => route === 'v1/providers' ? Promise.resolve(caps) : Promise.reject(new Error('Unexpected route')))
    const prefs = preferences({ mode: 'groq', provider: 'groq', auto: false })
    prefs.models.groq = 'test-model'
    render(<SettingsPanel {...settingsProps()} prefs={prefs} modelsFirst />)
    expect(await screen.findByText(/Windows Credential Manager is unavailable/)).toBeTruthy()
    expect(screen.getByText(/Key in Windows Credential Manager/)).toBeTruthy()
  })
})
