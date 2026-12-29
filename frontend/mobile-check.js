import {parser as js} from '@lezer/javascript'
import {parser as py} from '@lezer/python'
import {parser as json} from '@lezer/json'
import {parser as html} from '@lezer/html'
import {parser as css} from '@lezer/css'

const parsers={js,ts:js.configure({dialect:'ts'}),py,json,html,css}
window.checkSyntax=(language,text)=>{
  let first=-1,count=0
  parsers[language].parse(text).iterate({enter(node){
    if(node.type.isError){if(first<0)first=node.from;count++}
  }})
  if(first>=0)return {first,message:`${count} syntax issue(s) · First near line ${text.slice(0,first).split('\n').length}.`}
  if(language==='json'){
    try{JSON.parse(text)}catch(e){return {message:e.message}}
  }
  return {message:'No syntax errors found. Logic and runtime behavior are unchecked.'}
}
