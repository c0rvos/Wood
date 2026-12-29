// Cache only public static files. Never intercept API requests or cache a signed-in page.
const version='wood-public-v3'
const resources=['/offline.html','/wood.ico','/wood-192.png','/wood-512.png']
self.addEventListener('install',e=>e.waitUntil(caches.open(version).then(c=>c.addAll(resources))))
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  for(const id of await caches.keys())if(id.startsWith('wood-public-')&&id!==version)await caches.delete(id)
  await self.clients.claim()
})()))
self.addEventListener('fetch',e=>{
  const url=new URL(e.request.url)
  if(e.request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/'))return
  if(e.request.mode==='navigate')e.respondWith(fetch(e.request).catch(()=>caches.match('/offline.html')))
  else if(resources.includes(url.pathname))e.respondWith(caches.match(url.pathname).then(hit=>hit||fetch(e.request)))
})
