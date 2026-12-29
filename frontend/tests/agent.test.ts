import { afterEach, describe, expect, it, vi } from 'vitest'
import { taskCommand } from '../src/local'

afterEach(() => vi.useRealTimers())

describe('Talk task commands', () => {
  it('uses the same due-date suffixes as Plan and Build', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2027, 0, 31, 12))
    expect(taskCommand('Task: Read chapter 2 tomorrow')).toEqual({
      text: 'Read chapter 2', due: '2027-02-01',
    })
    expect(taskCommand('Add task: Tea due 2027-03-15')).toEqual({
      text: 'Tea', due: '2027-03-15',
    })
    expect(taskCommand('add a task buy milk')).toEqual({
      text: 'buy milk', due: '2027-01-31',
    })
    expect(taskCommand('List tasks')).toBeUndefined()
  })
})
