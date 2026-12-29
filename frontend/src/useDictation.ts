import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import type { Panel } from './Panels'
import { Recognition } from './voice'

type Options = {
  show: Dispatch<SetStateAction<Panel | null>>
  write: Dispatch<SetStateAction<string>>
  notify: (message: string) => void
}

export function useDictation({ show, write, notify }: Options) {
  const [listening, setListening] = useState(false)
  const mic = useRef<InstanceType<NonNullable<typeof Recognition>>>(null)

  function stop() {
    const speech = mic.current
    // Invalidate callbacks before stopping: a stopped engine can still deliver
    // a queued result, and must not write into a later dictation session.
    mic.current = null
    setListening(false)
    try { speech?.stop() } catch { /* The recognizer may already have ended. */ }
  }

  function dictate() {
    if (!Recognition) return
    stop()
    show(null)
    const speech = new Recognition()
    speech.lang = navigator.language
    speech.onresult = e => {
      if (mic.current !== speech) return
      const transcript = e.results[0]?.[0]?.transcript
      if (!transcript) return
      write(old => (old + ' ' + transcript).trim().slice(0, 8000))
      stop()
    }
    speech.onerror = e => {
      if (mic.current !== speech) return
      stop()
      notify(e.error === 'not-allowed' ? 'Microphone permission denied.' : 'Voice input unavailable. Try typing instead.')
    }
    speech.onend = () => {
      if (mic.current !== speech) return
      mic.current = null
      setListening(false)
    }
    mic.current = speech
    try {
      speech.start()
      setListening(true)
    } catch {
      if (mic.current === speech) { mic.current = null; setListening(false) }
      notify('Could not start the microphone.')
    }
  }

  useEffect(() => () => {
    const speech = mic.current
    mic.current = null
    try { speech?.stop() } catch { /* The recognizer may already have ended. */ }
  }, [])
  return { listening, mic, dictate, stop }
}
