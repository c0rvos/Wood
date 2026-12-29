import { useState, type Dispatch, type SetStateAction } from 'react'
import { api } from './assistant'
import type { Panel } from './Panels'
import type { Run, WorkMode } from './Agent'

type Options = {
  work: WorkMode
  setWork: Dispatch<SetStateAction<WorkMode>>
  hasFiles: boolean
  pending: boolean
  notify: (message: string) => void
  setFailure: Dispatch<SetStateAction<string>>
  clearSelection: () => void
  show: Dispatch<SetStateAction<Panel | null>>
}

export function useRunModes({ work, setWork, hasFiles, pending, notify, setFailure, clearSelection, show }: Options) {
  const [run, setRun] = useState<Run | null>(null)
  const [actionCard, setActionCard] = useState<Run | null>(null)
  const [deciding, setDeciding] = useState(false)

  async function chooseMode(next: WorkMode) {
    if (next === work || pending || deciding) return
    if (next !== 'talk' && hasFiles) return notify('Finish or remove the attached files before switching modes.')
    if (work === 'plan' && next === 'build' && run?.state === 'draft') {
      setDeciding(true)
      try {
        openRun(await api<Run>(`v1/agent/runs/${run.id}`, { revision: run.revision, action: 'build' }))
      } catch (e) {
        setFailure((e as Error).message)
      } finally {
        setDeciding(false)
      }
      return
    }
    setWork(next)
    setFailure('')
    clearSelection()
    if (next !== 'talk' && run && ((run.state === 'draft') !== (next === 'plan'))) setRun(null)
  }

  function openRun(next: Run | null) {
    setActionCard(null)
    setRun(next)
    show(previous => previous === 'developer' ? previous : null)
    setFailure('')
    if (next) setWork(next.state === 'draft' ? 'plan' : 'build')
  }

  return { work, setWork, run, setRun, actionCard, setActionCard, deciding, setDeciding, chooseMode, openRun }
}
