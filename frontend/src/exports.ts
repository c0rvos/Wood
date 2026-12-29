import type {Content} from 'pdfmake/interfaces'
import {android,saveAndroid} from './android'

export function download(data:Blob|string,name:string){
  if(android)return saveAndroid(typeof data==='string'?new Blob([data],{type:'text/plain'}):data,name)
  const link=document.createElement('a')
  link.href=URL.createObjectURL(typeof data==='string'?new Blob([data],{type:'text/plain;charset=utf-8'}):data)
  link.download=name;link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),30000)
}

const extensions:Record<string,string>={python:'py',javascript:'js',typescript:'ts',jsx:'jsx',tsx:'tsx',rust:'rs',ruby:'rb',
  shell:'sh',bash:'sh',java:'java',go:'go',kotlin:'kt',swift:'swift',php:'php',csharp:'cs','c#':'cs','c++':'cpp',
  html:'html',css:'css',sql:'sql',json:'json',yaml:'yaml',markdown:'md',xml:'xml',csv:'csv',dockerfile:'txt',powershell:'ps1'}
export function codeFile(language:string){
  const key=language.toLowerCase()
  return 'wood.'+(Object.hasOwn(extensions,key)?extensions[key]:/^(?:js|mjs|ts|py|cs|cpp|c|h|rs|sh|kt|rb|yml|txt|md|vue|dart|r|lua|toml|scss|jsx|tsx)$/.test(key)?key:'txt')
}
const xml=(s:string)=>s.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
export function documentTitle(text:string){
  const first=text.match(/^#\s+(.+)$/m)?.[1]||text.trim().split('\n')[0]
  const title=first.replace(/[*_`~<>:"/\\|?%\x00-\x1f]/g,' ').replace(/\s+/g,' ').slice(0,80).trim().replace(/[. ]+$/,'')
  return !title||/^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(title)?'WOOD document':title
}

type Block={text:string;level:number;code:boolean;rows?:string[][]}
function blocks(text:string):Block[]{
  const lines=text.trim().replace(/^```(?:md|markdown)?\s*\n([\s\S]+)\n```$/i,'$1').split(/\r?\n/)
  const result:Block[]=[]
  let code=false
  const cells=(row:string)=>row.trim().replace(/^\||(?<!\\)\|$/g,'').split(/(?<!\\)\|/).map(s=>s.trim().replace(/\\\|/g,'|').replace(/\*\*|`/g,''))
  for(let i=0;i<lines.length;i++){
    const line=lines[i]
    if(/^```/.test(line)){code=!code;continue}
    if(!code&&!line.trim())continue
    if(!code&&line.includes('|')&&lines[i+1]?.includes('|')&&cells(lines[i+1]).every(c=>/^:?-{3,}:?$/.test(c))){
      const head=cells(line),rows=[head]
      if(head.length>256)throw Error('Too many columns')
      i++
      while(lines[i+1]?.includes('|')&&!/^#+\s/.test(lines[i+1])){
        const values=cells(lines[++i])
        if(rows.length*head.length>100000)throw Error('Too many cells')
        rows.push(head.map((_,n)=>values[n]??''))
      }
      result.push({text:'',code:false,level:0,rows})
      continue
    }
    const level=code?0:line.match(/^(#{1,6})\s+/)?.[1].length??0
    const content=code?line:line.replace(/^#{1,6}\s+/,'').replace(/^[-*] /,'•  ').replace(/`([^`]+)`/g,'$1')
      .replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g,'$1 ($2)')
    result.push({text:content,level,code})
  }
  return result
}

function spans({code,text,level}:Block){
  return (code?[text]:text.split(/(\*\*[^*]+\*\*)/)).map(s=>{
    const bold=!code&&s.startsWith('**')&&s.endsWith('**')
    return {text:bold?s.slice(2,-2):s,bold:bold||level>0}
  })
}

export async function pdfBlob(text:string){
  const [{default:pdfMake},{default:fonts}]=await Promise.all([import('pdfmake/build/pdfmake'),import('pdfmake/build/vfs_fonts')])
  pdfMake.addVirtualFileSystem(fonts)
  const content:Content[]=blocks(text).map(block=>{
    const {rows,level,code}=block
    if(rows)return {
      table:{headerRows:1,widths:rows[0].map(()=>'*'),body:rows.map((row,i)=>row.map(value=>({
        text:value,bold:!i,fillColor:!i?'#233951':i%2?'#F0F4F7':'#FFFFFF',color:!i?'#FFFFFF':'#213141',margin:4,
      })))},layout:'noBorders',margin:[0,4,0,14],
    }
    return {text:spans(block),fontSize:level?[0,24,16,13,12,11,11][level]:code?9:11,
      color:level===1?'#192E46':level?'#176762':'#243141',preserveLeadingSpaces:code,
      margin:[0,level>1?10:0,0,code?1:level===1?18:8]}
  })
  return pdfMake.createPdf({
    pageSize:'A4',pageMargins:[54,54,54,60],info:{title:documentTitle(text)},content,
    defaultStyle:{lineHeight:1.24},
    footer:(page,total)=>({text:`${page} / ${total}`,fontSize:9,color:'#657789',alignment:'right',margin:[0,15,54,0]}),
  }).getBlob()
}

function paragraph(block:Block){
  const {level,code}=block
  const size=level?[0,44,32,26,24,22,22][level]:code?19:22
  const runs=spans(block).map(s=>`<w:r><w:rPr><w:rFonts w:ascii="${code?'Consolas':'Calibri'}"/>${s.bold?'<w:b/>':''}<w:color w:val="${level>1?'176762':'192E46'}"/><w:sz w:val="${size}"/></w:rPr><w:t xml:space="preserve">${xml(s.text)}</w:t></w:r>`).join('')
  return `<w:p><w:pPr>${level?'<w:keepNext/>':''}<w:spacing w:before="${level>1?220:0}" w:after="${code?0:150}"/></w:pPr>${runs}</w:p>`
}

export async function wordBlob(text:string){
  const {zipSync,strToU8}=await import('fflate')
  const paragraphs=blocks(text).map(block=>{
    if(!block.rows)return paragraph(block)
    const width=Math.floor(9000/block.rows[0].length)
    const grid=block.rows[0].map(()=>`<w:gridCol w:w="${width}"/>`).join('')
    const rows=block.rows.map((row,i)=>`<w:tr>${row.map(value=>
      `<w:tc><w:tcPr><w:tcW w:w="${width}" w:type="dxa"/><w:shd w:fill="${!i?'CFE4E7':i%2?'F0F4F7':'FFFFFF'}"/></w:tcPr>${paragraph({...block,text:i?value:`**${value}**`})}</w:tc>`).join('')}</w:tr>`).join('')
    return `<w:tbl><w:tblGrid>${grid}</w:tblGrid>${rows}</w:tbl><w:p/>`
  }).join('')
  const bytes=zipSync({
    '[Content_Types].xml':strToU8('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'),
    '_rels/.rels':strToU8('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'),
    'word/document.xml':strToU8(`<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>${paragraphs}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1260" w:right="1260" w:bottom="1260" w:left="1260" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>`),
  })
  return new Blob([new Uint8Array(bytes)],{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'})
}

export async function word(text:string){
  download(await wordBlob(text),documentTitle(text)+'.docx')
}

export async function spreadsheetBlob(text:string){
  const {default:write}=await import('write-excel-file/universal-single-thread')
  const tables:{title:string;rows:string[][]}[]=[]
  let title=''
  for(const block of blocks(text)){
    if(block.level)title=block.text
    if(block.rows)tables.push({title,rows:block.rows})
  }
  if(!tables.length)throw Error('No table')
  const sheets=tables.map(({title,rows},index)=>{
    const sheet=(`${index+1} `+title.replace(/[^ \p{L}\p{N}_-]/gu,'')).slice(0,31).trim()
    const columns=rows[0].map((_,c)=>({width:rows.reduce((w,row)=>Math.max(w,Math.min(48,row[c].length+4)),14)}))
    const data=rows.map((row,i)=>row.map(value=>{
      if(!i)return {value,type:String,fontWeight:'bold' as const,backgroundColor:'#203750',color:'#FFFFFF',wrap:true}
      const style={backgroundColor:i%2?'#EFF5F6':'#FFFFFF',wrap:true}
      // Keep identifiers and model-provided formulas literal. Only plain decimals become numbers.
      if(/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value)&&value.replace(/\D/g,'').length<=15)
        return {...style,value:Number(value),type:Number}
      return {...style,value,type:String}
    }))
    return {sheet,columns,data}
  })
  return write(sheets).toBlob()
}

export async function presentationBlob(text:string){
  const {default:Presentation}=await import('pptxgenjs')
  const deck=new Presentation()
  deck.layout='LAYOUT_WIDE'
  deck.author='WOOD'
  deck.title=documentTitle(text)
  const sections:{title:string;lines:string[]}[]=[]
  let title=deck.title,lines:string[]=[]
  function flush(){
    if(lines.length)sections.push({title,lines})
    lines=[]
  }
  for(const block of blocks(text)){
    const plain=block.text.replace(/\*\*/g,'')
    if(block.level){flush();title=plain;continue}
    if(/^---+$/.test(plain))continue
    for(const line of block.rows?.map(row=>row.join('   ·   '))??[plain]){
      for(const part of line.match(/.{1,220}(?:\s|$)|.{1,220}/gu)??[]){
        if(lines.length>=5||lines.join('').length+part.length>550)flush()
        lines.push(part.trim())
      }
    }
  }
  flush()
  if(!sections.length)throw Error('No slide content')
  const cover=deck.addSlide()
  cover.background={color:'192E46'}
  cover.addText(deck.title,{x:1,y:1.7,w:11.3,h:3.8,fontFace:'Calibri',fontSize:48,bold:true,color:'FFFFFF',fit:'shrink'})
  cover.addShape(deck.ShapeType.rect,{x:1.1,y:1.5,w:1.1,h:.08,line:{transparency:100},fill:{color:'79D6BE'}})
  for(const [i,section] of sections.entries()){
    const slide=deck.addSlide()
    slide.background={color:'F5F9FA'}
    slide.addText(section.title,{x:.85,y:.45,w:11.6,h:1.25,fontSize:32,bold:true,color:'192E46',fit:'shrink'})
    slide.addText(section.lines.join('\n'),{x:.9,y:1.95,w:11.5,h:4.55,fontSize:21,color:'243141',
      paraSpaceAfter:16,fit:'shrink',valign:'top'})
    slide.addText(`${i+1} / ${sections.length}`,{x:10.4,y:6.8,w:2,h:.35,align:'right',fontSize:12,color:'176762'})
  }
  const bytes=await deck.write({outputType:'arraybuffer',compression:true}) as ArrayBuffer
  return new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.presentationml.presentation'})
}
