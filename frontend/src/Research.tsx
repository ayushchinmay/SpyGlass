import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import sample from './park34.json'
import benchmark from './results34.json'
import './research.css'

import { Caution, RatingBar, usePersonal } from './PersonalFeedback'
import { localBand, type Features } from './local/personal'

type Scan = typeof sample & {register?:Features['register'];proposal?:string}
const pct = (value:number) => (value * 100).toFixed(1) + '%'
const local = location.origin === 'http://127.0.0.1:8730'

export function Research({ text, example, close }: {text:string; example:string; close:()=>void}) {
  const ref=useRef<HTMLDialogElement>(null)
  const [ready, setReady]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [actual,setActual]=useState<Scan|null>(null)
  const [showExample,setExample]=useState(!local)
  const [focus,setFocus]=useState<number|null>(null)
  useEffect(()=>{
    const dialog=ref.current!
    dialog.showModal()
    if (local) fetch('/local34',{method:'POST',headers:{'Content-Type':'application/json'},body:'null'})
      .then(async r=>r.ok && !!(await r.json()).ready).then(on=>{setReady(on);setExample(!on)}).catch(()=>setExample(true))
    return ()=>dialog.close()
  },[])
  async function scan(){
    if(!local||!ready||busy)return
    setBusy(true); setError(''); setFocus(null); setExample(false)
    try {
      const r=await fetch('/local34',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(text)})
      if (!r.ok)throw Error(r.status===413?'Please select a document under 20,000 characters.':'The local detector could not finish. Check the model files and try again.')
      const data=await r.json()
      if(data.error)throw Error(data.error)
      setActual(data)
    }catch(e){setError(e instanceof Error?e.message:'Local analysis unavailable.')}
    finally{setBusy(false)}
  }
  const result:Scan|null=showExample?sample:actual
  const x:Features={engine:'local34',mode:'strict',register:result?.register??'unknown',
    signal:Math.max(result?.generation??0,result?.editing??0),extent:result?.extent??0,
    generation:result?.generation,editing:result?.editing}
  const adjusted=usePersonal(x)
  const label=result&&!showExample&&!result.provisional?localBand(result.verdict,x.signal,adjusted.signal,result.proposal??'Possible AI / Review'):result?.verdict
  const chars=Array.from((showExample?example:text).replace(/\r\n/g,'\n'))
  return <dialog className="research34" ref={ref} aria-labelledby="title34" onCancel={close}
    onClick={e=>{if(e.target===ref.current)close()}}>
    <div>
      <header><div><small>SPYGLASS  /  EXPERIMENTAL</small>
        <h2 id="title34">3.4 Local results</h2></div>
        <button aria-label="Close results" onClick={close}><X size={21}/></button></header>
      <Caution />
      {ready?<><p>Compare the current document with the 3.4 Strict detector on this computer. The first run loads the local models and may take a minute.</p>
        <button className="run34" onClick={scan} disabled={busy||!text.trim()}>{busy?'Analyzing locally…':'Analyze current document'}</button>
        <button className="sample34" onClick={()=>{setExample(true);setFocus(null)}}>View example</button></>:
        <p>The web editor uses Quick scan or your installed model. This saved example shows the separate 3.4 research detector, which runs on a computer with the local model files.</p>}
      {error&&<p role="alert">{error}</p>}
      {result&&<>
        <section><small>{showExample?'SAVED EXAMPLE  /  CEDAR STREET':'YOUR DOCUMENT  /  STRICT'}</small>
          <h3>{label}</h3>
          {!showExample&&label&&!result.provisional&&<RatingBar x={x} label={label} base={result.verdict}/>}
          <div className="meters34">{[['Generation track',result.generation],['Editing track',result.editing],['Edit extent',result.extent]].map(([name,v])=>
            <div key={name}>{name}<b>{pct(Number(v))}</b><progress max="1" value={Number(v)}/></div>)}</div>
          <p>Generation and editing are separate signals. Extent estimates how much changed. None proves authorship.</p>
          <div className="key34"><strong>Word evidence</strong><span aria-live="polite">{focus==null?'Tap a word to inspect':pct(focus)+' edit score'}</span></div>
          <div className="tokens34">{result.tokens.map(([start,end,v],i)=>{
            const prev=i?result.tokens[i-1][1]:0
            return <span key={i}>{chars.slice(prev,start).join('')}<mark title={pct(v)} onClick={()=>setFocus(v)}
              onMouseEnter={()=>setFocus(v)} style={{backgroundColor:'rgba(238,151,40,'+(.78*v)+')'}}>{chars.slice(start,end).join('')}</mark></span>
          })}{chars.slice(result.tokens.at(-1)?.[1]??0).join('')}</div>
          <p>Darker amber means stronger evidence of an edit. Short passages and isolated words are less reliable.</p>
        </section></>}
      <h3>Local benchmark</h3>
      <p>{benchmark.passed} of 18 detection checks passed across 45,456 documents, a 306-document style test and four live examples. Rates use eligible inputs. Reviews count separately.</p>
      <table><thead><tr><th>Measure</th><th>3.3b</th><th>3.4</th><th>Goal</th></tr></thead>
        <tbody>{benchmark.rows.map(row=><tr key={row.name}><td>{row.name}</td><td>{row.before}</td>
          <td className={row.pass?'pass34':'miss34'}>{row.after} {row.pass?'✓':'×'}</td><td>{row.goal}</td></tr>)}</tbody></table>
      <p>Recall measures how often the detector flagged AI involvement. False alerts count human work flagged as AI. These numbers apply to 3.4 Local only.</p>
      <a href="https://github.com/ayushchinmay/SpyGlass/blob/main/docs/V3_4_AUDIT.md" target="_blank" rel="noreferrer">Full results and limitations ↗</a>
      <p><a href="https://github.com/ayushchinmay/SpyGlass/blob/main/docs/V3_4_COMPARISON.md" target="_blank" rel="noreferrer">Compare the browser modes with Pangram, GPTZero and ZeroGPT ↗</a></p>
    </div>
  </dialog>
}
