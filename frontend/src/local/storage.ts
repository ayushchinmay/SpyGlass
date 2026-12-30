/** Private per-browser records. Keep them out of the service worker and network requests. */
import { quickInput } from './noise'
import type { SavedDoc, Profile, HistoryItem } from '../api'

export type Fact={version?:string;score:number;features:number[];design:number[]}
export type Sample = {
  key:string; text:string; label:'human'|'assisted'|'ai'; scope:'line'|'document'; tag:string; fact?:Fact
}
export type Portfolio=Profile & {events:Sample[]; revision:string}
export type History=SavedDoc & HistoryItem
type Store='profiles'|'history'
let open: Promise<IDBDatabase> | undefined
function db() {
  if(!open) open=new Promise((resolve,reject)=>{
    const request=indexedDB.open('spyglass:'+new URL('.',document.baseURI).pathname,1)
    request.onupgradeneeded=()=>{
      for(const store of ['profiles','history']) request.result.createObjectStore(store,{keyPath:'id'})
    }
    request.onerror=()=>reject(Error('This browser blocked local storage. You can still analyze without saving.'))
    request.onsuccess=()=>resolve(request.result)
  })
  return open
}
async function query<T>(store:Store,mode:IDBTransactionMode,run:(s:IDBObjectStore)=>IDBRequest){
  const tx=(await db()).transaction(store,mode)
  return new Promise<T>((resolve,reject)=>{
    const req=run(tx.objectStore(store))
    tx.oncomplete=()=>resolve(req.result as T)
    tx.onabort=()=>reject(Error(tx.error?.name==='QuotaExceededError'?'Local storage is full. Delete a saved entry and retry.':'The browser could not complete this local operation.'))
  })
}
export const get=<T>(store:Store,id:string)=>query<T|undefined>(store,'readonly',s=>s.get(id))
export const all=<T>(store:Store)=>query<T[]>(store,'readonly',s=>s.getAll())
export const drop=(store:Store,id?:string)=>query(store,'readwrite',s=>id?s.delete(id):s.clear())
export const saveDoc=(record:History)=>query('history','readwrite',s=>s.put(record))
export async function saveProfile(record:Portfolio) {
  const tx=(await db()).transaction('profiles','readwrite')
  return new Promise<void>((resolve,reject)=>{
    const table=tx.objectStore('profiles'),req=table.get(record.id)
    let stale=false
    req.onsuccess=()=>{
      if((req.result?.revision??'')!==record.revision){stale=true;tx.abort();return}
      record.revision=crypto.randomUUID()
      table.put(record)
    }
    tx.onabort=()=>reject(Error(stale?'This profile changed in another tab. Reload and retry.':'Could not save profile in this browser. Check your available storage.'))
    tx.oncomplete=()=>resolve()
  })
}
export function summary(p:Portfolio):Profile{
  const {events,revision,...data}=p
  void events;void revision
  return data
}
export async function key(text:string){
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(quickInput(text).trim().toLowerCase().replace(/\s+/gu,' ')))
  return [...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,'0')).join('')
}
export function documents(p:Portfolio,exclude?:string) {
  const docs=new Map<string,Sample>()
  for(const item of p.events) if(item.scope==='document' && item.key!==exclude) docs.set(item.key,item)
  return [...docs.values()]
}
