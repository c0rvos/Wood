import { useEffect, useState, type Dispatch, type RefObject, type SetStateAction } from 'react'
import type { Panel } from './Panels'

type Options = {
  desktop: boolean
  input: RefObject<HTMLTextAreaElement | null>
}

export function usePanels({ desktop, input }: Options) {
  const [panel, show]: [Panel | null, Dispatch<SetStateAction<Panel | null>>] = useState<Panel | null>(null)

  useEffect(() => {
    function openPanel(destination: string) {
      if (document.querySelector('[data-unsaved=true]')) return
      if (desktop && destination === 'developer') show('developer')
      if (destination === 'workflows') show('workflows')
      if (destination === 'runs') show('runs')
      if (destination === 'memory' || destination === 'focus' || destination === 'tasks' || destination === 'calendar' || destination === 'knowledge' || destination === 'notifications' || destination === 'computer' || destination === 'voice') show(destination)
      if (destination === 'chat') { show(null); input.current?.focus() }
    }
    if (location.hash) {
      openPanel(location.hash.slice(1))
      history.replaceState(null, '', location.pathname)
    }
    const receive = (event: Event) => openPanel((event as CustomEvent<string>).detail)
    window.addEventListener('wood-panel', receive)
    return () => window.removeEventListener('wood-panel', receive)
  }, [desktop, input])

  return { panel, show }
}
