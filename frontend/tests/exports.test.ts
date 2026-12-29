import { afterEach, describe, expect, it, vi } from 'vitest'
import { unzipSync } from 'fflate'
import { documentTitle, pdfBlob, presentationBlob, spreadsheetBlob, wordBlob, word } from '../src/exports'

const createDescriptor = Object.getOwnPropertyDescriptor(URL, 'createObjectURL')
const revokeDescriptor = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL')

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
  if (createDescriptor) Object.defineProperty(URL, 'createObjectURL', createDescriptor)
  else Reflect.deleteProperty(URL, 'createObjectURL')
  if (revokeDescriptor) Object.defineProperty(URL, 'revokeObjectURL', revokeDescriptor)
  else Reflect.deleteProperty(URL, 'revokeObjectURL')
})

const read = (blob:Blob)=>new Promise<Uint8Array>((resolve,reject)=>{
  const reader=new FileReader()
  reader.onload=()=>resolve(new Uint8Array(reader.result as ArrayBuffer))
  reader.onerror=()=>reject(reader.error)
  reader.readAsArrayBuffer(blob)
})

describe('File downloads', () => {
  it('keeps spreadsheet numbers numeric, preserves IDs, and prevents formula execution', async()=>{
    const text='# Costs\n| Item | Value |\n| --- | --- |\n| 001 | 15.5 |\n| =SUM(A1) | -2 |\n\n## Staff\n| Person | Name |\n| --- | --- |\n| A | Sam |'
    const book=unzipSync(await read(await spreadsheetBlob(text)))
    const xml=new TextDecoder().decode(book['xl/worksheets/sheet1.xml'])
    expect(xml).toContain('<v>15.5</v>')
    expect(xml).not.toMatch(/<f[ >]/)
    expect(book['xl/worksheets/sheet2.xml']).toBeTruthy()
    const content=xml+new TextDecoder().decode(book['xl/sharedStrings.xml'])
    expect(content).toContain('001')
    expect(content).toContain('=SUM(A1)')
    await expect(spreadsheetBlob('Plain text')).rejects.toThrow('No table')
  })

  it('produces an editable deck with a cover and one slide per section',async()=>{
    const deck=unzipSync(await read(await presentationBlob('# Timeline\n\n## This month\n- Plan\n- Build\n\n## Next month\n- Ship')))
    const xml=(n:number)=>new TextDecoder().decode(deck[`ppt/slides/slide${n}.xml`])
    expect(xml(1)).toContain('Timeline')
    expect(xml(2)).toContain('Build')
    expect(xml(3)).toContain('Ship')
    expect(xml(3)).toContain('<a:t>')
  })

  it('creates PDF and Word files from a report with a table', async () => {
    const text = '# Forecast: Q1/Q2\n\n## Costs\n\n| Item | Value |\n| --- | --- |\n| Wood | **50** |'
    expect(documentTitle(text)).toBe('Forecast Q1 Q2')
    const doc=unzipSync(await read(await wordBlob(text)))
    const xml=new TextDecoder().decode(doc['word/document.xml'])
    expect(xml).toContain('<w:tbl>')
    expect(xml).toContain('Wood')
    expect(new DOMParser().parseFromString(xml,'text/xml').querySelector('parsererror')).toBeNull()
    const pdf=await read(await pdfBlob(text))
    expect(new TextDecoder().decode(pdf.slice(0,5))).toBe('%PDF-')
    expect(pdf.length).toBeGreaterThan(1000)
  })

  it('creates a readable DOCX archive with formatted and escaped content', async () => {
    let exported: Blob | undefined
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      value: (data: Blob) => { exported = data; return 'blob:wood-test' },
    })
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() })
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    await word('# Heading\n\nHello **world** & <safe>.\n```py\nprint("hi")\n```')

    expect(exported).toBeInstanceOf(Blob)
    const bytes = await new Promise<Uint8Array>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(new Uint8Array(reader.result as ArrayBuffer))
      reader.onerror = () => reject(reader.error)
      reader.readAsArrayBuffer(exported!)
    })
    const archive = unzipSync(bytes)
    expect(Object.keys(archive)).toEqual(expect.arrayContaining([
      '[Content_Types].xml', '_rels/.rels', 'word/document.xml',
    ]))
    const document = new TextDecoder().decode(archive['word/document.xml'])
    expect(document).toContain('Heading')
    expect(document).toContain('Hello ')
    expect(document).toContain('world')
    expect(document).toContain('&amp;')
    expect(document).toContain('&lt;safe&gt;')
    expect(document).toContain('Consolas')
    expect(document).toContain('print("hi")')
  })
})
