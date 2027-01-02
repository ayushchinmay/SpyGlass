import { useMemo, useState } from 'react'
import { ArrowLeft, ChevronRight, Download, Fingerprint, BookOpen } from 'lucide-react'
import { signalPct, type Panel } from './api'
import { FamilyAnalysis } from './Attribution'
import { familyComparison, familyInput, minFamilyWords, minMatchWords } from './local/maa'
import { canFingerprint, isAlert, summarize, type BookReport, type Passage } from './local/bookPlan'
import { modeName, useSensitivity } from './local/sensitivity'
import './book.css'

export type Location={chapter:number;passage:number}
type Props={
  report:BookReport; text:string; panel:Panel; selected:Location|null
  pick:(at:Location,tab:'lines'|'fingerprint')=>void; back:()=>void
}
const fmt=(v:number|null|undefined)=>signalPct(v??null,1)
const count=(n:number)=>n.toLocaleString()
function snippet(text:string,p:Passage){
  const s=text.slice(p.start,p.end).trim().replace(/\s+/g,' ')
  return s.length>115?s.slice(0,115)+'…':s
}
function bar(v:number|null){
  return <span className="book-bar"><i style={{width:(v??0)*100+'%'}}/></span>
}
function Pager({page,n,go}:{page:number;n:number;go:(p:number)=>void}){
  if(n<=1)return null
  return <div className="book-pager"><button className="text-btn" disabled={!page} onClick={()=>go(page-1)}>Previous</button>
    <span>{page+1} / {n}</span><button className="text-btn" disabled={page>=n-1} onClick={()=>go(page+1)}>Next</button></div>
}

export function BookAnalysis({report,text,panel,selected,pick,back}:Props){
  const mode=useSensitivity()
  const [sort,setSort]=useState(false)
  const [page,setPage]=useState(0)
  const [offset,setOffset]=useState<number>()
  const {sections}=report
  const {rows,total,ranked,matches}=useMemo(()=>{
    const rows=sections.map((section,chapter)=>({chapter,section,stats:summarize(section.passages,mode)}))
    const all=sections.flatMap((s,chapter)=>s.passages.map((p,passage)=>({chapter,passage,p})))
    const ranked=all.filter(x=>x.p.signal!=null).sort((a,b)=>b.p.signal!-a.p.signal!)
    return {rows,total:summarize(all.map(x=>x.p),mode),ranked,matches:ranked.filter(x=>canFingerprint(x.p,mode))}
  },[sections,mode])
  const ordered=sort?[...rows].sort((a,b)=>(b.stats.peak?.signal??-1)-(a.stats.peak?.signal??-1)):rows
  function download(){
    const data={model:report.model,mode,signal:'Word-weighted mean over eligible non-overlapping passages',
      offsets:'Zero-based UTF-16, end exclusive. Short detail rows are for review only.',
      summary:total,sections:rows.map(({section,stats})=>({...section,stats}))}
    const link=document.createElement('a')
    link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
    link.download='SpyGlass-book-report.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  const header=<button className="text-btn book-back" onClick={back}><ArrowLeft/>Book report</button>
  const preferred=selected??matches[0]??ranked[0]??{chapter:0,passage:0}
  const {chapter,passage}=preferred
  const row=rows[chapter], current=row.section.passages[passage]
  if(panel==='fingerprint'){
    const eligible=current&&canFingerprint(current,mode)
    return <><div className="section book">{header}
      <h3>AI fingerprinting</h3>
      <p>Which AI family does this passage resemble? Compare its style with OpenAI (GPT), Claude, Gemini, Mistral and Llama. Scores cover only the selected passage.</p>
      <label>Eligible passages · {matches.length}
        <select className="field" aria-label="Passage to fingerprint" disabled={!matches.length}
          value={eligible?chapter+'-'+passage:''} onChange={e=>{
            const [chapter,passage]=e.target.value.split('-').map(Number)
            pick({chapter,passage},'fingerprint')
          }}>
          {!eligible&&<option value="" disabled>{matches.length?'Choose a passage':'No eligible passages'}</option>}
          {matches.map(x=><option key={x.chapter+'-'+x.passage} value={x.chapter+'-'+x.passage}>
            {sections[x.chapter].title} · ¶ {x.passage+1} · {fmt(x.p.signal)}{familyComparison(x.p.words,x.p.bands?.[mode]) !== 'full' ? ' · Scores only' : ''}</option>)}
        </select>
      </label>
      {current&&<button className="book-snippet" onClick={()=>pick(preferred,'lines')}>{snippet(text,current)} <ChevronRight/></button>}
      {!eligible&&<p>Style scores require at least {minFamilyWords} original words and an AI assistance or generation alert in the same passage. Light alerts show scores only. A family match also needs at least {minMatchWords} words.</p>}
    </div>
    {eligible&&<FamilyAnalysis key={report.id+'-'+current.start+mode}
      count={current.words} band={current.bands![mode]} text={familyInput(text.slice(current.start,current.end),current.excluded)} />}</>
  }
  if(panel==='lines'){
    const list=row.section.passages
    const from=offset??Math.floor(passage/20)
    const highest=row.stats.peak
    return <div className="section book">{header}
      <label>Section {chapter+1} of {sections.length}
        <select className="field" aria-label="Book section" value={chapter} onChange={e=>{
          setOffset(undefined)
          pick({chapter:Number(e.target.value),passage:0},'lines')
        }}>{sections.map((s,i)=><option key={i} value={i}>{s.title}</option>)}</select>
      </label>
      <div className="book-stats">
        <div>Mean signal<b>{fmt(row.stats.mean)}</b></div>
        <div>Peak signal<b>{fmt(highest?.signal)}</b></div>
        <div>Alerts<b>{row.stats.alerts} / {row.stats.assessed}</b></div>
      </div>
      <div className="section-head"><b>Passages</b>{highest&&<button className="text-btn ml-auto" onClick={()=>{
        setOffset(undefined);pick({chapter,passage:list.indexOf(highest)},'lines')
      }}>Jump to peak</button>}</div>
      <p>Choose a passage to highlight it in the editor. Short readings are for review only.</p>
      {!list.length&&<p>No readable words in this section.</p>}
      {list.slice(20*from,20*from+20).map((p,i)=>{
        const index=from*20+i, at={chapter,passage:index}
        return <div className={'book-passage'+(p.detail?' detail':'')} key={p.start+'-'+index}>
          <button className="book-row" aria-pressed={passage===index} onClick={()=>pick(at,'lines')}>
            <span className="book-name"><b>¶ {index+1} · {count(p.words)} words</b>
              <strong>{fmt(p.signal)}</strong></span>
            <span>{snippet(text,p)}</span>
            <small>{p.bands?.[mode]??(p.signal==null?'Insufficient supported prose':p.detail?'Short paragraph · Review only':'Short passage · Review only')}</small>
          </button>
          {canFingerprint(p,mode)&&<button className="text-btn" onClick={()=>pick(at,'fingerprint')}>
            <Fingerprint/>AI fingerprinting</button>}
        </div>
      })}
      <Pager page={from} n={Math.ceil(list.length/20)} go={setOffset}/>
    </div>
  }
  const top=ranked.filter(x=>isAlert(x.p,mode)).slice(0,3)
  const prominent=top.length?top:ranked.slice(0,3)
  return <div className="book">
    <section className="section">
      <div className="section-head"><h3><BookOpen/>Book report</h3>
        <button className="text-btn ml-auto" onClick={download} aria-label="Export book report"><Download/>Export</button>
      </div>
      <p>{report.model} Quick scan · {modeName[mode]} · {count(sections.length)} sections</p>
      <div className="book-stats">
        <div>Mean signal<b>{fmt(total.mean)}</b></div>
        <div>Peak signal<b>{fmt(total.peak?.signal)}</b></div>
        <div>Alerts<b>{count(total.alerts)} / {count(total.assessed)}</b></div>
      </div>
      <p>{count(total.words)} assessed words · {count(total.covered)} in flagged passages{total.short>0?' · '+count(total.short)+' outside coverage':''}</p>
      {rows.length>1 && <>
        <div className="book-map" role="group" aria-label="Signal peaks in reading order">
          {Array.from({length:Math.min(48,rows.length)},(_,i)=>{
            const range=rows.slice(Math.floor(i*rows.length/48),Math.floor((i+1)*rows.length/48))
            const group=rows.length<=48?[rows[i]]:range
            const alerts=group.reduce((sum,r)=>sum+r.stats.alerts,0)
            const strongest=group.reduce((a,b)=>(a.stats.peak?.signal??-1)>=(b.stats.peak?.signal??-1)?a:b)
            const {section,chapter,stats}=strongest
            const title=(group.length===1?section.title:'Sections '+(group[0].chapter+1)+'–'+(group.at(-1)!.chapter+1))+
              ' · '+alerts+' alerts · Peak '+fmt(stats.peak?.signal)
            return <button key={chapter} title={title} aria-label={title} className={alerts?'flag':''}
              onClick={()=>pick({chapter,passage:stats.peak?section.passages.indexOf(stats.peak):0},'lines')}>
              <i style={{height:Math.max(4,(stats.peak?.signal??0)*100)+'%'}}/>
            </button>
          })}
        </div>
        <div className="book-axis"><span>Start</span><span>Peak signal · Amber has alerts</span><span>End</span></div>
      </>}
      <p>Mean signal weights eligible passages by word count. Peaks include short passages for review. Neither measures the percentage of words written by AI.</p>
      {!total.assessed&&<p className="notice">No passage has enough supported prose for a verdict. At least 80 original English words are needed.</p>}
      {report.context&&<p>Matching context was excluded.</p>}
      <p>{report.profile?'Includes the profile at scan time. ':''}Personal rating adjustments and optional neural models are off for books.</p>
    </section>
    {prominent.length>0&&<section className="section">
      <h4>{top.length?'Strongest alerts':'Highest signals · No alerts'}</h4>
      {prominent.map(x=><button key={x.p.start+'-'+x.passage} className="book-row" onClick={()=>pick(x,'lines')}>
        <span className="book-name"><b>{sections[x.chapter].title} · ¶ {x.passage+1}</b><strong>{fmt(x.p.signal)}</strong></span>
        <span>{snippet(text,x.p)}</span><small>{x.p.bands?.[mode]??'Short · Review only'}</small>
      </button>)}
      {total.peak && !total.peak.bands && top.length>0 &&
        <button className="text-btn" onClick={()=>pick(ranked[0],'lines')}>Review short peak · {fmt(total.peak.signal)}</button>}
    </section>}
    <section className="section">
      <div className="section-head"><h4>Section signals</h4>
        <button className="text-btn ml-auto" onClick={()=>{setSort(!sort);setPage(0)}}>{sort?'Book order':'Highest peak first'}</button></div>
      <p>Bars show mean signal. Select a section to inspect its strongest passage.</p>
      {ordered.slice(page*30,page*30+30).map(({section,chapter,stats})=>
        <button key={chapter} className="book-row" onClick={()=>pick({chapter,passage:stats.peak?section.passages.indexOf(stats.peak):0},'lines')}>
          <span className="book-name"><b>{section.title}</b><strong>{fmt(stats.mean)}</strong></span>
          {bar(stats.mean)}
          <small>{count(stats.words)} assessed words · {stats.alerts} alerts · Peak {fmt(stats.peak?.signal)}</small>
        </button>)}
      <Pager page={page} n={Math.ceil(rows.length/30)} go={setPage}/>
    </section>
  </div>
}
