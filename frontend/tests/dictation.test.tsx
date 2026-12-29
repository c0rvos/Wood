import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  class Recognition {
    static instances: Recognition[] = []
    lang = ''
    onresult: ((event: {results: {transcript: string}[][]}) => void) | null = null
    onerror: ((event: {error: string}) => void) | null = null
    onend: (() => void) | null = null
    starts = 0
    stops = 0
    constructor() { Recognition.instances.push(this) }
    start() { this.starts += 1 }
    stop() { this.stops += 1 }
  }
  return { Recognition }
})

vi.mock('../src/voice', () => ({ Recognition: mocks.Recognition }))

import { useDictation } from '../src/useDictation'

function result(transcript: string) {
  return { results: [[{ transcript }]] }
}

function setup() {
  let draft = ''
  const write = vi.fn((update: (old: string) => string) => { draft = update(draft) })
  const options = { show: vi.fn(), write, notify: vi.fn() }
  const hook = renderHook(() => useDictation(options))
  return { ...hook, options, draft: () => draft }
}

beforeEach(() => {
  mocks.Recognition.instances = []
})

afterEach(() => {
  cleanup()
})

describe('browser dictation lifecycle', () => {
  it('ignores results from a replaced recognition session', () => {
    const { result: hook, draft } = setup()
    act(() => hook.current.dictate())
    const first = mocks.Recognition.instances[0]
    act(() => hook.current.dictate())
    const second = mocks.Recognition.instances[1]

    act(() => first.onresult?.(result('stale phrase')))
    expect(draft()).toBe('')

    act(() => second.onresult?.(result('fresh phrase')))
    expect(draft()).toBe('fresh phrase')
  })

  it('stops after one phrase and invalidates callbacks after stop', () => {
    const { result: hook, draft } = setup()
    act(() => hook.current.dictate())
    const speech = mocks.Recognition.instances[0]

    act(() => speech.onresult?.(result('one phrase')))
    expect(draft()).toBe('one phrase')
    expect(speech.stops).toBe(1)
    expect(hook.current.listening).toBe(false)

    act(() => speech.onresult?.(result('late phrase')))
    expect(draft()).toBe('one phrase')

    act(() => hook.current.dictate())
    const next = mocks.Recognition.instances[1]
    act(() => hook.current.stop())
    act(() => next.onresult?.(result('after stop')))
    expect(draft()).toBe('one phrase')
  })
})
