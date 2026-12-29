type SpeechInput = {
  lang: string
  start(): void
  stop(): void
  onresult: (e: {results: {transcript: string}[][]}) => void
  onerror: (e: {error: string}) => void
  onend: () => void
}
type SpeechConstructor = new () => SpeechInput
const voiceWindow = window as typeof window & {
  SpeechRecognition?: SpeechConstructor
  webkitSpeechRecognition?: SpeechConstructor
}
export const Recognition = voiceWindow.SpeechRecognition || voiceWindow.webkitSpeechRecognition
