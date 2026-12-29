import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../src/assistant'

vi.mock('../src/assistant', async importOriginal => {
  const actual = await importOriginal<typeof import('../src/assistant')>()
  return { ...actual, api: vi.fn() }
})

const apiMock = vi.mocked(api)
let useVoice: typeof import('../src/VoiceControls').useVoice

beforeAll(async () => {
  const meta = document.createElement('meta')
  meta.name = 'wood-desktop'
  meta.content = 'windows'
  document.head.append(meta)
  ;({ useVoice } = await import('../src/VoiceControls'))
})

function options(overrides: Record<string, unknown> = {}) {
  return {
    blocked: false, pending: false, panel: null, draft: '', work: 'talk', last: '', run: null,
    write: vi.fn(), notify: vi.fn(), close: vi.fn(), choose: vi.fn().mockResolvedValue(undefined),
    send: vi.fn().mockResolvedValue(undefined), cancel: vi.fn(), ...overrides,
  }
}

function renderVoice(initial = options()) {
  return renderHook(({ value }) => useVoice(value), { initialProps: { value: initial } })
}

beforeEach(() => {
  localStorage.clear()
  apiMock.mockReset()
  apiMock.mockImplementation(async (_route, body) => {
    const action = (body as {action?: string} | undefined)?.action
    if (action === 'stop') return { state: 'off' }
    return { state: 'active' }
  })
})

afterEach(() => {
  cleanup()
})

describe('native voice command lifecycle', () => {
  it('cancels a pending response without ending the voice conversation', async () => {
    const initial = options()
    let interrupted = false
    apiMock.mockImplementation(async (_route, body) => {
      const action = (body as {action?: string} | undefined)?.action
      if (action === 'interrupt' && !interrupted) {
        interrupted = true
        return { state: 'heard', text: 'Stop response', confidence: 1 }
      }
      if (action === 'stop') return { state: 'off' }
      return { state: 'active' }
    })
    const hook = renderVoice(initial)
    act(() => hook.result.current.start('conversation'))
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith('v1/voice', expect.objectContaining({ action: 'listen' }), expect.anything()))

    hook.rerender({ value: { ...initial, pending: true } })
    await waitFor(() => expect(initial.cancel).toHaveBeenCalled())

    expect(initial.cancel).toHaveBeenCalledWith(true)
    expect(hook.result.current.session).toBe('conversation')
  })

  it('ends the voice conversation for the explicit end command', async () => {
    const initial = options()
    apiMock.mockImplementation(async (_route, body) => {
      const action = (body as {action?: string} | undefined)?.action
      if (action === 'interrupt') return { state: 'heard', text: 'End conversation', confidence: 1 }
      if (action === 'stop') return { state: 'off' }
      return { state: 'active' }
    })
    const hook = renderVoice(initial)
    act(() => hook.result.current.start('conversation'))
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith('v1/voice', expect.objectContaining({ action: 'listen' }), expect.anything()))

    hook.rerender({ value: { ...initial, pending: true } })
    await waitFor(() => expect(hook.result.current.session).toBe('off'))
    expect(initial.cancel).toHaveBeenCalledWith(true)
  })

  it('does not cancel generation for the stop-speaking command', async () => {
    const initial = options()
    let interrupted = false
    apiMock.mockImplementation(async (_route, body) => {
      const action = (body as {action?: string} | undefined)?.action
      if (action === 'interrupt' && !interrupted) {
        interrupted = true
        return { state: 'heard', text: 'Stop speaking', confidence: 1 }
      }
      if (action === 'stop') return { state: 'off' }
      return { state: 'active' }
    })
    const hook = renderVoice(initial)
    act(() => hook.result.current.start('conversation'))
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith('v1/voice', expect.objectContaining({ action: 'listen' }), expect.anything()))

    hook.rerender({ value: { ...initial, pending: true } })
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith('v1/voice', expect.objectContaining({ action: 'interrupt' }), expect.anything()))
    await act(async () => { await Promise.resolve() })

    expect(initial.cancel).not.toHaveBeenCalled()
    expect(hook.result.current.session).toBe('conversation')
  })

  it('returns one-turn wake mode to standby after the reply', async () => {
    const send = vi.fn().mockResolvedValue(undefined)
    const initial = options({ send })
    let wakeJobs = 0
    let phraseSent = false
    apiMock.mockImplementation(async (_route, body) => {
      const action = (body as {action?: string} | undefined)?.action
      if (action === 'wake') {
        wakeJobs += 1
        return wakeJobs === 1 ? { state: 'heard', text: 'Hey WOOD', confidence: 1 } : { state: 'active' }
      }
      if (action === 'listen' && wakeJobs > 0 && !phraseSent) {
        phraseSent = true
        return { state: 'heard', text: 'Hello', confidence: 1 }
      }
      if (action === 'speak') return { state: 'finished' }
      if (action === 'stop') return { state: 'off' }
      return { state: 'active' }
    })
    const hook = renderVoice(initial)
    act(() => hook.result.current.start('wake'))
    await waitFor(() => expect(send).toHaveBeenCalledWith('Hello', 'talk'))

    act(() => hook.result.current.reply('Answer'))
    await waitFor(() => expect(hook.result.current.session).toBe('wake'))
    expect(apiMock).toHaveBeenCalledWith('v1/voice', expect.objectContaining({
      action: 'speak', text: 'Answer', barge: true,
    }), expect.anything())
  })

  it('honors the typed-reply playback preference without a voice session', async () => {
    const hook = renderVoice()
    act(() => hook.result.current.reply('Typed answer'))
    expect(apiMock).not.toHaveBeenCalled()

    cleanup()
    localStorage.setItem('wood:windows-voice', JSON.stringify({ language: '', voice: '', rate: 0, read: true }))
    apiMock.mockImplementation(async (_route, body) => {
      const action = (body as {action?: string} | undefined)?.action
      if (action === 'speak') return { state: 'finished' }
      if (action === 'stop') return { state: 'off' }
      return { state: 'active' }
    })
    const enabled = renderVoice()
    act(() => enabled.result.current.reply('Typed answer'))
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith('v1/voice', expect.objectContaining({
      action: 'speak', text: 'Typed answer', barge: false,
    }), expect.anything()))
  })

  it('does not send a recognized credential', async () => {
    const initial = options()
    apiMock.mockImplementation(async (_route, body) => {
      const action = (body as {action?: string} | undefined)?.action
      if (action === 'listen') return { state: 'heard', text: 'password=example-secret', confidence: 1 }
      if (action === 'stop') return { state: 'off' }
      return { state: 'active' }
    })
    const hook = renderVoice(initial)
    act(() => hook.result.current.start('conversation'))
    await waitFor(() => expect(initial.notify).toHaveBeenCalledWith('Possible credential heard. Voice stopped without sending.'))
    expect(initial.send).not.toHaveBeenCalled()
  })
})
