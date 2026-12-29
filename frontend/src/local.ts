import { useEffect, useState } from 'react'

export const scenes = { lake: 'Twilight Lake', midnight: 'Midnight Blue', ember: 'Ember Valley' }
export type Scene = keyof typeof scenes
export type Item = { id: string; text: string; done: boolean; due: string; priority?:'normal'|'high'|'low'; remind_time?:string }
export type Turn = { question: string; answer: string; provider?: string; label?: string }
export type Conversation = { id: string; turns: Turn[] }

export function useSaved<T>(name: string, initial: T) {
  const key = 'wood:' + name
  const [value, setValue] = useState<T>(() => {
    try { return JSON.parse(localStorage.getItem(key) ?? 'null') ?? initial }
    catch { return initial }
  })
  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify(value)) }
    catch { window.dispatchEvent(new Event('storage-full')) }
  }, [key, value])
  return [value, setValue] as const
}

export function localDate(date = new Date()) {
  return [date.getFullYear(), String(date.getMonth()+1).padStart(2,'0'), String(date.getDate()).padStart(2,'0')].join('-')
}

export function addItem(text: string, due = ''): Item {
  return { id: crypto.randomUUID(), text, done: false, due }
}

// Keep immediate Talk commands aligned with the local Plan/Build command parser.
export function taskCommand(question: string): { text: string; due: string } | undefined {
  const match = question.match(/^(?:add (?:a )?task|task|todo)\s*:?\s+(.+)$/i)
  if (!match) return
  let text = match[1]
  let due = localDate()
  const suffix = text.match(/\s+(?:due )?(today|tomorrow|\d{4}-\d{2}-\d{2})$/i)
  if (suffix) {
    const value = suffix[1].toLowerCase()
    if (value === 'tomorrow') {
      const date = new Date()
      date.setDate(date.getDate() + 1)
      due = localDate(date)
    } else if (value === 'today') due = localDate()
    else due = value
    text = text.slice(0, suffix.index).trim()
  }
  return { text, due }
}

export function brief(tasks: Item[], today = false) {
  const open = tasks.filter(t => !t.done && (!today || t.due === localDate()))
  const heading = today ? new Date().toLocaleDateString(undefined, { weekday:'long', month:'long', day:'numeric' }) : 'Open tasks'
  return `${heading}\n` + (open.map(t => '• ' + t.text).join('\n') || 'Nothing scheduled. Type “Add task: …” to get started.')
}

export function useTimer() {
  const [clock, setClock] = useSaved('focus', { minutes: 25, left: 1500, end: 0 })
  const [now, setNow] = useState(Date.now)
  const seconds = clock.end ? Math.max(0, Math.ceil((clock.end-now)/1000)) : clock.left
  useEffect(() => {
    if (!clock.end) return
    if (seconds === 0) {
      setClock(old => ({ ...old, left: 0, end: 0 }))
      return
    }
    const tick = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(tick)
  }, [clock.end, seconds === 0])
  const label = [Math.floor(seconds/60), seconds%60].map(n=>String(n).padStart(2,'0')).join(':')
  function toggle() {
    const start = Date.now()
    setNow(start)
    setClock({ ...clock, left: seconds, end: clock.end ? 0 : start + (seconds || clock.minutes*60)*1000 })
  }
  function reset(minutes = clock.minutes) { setClock({ minutes, left: minutes*60, end: 0 }) }
  return { label, minutes: clock.minutes, running: !!clock.end, finished: !seconds, toggle, reset }
}

// Procedural water noise. No recordings, streams or microphone access.
export function playLake() {
  const ctx = new AudioContext()
  const buffer = ctx.createBuffer(2, 8*ctx.sampleRate, ctx.sampleRate)
  for (let ch=0; ch<2; ch++) {
    const wave = buffer.getChannelData(ch)
    let last = 0
    for (let i=0; i<wave.length; i++) {
      last = .987*last + (Math.random()-.5)*.042
      wave[i] = last*(.6+.23*Math.sin(i/wave.length*4*Math.PI+ch)+.12*Math.cos(i/wave.length*14*Math.PI))
    }
  }
  const source = ctx.createBufferSource()
  const volume = ctx.createGain()
  volume.gain.setValueAtTime(0,ctx.currentTime)
  volume.gain.linearRampToValueAtTime(.65,ctx.currentTime+.6)
  source.buffer = buffer
  source.loop = true
  source.connect(volume).connect(ctx.destination)
  source.start()
  return () => { void ctx.close() }
}
