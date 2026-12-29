import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {useState} from 'react'
import {codeFile,download} from './exports'

type OpenCode=(code:string,filename:string)=>void
function Code({language,text,openCode}:{language:string;text:string;openCode?:OpenCode}){
  const [label,change]=useState('Copy code')
  return <div className="code-block">
    <div><span>{language||'Code'}</span>
      {openCode&&<button onClick={()=>openCode(text,codeFile(language))}>Open in Code Lab</button>}
      <button onClick={async()=>{
        try{await navigator.clipboard.writeText(text);change('Copied')}catch{change('Copy unavailable')}
        setTimeout(()=>change('Copy code'),1600)
      }}>{label}</button>
      <button onClick={()=>download(text,codeFile(language))}>Download .{codeFile(language).slice(5)}</button>
    </div>
    <pre><code>{text}</code></pre>
  </div>
}

export default function MarkdownAnswer({text,openCode}:{text:string;openCode?:OpenCode}) {
  return <Markdown remarkPlugins={[remarkGfm]} skipHtml components={{
    img:({alt})=><span>{alt}</span>,
    a:({href,children})=>href && /^https?:\/\//i.test(href) ?
      <a href={href} target="_blank" rel="noreferrer">{children}</a> : <span>{children}</span>,
    pre:({node,children})=>{
      const code=node?.children[0]
      if(code?.type!=='element'||code.tagName!=='code')return <pre>{children}</pre>
      const language=String(code.properties.className||'').replace(/^language-/,'')
      return <Code language={language} openCode={openCode} text={code.children.map(n=>n.type==='text'?n.value:'').join('')}/>
    },
  }}>{text}</Markdown>
}
