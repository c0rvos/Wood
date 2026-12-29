import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../src/assistant'
import { Personal } from '../src/Personal'
import { TaskPanel } from '../src/Panels'
import { localDate, type Item } from '../src/local'

vi.mock('../src/assistant', async importOriginal => {
  const actual = await importOriginal<typeof import('../src/assistant')>()
  return { ...actual, api: vi.fn() }
})

const apiMock = vi.mocked(api)
const reminders = {
  due: [], desktop: false, toggle: vi.fn(), respond: vi.fn(), failure: '',
} as unknown as Parameters<typeof Personal>[0]['reminders']

beforeEach(() => {
  apiMock.mockReset()
  reminders.respond = vi.fn()
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('Phase 3 personal management', () => {
  it('filters tasks by overdue and completed state', async () => {
    const items: Item[] = [
      { id: '00000000-0000-4000-8000-000000000001', text: 'Old task', done: false, due: '2000-01-01', priority: 'high' },
      { id: '00000000-0000-4000-8000-000000000002', text: 'Current task', done: false, due: localDate(), priority: 'normal' },
      { id: '00000000-0000-4000-8000-000000000003', text: 'Finished task', done: true, due: '', priority: 'low' },
    ]
    apiMock.mockImplementation(route => route === 'v1/tasks' ? Promise.resolve(items) : Promise.reject(new Error(route)))
    render(<TaskPanel kind="tasks" openTasks={vi.fn()} schedule={vi.fn()} />)
    expect(await screen.findByText('Old task')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Overdue' }))
    expect(screen.getByText('Old task')).toBeTruthy()
    expect(screen.queryByText('Current task')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    expect(screen.getByText('Finished task')).toBeTruthy()
    expect(screen.queryByText('Old task')).toBeNull()
  })

  it('searches Knowledge and inserts the selected reference', async () => {
    apiMock.mockImplementation(route => route === 'v1/knowledge' ? Promise.resolve([
      { id: '00000000-0000-4000-8000-000000000001', title: 'Travel', body: 'Train at noon', tags: 'travel' },
      { id: '00000000-0000-4000-8000-000000000002', title: 'Work', body: 'Agenda', tags: 'work' },
    ]) : Promise.reject(new Error(route)))
    const attach = vi.fn()
    render(<Personal tab="knowledge" open={vi.fn()} reminders={reminders} attach={attach} query="" />)
    expect(await screen.findByText('Travel')).toBeTruthy()
    fireEvent.change(screen.getByPlaceholderText('Search titles, notes and tags'), { target: { value: 'train' } })
    expect(screen.queryByText('Work')).toBeNull()
    fireEvent.click(screen.getByText('Travel'))
    fireEvent.click(screen.getByRole('button', { name: 'Insert into draft' }))
    expect(attach).toHaveBeenCalledWith('Travel\nTrain at noon')
  })

  it('asks before allowing a calendar overlap', async () => {
    const event = {
      id: '00000000-0000-4000-8000-000000000001', title: 'Existing', start: `${localDate()}T09:00`,
      end: `${localDate()}T10:00`, all_day: 0, task_id: null, reminder: 10, alarm: null, completed: 0,
    }
    const post = vi.fn()
    apiMock.mockImplementation((route, body, _signal, method) => {
      if (route === 'v1/calendar' && !body && (!method || method === 'GET')) return Promise.resolve({ zone: 'UTC', events: [event] })
      if (route === 'v1/tasks' && !body && (!method || method === 'GET')) return Promise.resolve([])
      if (route.startsWith('v1/calendar') && body) return post(route)
      return Promise.reject(new Error(`Unexpected ${method} ${route}`))
    })
    post.mockRejectedValueOnce(Object.assign(Error('conflict'), { code: 'schedule_conflict' }))
    post.mockResolvedValueOnce(event)
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<Personal tab="calendar" open={vi.fn()} reminders={reminders} attach={vi.fn()} query="" />)
    expect(await screen.findByText('Existing')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Event' }))
    fireEvent.change(screen.getByLabelText('Event title'), { target: { value: 'Overlap' } })
    fireEvent.change(screen.getByLabelText('Start'), { target: { value: event.start } })
    fireEvent.change(screen.getByLabelText('End'), { target: { value: event.end } })
    fireEvent.click(screen.getByRole('button', { name: 'Save event' }))
    await waitFor(() => expect(post).toHaveBeenCalledTimes(2))
    expect(post.mock.calls[1][0]).toBe('v1/calendar?overlap=true')
  })

  it('snoozes a due reminder', async () => {
    const due = [{ ...{
      id: '00000000-0000-4000-8000-000000000001', title: 'Reading', start: `${localDate()}T09:00`,
      end: `${localDate()}T10:00`, all_day: 0, task_id: null, reminder: 10, alarm: 1, completed: 0,
    } }]
    const state = { ...reminders, due }
    render(<Personal tab="notifications" open={vi.fn()} reminders={state} attach={vi.fn()} query="" />)
    fireEvent.click(screen.getByRole('button', { name: 'Snooze 10m' }))
    expect(state.respond).toHaveBeenCalledWith(due[0], 'snooze')
  })
})
