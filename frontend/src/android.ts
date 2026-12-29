// The APK serves only bundled assets. Native Android owns the paired TLS
// connection and never hands the pairing token to JavaScript.
type Bridge={
  request:(id:string,method:string,route:string,body:string)=>void
  abort:(id:string)=>void
  save:(name:string,type:string,data:string)=>void
  dictate:()=>void
  disconnect:()=>void
  scratchpad:()=>void
  alerts:()=>boolean
  enableAlerts:(value:boolean)=>void
}
declare global {
  interface Window {
    Phone?:Bridge
    woodResponse?:(id:string,status:number,data:string)=>void
    dictated?:(text:string)=>void
  }
}
export const android=location.origin==='https://wood.invalid'?window.Phone:undefined
const callbacks=new Map<string,(status:number,data:string)=>void>()
if(android){
  window.woodResponse=(id,status,data)=>callbacks.get(id)?.(status,data)
  window.dictated=text=>window.dispatchEvent(new CustomEvent('wood-dictated',{detail:text}))
}

export function phoneRequest(route:string,method:string,body:string,signal:AbortSignal){
  return new Promise<Response>((resolve,reject)=>{
    const id=crypto.randomUUID()
    let stream:ReadableStreamDefaultController<Uint8Array>|undefined
    function end(){
      callbacks.delete(id)
      signal.removeEventListener('abort',abort)
    }
    function abort(){
      end()
      android?.abort(id)
      const error=new Error('Phone request cancelled')
      if(stream)stream.error(error)
      else reject(error)
    }
    if(signal.aborted)return abort()
    signal.addEventListener('abort',abort)
    callbacks.set(id,(status,data)=>{
      if(status<0)return abort()
      if(status>0){
        const bytes=new ReadableStream<Uint8Array>({
          start(controller){stream=controller},
          cancel(){end();android?.abort(id)},
        })
        resolve(new Response(bytes,{status,headers:{'Content-Type':data}}))
      }else if(data){
        stream?.enqueue(Uint8Array.from(atob(data),c=>c.charCodeAt(0)))
      }else{
        end();stream?.close()
      }
    })
    try {android!.request(id,method,route,body)}
    catch {abort()}
  })
}

export function saveAndroid(blob:Blob,name:string){
  const reader=new FileReader()
  reader.onload=()=>android?.save(name,blob.type.split(';')[0]||'application/octet-stream',String(reader.result).split(',')[1])
  reader.readAsDataURL(blob)
}
