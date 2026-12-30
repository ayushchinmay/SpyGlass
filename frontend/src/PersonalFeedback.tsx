import { useEffect, useState, useSyncExternalStore } from 'react'
import { Info, ThumbsDown, ThumbsUp } from 'lucide-react'
import { personal, target, update, type Ledger, type Action, type Features, type Target } from './local/personal'
import './personal.css'

const local=location.origin==='http://127.0.0.1:8730'
const empty:Ledger={rows:[],start:0}
let state=empty
let problem=''
let working=false
const listeners=new Set<()=>void>()
function subscribe(fn:()=>void){listeners.add(fn);return ()=>{listeners.delete(fn)}}
let snapshot={state,problem,working}
function publish(){
  snapshot={state,problem,working}
  for(const fn of listeners)fn()
}

async function store(cmd:Action):Promise<Ledger>{
  if(local){
    const res=await fetch('/feedback34',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(cmd),cache:'no-store',redirect:'error'})
    if(!res.ok)throw Error()
    return res.json()
  }
  return new Promise((resolve,reject)=>{
    const open=indexedDB.open('spyglass-feedback:'+new URL('.',document.baseURI).pathname,1)
    open.onerror=open.onblocked=()=>reject(Error())
    open.onupgradeneeded=()=>open.result.createObjectStore('ratings')
    open.onsuccess=()=>{
      const db=open.result
      const tx=db.transaction('ratings',cmd.action==='read'?'readonly':'readwrite')
      const table=tx.objectStore('ratings')
      const req=table.get('ledger')
      let next:Ledger
      req.onsuccess=()=>{
        next=update(req.result??empty,cmd)
        if(cmd.action==='clear')table.clear()
        else if(cmd.action!=='read')table.put(next,'ledger')
      }
      tx.oncomplete=()=>{db.close();resolve(next)}
      tx.onabort=()=>{db.close();reject(Error())}
    }
  })
}
async function send(cmd:Action){
  if(working)return false
  working=true
  problem=''
  publish()
  try{
    state=await store(cmd)
    return true
  }catch{
    problem=local?'Local feedback unavailable. Check that SpyGlass Local is running.':
      'Could not access feedback. Check browser storage permissions.'
    return false
  }finally{working=false;publish()}
}
let started=false
function useLedger(){
  const value=useSyncExternalStore(subscribe,()=>snapshot)
  useEffect(()=>{
    if(!started){started=true;void send({action:'read'})}
    const refresh=()=>{void send({action:'read'})}
    window.addEventListener('focus',refresh)
    return ()=>window.removeEventListener('focus',refresh)
  },[])
  return value
}
export function usePersonal(x:Features){
  return personal(useLedger().state,x)
}
export function Caution(){
  return <p className="estimate-note"><Info size={15}/>Results are statistical estimates and can be wrong. Do not use as definitive proof of authorship.</p>
}
const options=[['human','Human'],['assisted','AI-Assisted'],['generated','AI-Generated']] as const
const names={human:'Human',assisted:'AI-Assisted',generated:'AI-Generated',review:'Inconclusive'}
const pct=(p:number)=>(100*p).toFixed(1)+'%'
export function RatingBar({x,label,base}:{x:Features;label:string;base:string}){
  const {state,working,problem}=useLedger()
  const [correcting,setCorrecting]=useState(false)
  const {saved,n,signal}=personal(state,x)
  const accurate=saved===target(label)
  async function rate(correction:Target){
    if(await send({action:'rate',row:{...x,correction}}))setCorrecting(false)
  }
  return <div className="rating-bar">
    {n>=5&&<p className="personal-delta">Personal AI signal {pct(signal)} · Original {pct(x.signal)} · {n} ratings
      {label!==base&&<> · Original verdict {base}</>}</p>}
    <div className="rating-actions" role="group" aria-label="Rate this verdict">
      <button type="button" disabled={working} aria-pressed={accurate&&!correcting}
        onClick={()=>rate(target(label))}><ThumbsUp/>Accurate</button>
      <button type="button" disabled={working} aria-pressed={correcting||!!saved&&!accurate}
        aria-expanded={correcting} onClick={()=>setCorrecting(!correcting)}><ThumbsDown/>Inaccurate</button>
      {saved&&!correcting&&<span role="status">Saved · {names[saved]}</span>}
    </div>
    {correcting&&<div className="rating-actions" role="group" aria-label="Correct the verdict">
      {options.map(([value,name])=><button key={value} type="button" disabled={working}
        onClick={()=>rate(value)}>Should be {name}</button>)}
    </div>}
    <p>Saved locally on your device — your feedback improves ratings just for you.</p>
    {problem&&<p role="alert">{problem}</p>}
  </div>
}

export function RatingSettings(){
  const {state,working,problem}=useLedger()
  const [message,setMessage]=useState('')
  const n=state.rows.length
  function download(){
    const url=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:'application/json'}))
    const a=document.createElement('a')
    a.href=url;a.download='spyglass-feedback.json';a.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <section className="form-block personal-settings">
    <h3>Local Feedback</h3>
    <p>{n} saved · {n-state.start} active · {local?'Local JSON file':'Browser IndexedDB'}</p>
    <p>Five ratings for the same detector and mode unlock a small personal adjustment. Only scores, register, detector, mode and your answer are saved. Reset keeps the archive and starts fresh.</p>
    <div className="rating-actions">
      <button type="button" disabled={working||!n} onClick={download}>Export JSON</button>
      <button type="button" disabled={working||state.start===n} onClick={async()=>{
        if(await send({action:'reset'}))setMessage('Personal calibration reset. Original scores restored.')
      }}>Reset personal calibration</button>
      <button type="button" disabled={working||!n} onClick={async()=>{
        if(confirm('Delete all local ratings and reset personal calibration?')&&await send({action:'clear'}))setMessage('All local feedback cleared.')
      }}>Clear feedback</button>
    </div>
    <p role="status">{problem||message}</p>
    {local&&<details><summary>Optional EditLens setup</summary>
      <p>For the Python research engine, request access to pangram/editlens_roberta-large under CC BY-NC-SA 4.0. With your own HF_TOKEN in the terminal environment, run <code>python scripts/models.py editlens</code> in the project folder. The loader downloads the gated model separately. The 3.4 detector remains unchanged.</p>
    </details>}
  </section>
}
