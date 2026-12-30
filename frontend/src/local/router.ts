import type { Options, Report, Style, StreamMessage, Profile, Provider } from '../api'
import type { learn } from './learning'
import { rewriteLLM } from './rewriteLLM'
import { enhance } from './neural'
import { pairedScan } from './paired'
import { instantMode } from './pairedCore'
import { sensitivity } from './sensitivity'
import { factVersion, maskSources } from './noise'
import { BOOK_LIMIT, type BookReport } from './bookPlan'
import { compare, flaggedLines, preservationIssues } from './editingEvidence'
import { suggest,lookup,ruleRewrite,humanizeSelection,type Voice } from './editing'
import { get,all,drop,saveDoc,saveProfile,key,documents,summary,type History,type Portfolio,type Sample,type Fact } from './storage'

const root=new URL('.',document.baseURI)
if(import.meta.env.PROD && 'serviceWorker' in navigator){
  navigator.serviceWorker.register(new URL('sw.js',root),{scope:root.pathname})
    .then(()=>navigator.serviceWorker.ready)
    .then(()=>window.dispatchEvent(new Event('spyglass-offline-ready')))
    .catch(()=>console.warn('Offline caching is unavailable in this browser.'))
}
type Payload = {
  skipPaired?:boolean;book?:BookReport
  text:string; context?:string; profile_id?:string|null; save?:boolean; title?:string; options:Options
  label:Sample['label']|'skip';scope?:Sample['scope'];tag?:string;style:Style;phrase?:boolean;provider:Provider
  model:string; port:number; enhance?:boolean; whole?:boolean; humanize?:boolean
} & Partial<Pick<Profile,'name'|'notes'|'esl'|'whitelist'>>

let worker:Worker|undefined
let serial=0
const running=new Map<number,{resolve:(result:unknown)=>void;reject:(e:Error)=>void}>()
function task<T>(op:string,text:string,context='',docs: Sample[]=[],signal?:AbortSignal){
  signal?.throwIfAborted()
  if(!worker){
    worker=new Worker(new URL('./scan.worker.ts',import.meta.url),{type:'module',name:'SpyGlass'})
    worker.onmessage=({data})=>{
      const job=running.get(data.id)
      if(!job) return
      if(data.error) job.reject(new Error(data.error))
      else job.resolve(data.result)
    }
    worker.onerror=()=>{
      worker?.terminate()
      worker=undefined
      for(const job of running.values()) job.reject(Error('Could not start the local analyzer. Reload the site to restore its offline files.'))
    }
  }
  const id=++serial
  return new Promise<T>((resolve,reject)=>{
    const clean=()=>{running.delete(id); signal?.removeEventListener('abort',abort)}
    const abort=()=>{clean();reject(new DOMException('Canceled','AbortError'))}
    signal?.addEventListener('abort',abort,{once:true})
    running.set(id,{resolve:value=>{clean();resolve(value as T)},reject:error=>{clean();reject(error)}})
    // Only numeric reference facts are required for inference.
    worker!.postMessage({id,op,text,context,docs:docs.map(({key,label,fact})=>({key,label,fact})),base:root.href})
  })
}
export async function bookReferences(id:string,text:string){
  // Exclude the current book. Never copy the underlying profile texts to the worker.
  return documents(await portfolio(id),await key(text)).map(({key,label,fact})=>({key,label,fact}))
}
async function portfolio(id:string){
  const profile=await get<Portfolio>('profiles',id)
  if(!profile) throw Error('That profile was deleted. Choose another profile.')
  // Older reference features use a different structure transform. Recompute
  // locally on read and persist on the next explicit profile change.
  for (const sample of profile.events) {
    if (sample.scope==='document' && sample.fact?.version!==factVersion) {
      sample.key=await key(sample.text)
      sample.fact=await task<Fact>('example',sample.text)
    }
  }
  return profile
}
const stamp=()=>new Date().toISOString()
const check=(text:string)=>{
  if(!text?.trim()) throw Error('Enter some text first.')
  if([...text].length>60000) throw Error('Choose a passage up to 60,000 characters.')
}
const emptyVoice=():Voice=>({notes:'',whitelist:[],traits:[],snippets:[]})
async function voice(data:Payload):Promise<Voice>{
  if(!data.profile_id) return emptyVoice()
  const p=await portfolio(data.profile_id)
  const human=documents(p,await key(data.text)).filter(r=>r.label==='human' && r.fact)
  const traits:string[]=[],freq=new Map<string,number>()
  let length=0, secondMoment=0, contractions=0
  const selected=new Set(data.text.toLowerCase().match(/[\p{L}\p{N}]+/gu)??[])
  const relevance=human.map(r=>{
    const terms=new Set(r.text.toLowerCase().match(/[\p{L}\p{N}]+/gu)??[])
    let common=0
    for(const t of terms){
      if(t.length>6) freq.set(t,(freq.get(t)??0)+1)
      if(selected.has(t)) common++
    }
    const f = r.fact!.features
    length+=f[3]; secondMoment+=f[4]**2+f[3]**2; contractions+=f[8]
    return {content:r.text.slice(0,240),score:common/Math.max(1,selected.size+terms.size-common)}
  })
  if(human.length) {
    // Equally weighted documents, including within- and between-text variation.
    const mean = length/human.length, variance = Math.max(0, secondMoment/human.length-mean**2)
    traits.push('Average sentence length '+mean.toFixed(1)+' words',
      'Sentence length variance '+variance.toFixed(1)+' words² (SD '+Math.sqrt(variance).toFixed(1)+' words)',
      (100*contractions/human.length).toFixed(1)+' estimated contractions per 100 words')
  }
  const terms=[...freq].filter(([,n])=>n>=Math.max(2,Math.ceil(.30*human.length))).sort((a,b)=>b[1]-a[1]).slice(0,50)
  return {notes:p.notes,whitelist:[...p.whitelist,...terms.map(([t])=>t)],traits,
    snippets:relevance.sort((a,b)=>b.score-a.score).slice(0,2).map(r=>r.content)}
}

async function change(id:string,action:string,data:Payload,signal?:AbortSignal){
  const p=await portfolio(id)
  let message=''
  if(action==='reset'){p.events=[];message='Reset learning'}
  else if(action==='rollback'){
    if(!p.events.length) throw Error('No learning changes to undo.')
    p.events.pop();message='Rolled back last change'
  }else{
    check(data.text)
    if(data.label==='skip') return summary(p)
    if(!['human','assisted','ai'].includes(data.label)) throw Error('Unsupported label.')
    const sig=await key(data.text),scope=data.scope??'document',tag=(data.tag??'').slice(0,100)
    const previous=[...p.events].reverse().find(r=>r.scope===scope && r.key===sig)
    if(previous && previous.label===data.label && previous.tag===tag) return summary(p)
    const fact=scope==='document' ? await task<Fact>('example',data.text,'',[],signal) : undefined
    p.events.push({key:sig,scope,label:data.label,text:data.text,tag,fact})
    message=data.label+' '+scope+(tag?' · '+tag:'')
  }
  const refs=documents(p)
  const result=await task<Awaited<ReturnType<typeof learn>>>('learn','','',refs,signal)
  if(result.accepted!=null) message+=result.accepted?' · fit accepted':' · fit rejected'
  p.tier=result.tier
  for(const label of ['human','assisted','ai'] as const) p[label]=refs.filter(r=>r.label===label).length
  p.count=refs.length;p.version++
  p.audit=[{version:p.version,created_at:stamp(),count:p.count,action:message,...result.metrics},...p.audit].slice(0,100)
  signal?.throwIfAborted()
  await saveProfile(p)
  return summary(p)
}
async function retain(data:Payload,result:Report|null){
  if(!data.text.trim() || data.text.length>BOOK_LIMIT)throw Error('Save a document of up to 3,000,000 characters.')
  const id=result?.id??data.book?.id??crypto.randomUUID()
  await saveDoc({id,title:data.title?.trim()||data.text.trim().split('\n')[0].slice(0,70),
    text:data.text,profile_id:data.profile_id??null,result,book:data.book,words:result?.words??data.text.trim().split(/\s+/u).length,
    score:result?.involvement??null,band:result?.band??null,created_at:stamp()})
  return {id}
}
async function analyze(data:Payload,signal?:AbortSignal){
  check(data.text)
  const docs=data.profile_id?documents(await portfolio(data.profile_id),await key(data.text)):[]
  const masked=maskSources(data.text)
  const text=masked.trimEnd()
  const instant=await task<Report>('analyze',text,maskSources(data.context??''),docs,signal)
  const result=data.skipPaired?instant:await pairedScan(instant,text.trim(),signal)
  const report=result.paired?result:instantMode(result,sensitivity())
  if(data.enhance) await enhance(report,signal)
  if(masked!==data.text){
    report.warnings.push('Links, email addresses and recognized source lines were ignored for scoring.')
    for(const line of report.lines) line.text=data.text.slice(line.start,line.end)
  }
  signal?.throwIfAborted()
  if(data.save) await retain(data,report)
  return report
}
export async function localRequest(path:string,payload?:unknown,signal?:AbortSignal,method?:string):Promise<unknown>{
  signal?.throwIfAborted()
  const data=(payload??{}) as Payload
  const verb=method??(payload===undefined?'GET':'POST')
  if(path==='analyze') return analyze(data,signal)
  if(path==='models/status') return {models:[],offline:true,version:'SG-2.3'}
  if(path.startsWith('thesaurus?')) return lookup(new URLSearchParams(path.slice(path.indexOf('?')+1)).get('q')??'')
  if(path==='humanize/suggest') return {suggestions:suggest(data.text,data.options,await voice(data))}
  if(path==='feedback'&&data.profile_id) return change(data.profile_id,'feedback',data,signal)
  const [section,id,action]=path.split('/')
  if(section==='history'){
    if(verb==='DELETE'){await drop('history',id);return {ok:true}}
    if(verb==='POST') return retain(data,null)
    if(id){
      const doc=await get<History>('history',id)
      if(!doc) throw Error('Saved document no longer available.')
      return doc
    }
    const rows=await all<History>('history')
    return {items:rows.map(({id,title,words,band,score,created_at,profile_id,book})=>({id,title,words,band,score,created_at,profile_id,chapters:book?.sections.length}))
      .sort((a,b)=>b.created_at.localeCompare(a.created_at))}
  }
  if(section==='profiles'){
    if(verb==='DELETE'&&id){await drop('profiles',id);return {ok:true}}
    if(verb==='GET') return id?summary(await portfolio(id)):{profiles:(await all<Portfolio>('profiles')).map(summary).sort((a,b)=>a.name.localeCompare(b.name))}
    if(id&&['samples','reset','rollback'].includes(action)) return change(id,action,data,signal)
    if(!action){
      const p:Portfolio=id?await portfolio(id):{id:crypto.randomUUID(),name:'',notes:'',esl:false,whitelist:[],human:0,ai:0,assisted:0,count:0,version:0,tier:0,audit:[],events:[],revision:''}
      p.name=(data.name??p.name).trim().slice(0,80)
      if(!p.name) throw Error('Name this profile first.')
      p.notes=(data.notes??p.notes).slice(0,3000);p.esl=data.esl??p.esl
      p.whitelist=(data.whitelist??p.whitelist).map(t=>t.trim().slice(0,100)).filter(Boolean).slice(0,200)
      await saveProfile(p)
      return summary(p)
    }
  }
  throw Error('This option is available in the local research edition.')
}
export async function localStream(path:string,payload:unknown,signal:AbortSignal,receive:(event:StreamMessage)=>void){
  const data=payload as Payload
  signal.throwIfAborted()
  if(path==='analyze/stream'){
    receive({type:'progress',message:'Analyzing in this browser'})
    const result=await analyze(data,signal)
    if(signal.aborted) return
    result.engines.forEach(engine=>receive({type:'engine',engine}))
    receive({type:'result',result});return
  }
  if(path==='paraphrase/stream'){
    check(data.text)
    const v=await voice(data)
    if(data.provider==='rules'){
      let chosen=data.humanize ? humanizeSelection(data.text,v,data.options) : ruleRewrite(data.text,data.style,v)
      // Keep the complete style pass by default. If it raises the signal,
      // try a narrower edit. Never alter the score, original or profile.
      if (data.whole && !data.phrase && chosen!==data.text && data.text.length<=6000) {
        const choices=new Set([chosen,ruleRewrite(data.text,data.style,v,'structure'),ruleRewrite(data.text,data.style,v,'wording')])
        const scan = (text:string) => analyze({...data,text,save:false,enhance:false},signal)
        const baseline=await scan(data.text)
        // Prefer a full revision. Also offer focused changes on the strongest
        // sentences, keeping original offsets, quotes and surrounding prose.
        if (!data.context?.trim() && baseline.involvement != null) {
          const focus = flaggedLines(data.text, baseline)
          const source = [...new Set([...focus, ...[...baseline.lines].sort((a,b)=>b.score-a.score)])]
          for (const line of source.filter(l=>!l.excluded && l.words>=7).slice(0,5)) {
            const original=data.text.slice(line.start,line.end)
            if (original!==line.text) continue
            const local=ruleRewrite(original,data.style,v)
            if (local!==original && !preservationIssues(original,local).length)
              choices.add(data.text.slice(0,line.start)+local+data.text.slice(line.end))
          }
        }
        choices.delete(data.text)
        let best=Infinity
        chosen=data.text
        for(const option of choices){
          if(preservationIssues(data.text,option,v.whitelist).length) continue
          if(baseline.involvement==null){chosen=option;break}
          const result=await scan(option)
          if(result.involvement==null) continue
          const {after}=compare(baseline,result)
          if(after<best){chosen=option;best=after}
          if(best<baseline.involvement-.0001) break
        }
      }
      receive({type:'token',text:chosen})
    }else await rewriteLLM(data,v,signal,text=>{if(text) receive({type:'token',text})})
    signal.throwIfAborted()
    receive({type:'done',provider:data.provider});return
  }
  throw Error('Unknown operation.')
}
