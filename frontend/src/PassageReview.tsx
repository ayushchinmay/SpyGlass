import { useMemo, useState } from 'react'
import { ArrowRight, ChevronDown, FileDiff, ScanLine } from 'lucide-react'
import { LIMIT, normal, pct, signalPct, type Report } from './api'
import { draftChanges, localPeaks, styleBreaks } from './local/draftReview'
import './passageReview.css'

export type Draft = {original:string; compared?:string}
type Props = {
  report:Report; text:string; previous?:string; inspect:(index:number)=>void
  draft:Draft; setDraft:(value:Draft)=>void
}
const range=(start:number,end:number)=>start===end?'Line '+(start+1):'Lines '+(start+1)+'–'+(end+1)

function Compare({report,text,previous,inspect,draft,setDraft}:Props) {
  const {original,compared}=draft
  const [open,setOpen]=useState(Boolean(original))
  const result=useMemo(()=>compared===report.id && original && original.length<=LIMIT ?
    draftChanges(original,text,report.lines) : undefined,[compared,original,report.id,report.lines,text])
  const tooLong=original.length>LIMIT
  return <details className="disclosure" data-compare="" open={open} onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary><FileDiff/>Compare drafts<ChevronDown className="collapse-icon"/></summary>
    <div className="disclosure-body draft-review">
      <p>The editor holds your current version. Paste the earlier draft below. It stays in memory for this document and is never saved in history.</p>
      <label>Earlier draft
        <textarea className="field" spellCheck={false} rows={4} value={original}
          placeholder="Paste the original version here…" onChange={e=>setDraft({original:normal(e.target.value)})}/>
      </label>
      {tooLong && <p role="alert">Choose an earlier version under {LIMIT.toLocaleString()} characters.</p>}
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn secondary" disabled={!original.trim()||tooLong}
          onClick={()=>setDraft({original,compared:report.id})}>Compare versions</button>
        {!original && previous?.trim() && previous!==text && previous.length<=LIMIT &&
          <button className="text-btn" onClick={()=>setDraft({original:previous})}>Use previous edit</button>}
        {original && <button className="text-btn" onClick={()=>setDraft({original:''})}>Clear earlier draft</button>}
      </div>
      {result===null && <p className="notice">The drafts differ too much for a quick comparison. Try comparing one section at a time.</p>}
      {result && (original===text ? <p role="status">The two versions are identical.</p> : <>
        <p role="status"><b>{result.added} words added · {result.removed} removed</b>
          {!!result.touched.length && <span> · {result.touched.length} {result.touched.length===1?'line':'lines'} affected in this scan</span>}
        </p>
        <p>Insertions are underlined. Deletions are crossed out. Edits alone cannot tell you which tool or person made them.</p>
        <div className="draft-diff" tabIndex={0} role="region" aria-label="Changes between drafts">
          {result.changes.map((p,i)=>p.added?<ins key={i}>{p.value}</ins>:p.removed?<del key={i}>{p.value}</del>:p.value)}
        </div>
        {!!result.touched.length && <>
          <p>Inspect changed lines in the current scan. Scores describe the whole line. Removed passages and excluded context have no current score.</p>
          <div className="draft-links">{result.touched.map(i=>
            <button key={i} onClick={()=>inspect(i)}>Line {i+1} · {report.involvement==null?'Review':signalPct(report.lines[i].score)}</button>)}</div>
        </>}
      </>)}
    </div>
  </details>
}

export function PassageReview(props:Props){
  const {report,inspect}=props
  const {lines}=report
  const enabled=report.involvement!=null && !report.provisional
  const peaks=useMemo(()=>enabled?localPeaks(lines):[],[lines,enabled])
  const {shifts,comparisons}=useMemo(()=>styleBreaks(lines),[lines])
  return <>
    <details className="disclosure">
      <summary><ScanLine/>Passage review<ChevronDown className="collapse-icon"/></summary>
      <div className="disclosure-body passage-review">
        <p>Use these comparisons to choose what to read. In a check of 750 human passages, 197 had a local peak and 327 had a style shift. Neither changes the verdict.</p>
        <h4>Local AI signal</h4>
        {!peaks.length && <p>{enabled?'No clear peak against nearby prose. Subtle edits may still be missed.':'A local signal needs at least 80 original words of supported prose.'}</p>}
        {peaks.map(p=><button className="review-entry" key={p.start} onClick={()=>inspect(p.focus)}>
          <b>{range(p.start,p.end)} <ArrowRight/></b>
          <span>{signalPct(p.score)} here · {signalPct(p.nearby)} nearby</span>
          <span className="review-excerpt">{lines[p.focus].text}</span>
        </button>)}
        <h4>Writing style</h4>
        {!!shifts.length && <p>Dialogue, a new topic or ordinary revision can change the rhythm. These changes alone tell you nothing about who wrote the passage.</p>}
        {!shifts.length && <p>{comparisons?'No large changes across the sections compared.':'Style comparison needs at least three sentences and 40 words on each side.'}</p>}
        {shifts.map(s=><button key={s.boundary} className="review-entry" onClick={()=>inspect(s.boundary)}>
          <b>Shift at line {s.boundary+1}<ArrowRight/></b>
          <span>{range(s.start,s.boundary-1)} compared with {range(s.boundary,s.end).toLowerCase()}</span>
          <span>Words per sentence · {s.left.length.toFixed(1)} → {s.right.length.toFixed(1)}</span>
          <span>Length variation · {s.left.rhythm.toFixed(1)} → {s.right.rhythm.toFixed(1)} words</span>
          {s.word && <span>“{s.word}” per 100 words · {s.left.rate.toFixed(1)} → {s.right.rate.toFixed(1)}</span>}
        </button>)}
        <details><summary>How are these chosen?</summary>
          <p>A peak spans one to three sentences and at least ten words. The word-weighted signal must reach {pct(.55)} and exceed nearby prose by 20 points. Short spans are less reliable.</p>
          <p>Style shifts use changes in average length, the usual length difference between successive sentences and common word use. At least two measures must shift. Each list shows up to three separate regions.</p>
        </details>
      </div>
    </details>
    <Compare {...props}/>
  </>
}
