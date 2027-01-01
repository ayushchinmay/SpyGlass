// This file is compiled by offline.mjs. No document, query, or user content enters the cache.
const root = self.registration.scope
const prefix = 'spyglass:' + root + ':'
const id = prefix + '881df10cd90b3076'
const urls = new Set(["LICENSE.txt","THIRD_PARTY_NOTICES.txt","assets/browser-BuKy7l7g.js","assets/dm-sans-latin-ext-wght-normal-BOFOeGcA.woff2","assets/dm-sans-latin-wght-normal-Xz1IZZA0.woff2","assets/fileImport-DRXA-V0q.js","assets/index-CfWjRzey.js","assets/index-LAlyEU_q.css","assets/paired.worker-DXpLqoFB.js","assets/pdf-CBu1ymuc.js","assets/pdf.worker.min-D76YQE5P.js","assets/pdf.worker.min-Dr1KORA9.mjs","assets/router-d7nTiXcr.js","assets/scan.worker-TK1wzSOl.js","assets/source-serif-4-cyrillic-ext-wght-normal-DHTKMUil.woff2","assets/source-serif-4-cyrillic-wght-normal-B1g8a0vD.woff2","assets/source-serif-4-greek-wght-normal-BpXpdlRW.woff2","assets/source-serif-4-latin-ext-wght-normal-BVZ5su8S.woff2","assets/source-serif-4-latin-wght-normal-DMe4EKeb.woff2","assets/source-serif-4-vietnamese-wght-normal-BsaNuasd.woff2","dictionary/NOTICES.txt","dictionary/english-v1.bin","index.html","manifest.webmanifest","model/NOTICE.txt","model/SG3-RESEARCH.txt","model/spyglass.bin","optional-models/MODEL_LICENSE.txt","spyglass.svg"].map(f=>new URL(f,root).href))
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
