// This file is compiled by offline.mjs. No document, query, or user content enters the cache.
const root = self.registration.scope
const prefix = 'spyglass:' + root + ':'
const id = prefix + '18dc5e709319f601'
const urls = new Set(["LICENSE.txt","THIRD_PARTY_NOTICES.txt","assets/browser-B-cVdNk9.js","assets/dm-sans-latin-ext-wght-normal-BOFOeGcA.woff2","assets/dm-sans-latin-wght-normal-Xz1IZZA0.woff2","assets/fileImport-BRO_ch0K.js","assets/index-CQfx7MF3.css","assets/index-oIlO62kg.js","assets/pdf-C9b_XmDn.js","assets/pdf.worker.min-B-BczD9f.js","assets/pdf.worker.min-Dr1KORA9.mjs","assets/router-B2o4YePA.js","assets/scan.worker-eOPUEX8R.js","assets/source-serif-4-cyrillic-ext-wght-normal-DHTKMUil.woff2","assets/source-serif-4-cyrillic-wght-normal-B1g8a0vD.woff2","assets/source-serif-4-greek-wght-normal-BpXpdlRW.woff2","assets/source-serif-4-latin-ext-wght-normal-BVZ5su8S.woff2","assets/source-serif-4-latin-wght-normal-DMe4EKeb.woff2","assets/source-serif-4-vietnamese-wght-normal-BsaNuasd.woff2","dictionary/NOTICES.txt","dictionary/english-v1.bin","index.html","manifest.webmanifest","model/NOTICE.txt","model/spyglass.bin","spyglass.svg"].map(f=>new URL(f,root).href))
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
  if(!urls.has(key)) return
  event.respondWith((async ()=>{
    const entry=await (await caches.open(id)).match(key)
    if(entry) return entry
    return fetch(new Request(key,{credentials:'omit'}))
  })())
})
