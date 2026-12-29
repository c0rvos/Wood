import { useState, type Dispatch, type SetStateAction } from 'react'
import { loadFiles, type Attachment } from './Attachments'

type Options = {
  enabled: boolean
  pending: boolean
  setFailure: Dispatch<SetStateAction<string>>
}

export function useAttachments({ enabled, pending, setFailure }: Options) {
  const [files, setFiles] = useState<Attachment[]>([])
  const [reading, setReading] = useState(false)

  async function attach(list: File[]) {
    if (!list.length || reading || pending || !enabled) return
    setReading(true)
    setFailure('')
    try {
      setFiles([...files, ...await loadFiles(list, files)])
    } catch (e) {
      setFailure((e as Error).message)
    } finally {
      setReading(false)
    }
  }

  return { files, setFiles, reading, attach }
}
