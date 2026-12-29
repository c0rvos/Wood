import { cleanup, render, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, preferences } from '../src/assistant'

vi.mock('../src/assistant', async importOriginal => {
  const actual = await importOriginal<typeof import('../src/assistant')>()
  return { ...actual, api: vi.fn() }
})
vi.mock('../src/VoiceControls', () => ({ desktop: true }))
vi.mock('../src/Scratch', () => ({ default: () => null }))
vi.mock('../src/DeveloperTools', () => ({ Git: () => null, MCP: () => null, Terminal: () => null }))

import Developer from '../src/Developer'

const apiMock = vi.mocked(api)

beforeEach(() => {
  apiMock.mockReset()
  apiMock.mockImplementation(async (route, body) => {
    if (route === 'v1/developer' && (body as {action?: string})?.action === 'projects') return []
    if (route === 'v1/models') return { models: [] }
    throw new Error(`Unexpected request: ${route}`)
  })
})

afterEach(() => cleanup())

describe('developer project models', () => {
  it('discovers local models on desktop without the Talk supervisor', async () => {
    const view = render(<Developer prefs={preferences({})} team="auto" />)
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith('v1/developer', expect.objectContaining({ action: 'projects' }), expect.anything()))
    await waitFor(() => expect(apiMock.mock.calls.filter(call => call[0] === 'v1/models')).toHaveLength(2))
    view.rerender(<Developer prefs={preferences({})} team="solo" />)
    await waitFor(() => expect(apiMock.mock.calls.filter(call => call[0] === 'v1/models')).toHaveLength(2))
  })
})
