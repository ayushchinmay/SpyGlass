// This file is compiled by offline.mjs. No document, query, or user content enters the cache.
const root = self.registration.scope
const prefix = 'spyglass:' + root + ':'
const id = prefix + '__BUILD__'
const urls = new Set(__FILES__.map(f=>new URL(f,root).href))
const homepage = new URL('index.html',root).href
self.addEventListener('install',event=>{
  // An update waits for the previous tabs to close. Keep their old bundles usable.
  event.waitUntil(caches.open(id).then(cache=>cache.addAll([...urls].map(url=>new Request(url,{cache:'reload',credentials:'omit'})))))
})
self.addEventListener('activate',event=>{
  event.waitUntil((async ()=>{
    for(const name of await caches.keys()) if(name.startsWith(prefix)&&name!==id) await caches.delete(name)
    await self.clients.claim()
  })())
})
self.addEventListener('fetch',event=>{
  if(event.request.method!=='GET') return
  let url = new URL(event.request.url)
  if(!url.href.startsWith(root)) return
  url.search=''
  url.hash=''
  const key = url.href===root ? homepage : url.href
  // Optional workers have their own explicit installation step. Only route
  // immutable same-site worker paths, never look up a document or API call.
  const optional = /^assets\/neural\.worker-[\w-]+\.js$/.test(key.slice(root.length))
  if (optional) {
    const name = 'spyglass-neural:' + root + ':desklib-405494a4-ort-1311'
    const compact = 'spyglass-neural:' + root + ':ettin-8b677e1b-ort-1311'
    event.respondWith((async () => (await caches.match(key, {cacheName:name})) ||
      (await caches.match(key, {cacheName:compact})) ||
      fetch(new Request(key,{credentials:'omit',redirect:'error'})))())
    return
  }
  if(!urls.has(key)) return
  event.respondWith((async ()=>{
    const entry=await (await caches.open(id)).match(key)
    if(entry) return entry
    return fetch(new Request(key,{credentials:'omit'}))
  })())
})
