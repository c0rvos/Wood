import { defineConfig, loadEnv, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'node:path'
import type { IncomingMessage, ServerResponse } from 'node:http'

// Server-only development credential. Only the opaque session cookie crosses the bridge.
export function allowed(method: string | undefined, path: string) {
  if(method==='POST' && (path==='/v1/analyze'||path==='/v1/assistant/resolve'||path==='/v1/workflows/draft'))return true
  if(method==='GET' && /^\/v1\/wood(?:\?offset=\d+(?:&query=[^#]*)?)?$/.test(path))return true
  if(method==='POST' && path==='/v1/wood')return true
  if(method==='DELETE' && /^\/v1\/wood(?:\/[a-f0-9-]{36})?$/.test(path))return true
  if(method==='GET' && path==='/v1/workflows/unread')return true
  if(method==='POST' && path==='/v1/workflows/tasks')return true
  if((method==='GET'||method==='POST') && path==='/v1/workflows')return true
  if(method==='GET' && /^\/v1\/computer\/(?:files|windows|remote)$/.test(path))return true
  if(method==='POST' && /^\/v1\/computer\/(?:files|windows|analyze|media|browser|remote)$/.test(path))return true
  if((method==='GET'||method==='POST') && /^\/v1\/(?:calendar|knowledge|notifications)$/.test(path))return true
  if(method==='GET' && path==='/v1/calendar/export')return true
  if(method==='POST' && (path==='/v1/calendar/import'||path==='/v1/calendar?overlap=true'))return true
  if(method==='PATCH' && /^\/v1\/memories\/[a-f0-9-]+$/.test(path))return true
  if(method==='DELETE' && /^\/v1\/(?:calendar|knowledge)\/[a-f0-9-]+$/.test(path))return true
  if(method==='GET' && /^\/v1\/agent\/runs(?:\?offset=\d+)?$/.test(path))return true
  if((method==='GET'||method==='POST') && /^\/v1\/(?:tasks|agent\/runs(?:\/[a-f0-9-]+)?)$/.test(path))return true
  if(method==='DELETE' && /^\/v1\/(?:tasks\/[a-f0-9-]+|agent\/runs\/[a-f0-9-]+\?revision=\d+)$/.test(path))return true
  switch (method) {
    case 'GET': return /^\/(?:capabilities|v1\/(?:desktop-pet|memories|providers|auth\/me|settings|usage|conversations(?:\/[a-f0-9-]+\/messages)?(?:\?offset=\d+)?))$/.test(path)
    case 'POST': return /^\/(?:chat|keys|models|launch|v1\/(?:desktop-pet|memories|companion|auth\/sign-(in|out)|models|providers\/credentials|routing\/preview|chat(?:\/stream|\/compare)?|conversations\/[a-f0-9-]+\/messages))$/.test(path)
    case 'PATCH': return ['/v1/settings','/v1/providers','/v1/memories','/v1/desktop-pet'].includes(path)
    case 'DELETE': return /^\/v1\/(?:memories\/[a-f0-9-]+|conversations\/[a-f0-9-]+\?revision=\d+)$/.test(path)
    default: return false
  }
}

function localApi(token?: string): Plugin {
  async function bridge(req: IncomingMessage, res: ServerResponse) {
    const host = req.headers.host ?? ''
    const route = req.url ?? ''
    if (!['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.socket.remoteAddress??'') ||
        !/^(localhost|127\.0\.0\.1):\d+$/.test(host) ||
        req.headers['x-wood-client'] !== 'local' ||
        (req.headers.origin && req.headers.origin !== `http://${host}`) ||
        !allowed(req.method,route)) {
      res.writeHead(403).end()
      return
    }
    const cancel = new AbortController()
    res.on('close',()=>{ if (!res.writableEnded) cancel.abort() })
    try {
      let body = ''
      req.setEncoding('utf8')
      for await (const chunk of req) {
        body += chunk
        if (body.length > (route==='/v1/analyze'?11_000_000:2_000_000)) return res.writeHead(413).end()
      }
      const sid = req.headers.cookie?.match(/(?:^|; *)wood_session=([\w-]+)/)?.[1]
      const upstream = await fetch(`http://127.0.0.1:8000${route.startsWith('/v1/')?'/api':''}${route}`, {
        method: req.method, body: body || undefined, redirect: 'error',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json',
          ...(sid?{ Cookie:`wood_session=${sid}` }:{}) },
        signal: AbortSignal.any([cancel.signal,AbortSignal.timeout(185000)]),
      })
      const cookie=upstream.headers.get('set-cookie')
      if(cookie?.startsWith('wood_session=')) res.setHeader('Set-Cookie',cookie)
      res.writeHead(upstream.status, { 'Content-Type': upstream.headers.get('content-type') || 'application/json',
        'Cache-Control': 'no-store', 'X-Request-ID':upstream.headers.get('x-request-id') ?? '' })
      res.flushHeaders()
      const reader=upstream.body?.getReader()
      if(reader) while(!cancel.signal.aborted) {
        const {value,done}=await reader.read()
        if(done) break
        res.write(value)
      }
      res.end()
    } catch {
      if(!res.headersSent) res.writeHead(503)
      res.end()
    }
  }
  return {
    name: 'wood-local-api',
    configureServer(server) { server.middlewares.use('/api', bridge) },
    configurePreviewServer(server) { server.middlewares.use('/api', bridge) },
  }
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), localApi(loadEnv(mode, resolve('..'), 'WOOD_API_TOKEN').WOOD_API_TOKEN)],
  server: { host: '127.0.0.1', port: 5173, strictPort: true, cors: false },
  preview: { host: '127.0.0.1', port: 5173, strictPort: true, cors: false },
}))
