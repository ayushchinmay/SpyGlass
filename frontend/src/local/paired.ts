import workerAsset from './paired.worker.ts?worker&url'
import wasmAsset from 'onnxruntime-web/ort-wasm-simd-threaded.asyncify.wasm?url'
import type { Report } from '../api'
import { type Evidence, type RegisterChoice, registers, withEvidence } from './pairedCore'
import { names, paths, locationFor, validate, verify, type Job } from './pairedFiles'
import { wasm } from './neuralFiles'
import { sensitivity } from './sensitivity'
import type { Shifts } from './pairedCore'

type Policy={version:string;modelSha256:string;calibrationSha256:string;modes:Shifts}
const policies=Object.values(import.meta.glob<Policy>('../../../eval/results/v3-policy-3?.json',
  {eager:true,import:'default'}))
function shifts(e:Evidence){
  const match=policies.find(p=>p.version==='SG-3.0-policy-v1'&&p.modelSha256===e.modelHash&&
    p.calibrationSha256===e.calibrationHash)
  if(!match) throw Error('This model has no matching sensitivity calibration. Use an audited export.')
  return match.modes
}

export { recalibrate, type Register, type RegisterChoice } from './pairedCore'

const root=new URL('.',document.baseURI).href
const prefix='spyglass-paired:'+root+':'
const supported=!!(globalThis.isSecureContext && globalThis.caches && globalThis.Worker && globalThis.crypto?.subtle)
function saved(k:string){try{return localStorage.getItem(prefix+k)}catch{return null}}
let scope=saved('active')??''
const listeners=new Set<()=>void>()
let state={ready:false,enabled:false,busy:false,message:'',error:'',supported,choice:'auto' as RegisterChoice}
const selected=saved('choice')
if(registers.some(x=>selected===x)) state.choice=selected as RegisterChoice
export const getPaired=()=>state
export function subscribePaired(cb:()=>void){
  listeners.add(cb)
  return ()=>{listeners.delete(cb)}
}
function update(patch:Partial<typeof state>){
  state={...state,...patch}
  listeners.forEach(f=>f())
}
export function setRegister(choice:RegisterChoice){
  try{localStorage.setItem(prefix+'choice',choice)}catch{/* session only */}
  update({choice})
}

let worker:Worker|undefined, activeScope='', serial=0, wasmOnly=false
const pending=new Map<number,{resolve:(e:Evidence)=>void;reject:(error:Error)=>void}>()
// Reopening an exact preview or undoing a rewrite should not re-run the
// transformer. Keep only a bounded working set of numeric evidence in RAM.
const recent=new Map<string,Evidence>()
function stop(){
  recent.clear()
  worker?.terminate()
  worker=undefined
  for(const job of pending.values()) job.reject(Error('Paired model stopped.'))
  pending.clear()
}
function request(job:Job,signal?:AbortSignal){
  signal?.throwIfAborted()
  if(activeScope!==job.scope){stop();activeScope=job.scope;wasmOnly=false}
  if(!worker){
    worker=new Worker(new URL(workerAsset,document.baseURI),{type:'module',name:'SpyGlass paired detector'})
    worker.onmessage=({data})=>{
      const p=pending.get(data.id)
      if(data.error) p?.reject(new Error(data.error))
      else p?.resolve(data.result)
    }
    worker.onerror=()=>stop()
  }
  worker.postMessage({...job,wasmOnly})
  const abort=()=>pending.get(job.id)?.reject(new DOMException('Aborted','AbortError'))
  return new Promise<Evidence>((resolve,reject)=>{
    pending.set(job.id,{resolve,reject})
    signal?.addEventListener('abort',abort,{once:true})
  }).finally(()=>{
    signal?.removeEventListener('abort',abort)
    pending.delete(job.id)
  })
}
async function infer(target:string,text:string,parts:string[],signal?:AbortSignal){
  const job={scope:target,root,text,parts,id:++serial}
  try{return await request(job,signal)}
  catch(e){
    signal?.throwIfAborted()
    if(wasmOnly || !('gpu' in navigator) || activeScope!==target) throw e
    // A new worker isolates the WASM runtime from a failed GPU initialization.
    stop()
    wasmOnly=true
    return await request({...job,id:++serial},signal)
  }
}
export function enablePaired(value:boolean){
  if(value&&!state.ready) return
  if(!value) stop()
  try{localStorage.setItem(prefix+'enabled',value?'yes':'no')}catch{/* session only */}
  update({enabled:value,error:''})
}
export async function checkPaired(){
  if(!supported || state.busy || !scope.startsWith(prefix)) return
  try{
    const cache=await caches.open(scope)
    const keys=new Set((await cache.keys()).map(x=>x.url))
    const ready=[...names,'runtime'].every(p=>keys.has(locationFor(root,p)))
    update({ready,enabled:ready&&saved('enabled')!=='no',
      error:ready?'':'Some model files are missing. Import the research files again.'})
  }catch{update({ready:false,enabled:false,error:'Offline model storage is unavailable.'})}
}
export async function installPaired(files:File[]){
  if(!supported || state.busy) return
  const staging=prefix+crypto.randomUUID()
  update({busy:true,message:'Checking research files…',error:''})
  try{
    const byName=new Map(files.map(f=>[f.name,f]))
    if(!names.every(key=>byName.has(key))||files.length!==names.length||byName.get('manifest.json')!.size>500000)
      throw Error('Select model.onnx, tokenizer.json, tokenizer_config.json, calibration.json and manifest.json together.')
    const metadata=byName.get('manifest.json')!
    const manifest=validate(JSON.parse(await metadata.text()))
    const cache=await caches.open(staging)
    const put=(key:string,data:BodyInit)=>cache.put(locationFor(root,key),new Response(data))
    await put('manifest.json',metadata)
    for(const key of paths){
      const file=byName.get(key)!
      if(file.size!==manifest.files[key].size) throw Error('Size mismatch for '+key)
      await verify(await file.arrayBuffer(),manifest.files[key])
      await put(key,file)
    }
    update({message:'Preparing the offline runtime…'})
    const url=new URL(wasmAsset,document.baseURI)
    const runtime=(await caches.match(url))??await fetch(url,{mode:'same-origin',credentials:'omit',redirect:'error'})
    const bytes=await runtime.arrayBuffer()
    await verify(bytes,{size:wasm.size,sha256:wasm.sha})
    await put('runtime',bytes)
    update({message:'Testing neural inference…'})
    const result=await infer(staging,'A train reached the station this morning.',[])
    shifts(result)
    const old=scope
    localStorage.setItem(prefix+'active',staging)
    scope=staging
    update({ready:true,message:'Verified for offline use · '+result.device})
    enablePaired(true)
    if(old.startsWith(prefix)) await caches.delete(old).catch(()=>false)
  }catch(e){
    if(activeScope===staging) stop()
    await caches.delete(staging).catch(()=>false)
    update({message:'',error:e instanceof Error?e.message:'Could not install this model.'})
  }finally{update({busy:false})}
}
export async function removePaired(){
  if(state.busy) return
  enablePaired(false)
  try{
    if(scope.startsWith(prefix)) await caches.delete(scope)
    scope=''
    localStorage.removeItem(prefix+'active')
    update({ready:false,message:'Paired model removed from this browser.'})
  }catch{update({error:'Could not clear local model storage.'})}
}
export async function pairedScan(report:Report,text:string,signal?:AbortSignal):Promise<Report>{
  if(!state.ready||!state.enabled||state.busy||report.engines[0]?.score==null) return report
  const started=performance.now()
  const parts=report.lines.map(l=>l.excluded||!l.words?'':l.text)
  // Preserve line breaks and punctuation for parity with offline Python.
  const input=report.lines.some(l=>l.excluded)?parts.filter(Boolean).join('\n'):text
  try {
    const selectedScope=scope
    const encoded=new TextEncoder().encode(JSON.stringify([scope,input,parts]))
    const key=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',encoded))).join('.')
    signal?.throwIfAborted()
    const evidence=recent.get(key)??await infer(selectedScope,input,parts,signal)
    signal?.throwIfAborted()
    if(!state.enabled||scope!==selectedScope) throw Error('Model changed during analysis')
    recent.delete(key)
    if(recent.size>=16) recent.delete(recent.keys().next().value!)
    recent.set(key,evidence)
    const output=withEvidence({...report,sensitivity:sensitivity()},{...evidence,shifts:shifts(evidence)},state.choice)
    output.elapsed_ms+=Math.round(performance.now()-started)
    return output
  }catch{
    signal?.throwIfAborted()
    throw Error('Neural scoring failed. Check the cached model or choose Instant Offline in Settings.')
  }
}
