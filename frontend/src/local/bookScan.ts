import type { Span } from '../api'
import { detectQuick, type DetectorProfile } from './detector'
import { words } from './detectorFeatures'
import { maskSources } from './noise'
import { instantMode } from './pairedCore'
import { chapters, type BookReport, type Chapter, type Passage } from './bookPlan'

type Unit=Span & {n:number}
function* blocks(text:string,chapter:Chapter):Generator<Unit>{
  // Single newlines often wrap PDF text. Keep a line break after terminal
  // punctuation, at blank lines and before indents. Bound very long paragraphs.
  const body=text.slice(chapter.body,chapter.end)
  const breaks=/\n(?:[ \t]*\n)+|(?<=[.!?…“”"'’)])\n|\n(?=[ \t])/gu
  let offset=0
  function* split(end:number){
    const raw=body.slice(offset,end)
    const part=raw.trim()
    const base=chapter.body+offset+raw.length-raw.trimStart().length
    let start=base
    const finish=start+part.length
    offset=end
    if(!part)return
    let count=0,lastStop=0,stopCount=0
    for(const m of part.matchAll(words)){
      const a=base+m.index!
      if(count>=120 && /[.!?]["”'’)]*\s+$/.test(text.slice(Math.max(start,a-12),a))){
        lastStop=a;stopCount=count
      }
      if(count>=240 || a-start>=8000){
        const at=lastStop>start?lastStop:a
        const n=lastStop>start?stopCount:count
        if(n)yield {start,end:at,n}
        start=at;count-=n;lastStop=0
      }
      count++
    }
    if(count)yield {start,end:finish,n:count}
  }
  for(const m of body.matchAll(breaks)){
    yield* split(m.index!)
    offset=m.index!+m[0].length
  }
  yield* split(body.length)
}

// Keep each full paragraph independent. Group neighboring short paragraphs
// only for the primary estimate, retaining their individual review scores.
export function* units(text:string,chapter:Chapter){
  let group:Unit[]=[], mass=0
  function* flush(){
    if(group.length){
      yield {start:group[0].start,end:group[group.length-1].end,detail:false}
      if(group.length>1)for(const p of group)if(p.n>=20)yield {start:p.start,end:p.end,detail:true}
    }
    group=[];mass=0
  }
  for(const block of blocks(text,chapter)){
    if(block.n>=80 || group.length && block.end-group[0].start>10000)yield* flush()
    group.push(block);mass+=block.n
    if(mass>=80)yield* flush()
  }
  yield* flush()
}

export async function scanBook(text:string,context:string,profile:DetectorProfile|null,
  progress:(done:number,total:number,title:string)=>void):Promise<BookReport>{
  const plan=chapters(text)
  if(!plan.length)throw Error('No chapter text found. Include the body of at least one chapter.')
  const sections:BookReport['sections']=[]
  const source=maskSources(context)
  let model='',lastUpdate=0
  for(const [i,part] of plan.entries()){
    const passages:Passage[]=[]
    for(const span of units(text,part)){
      if(performance.now()-lastUpdate>120){
        progress(i,plan.length,part.title)
        lastUpdate=performance.now()
      }
      const raw=text.slice(span.start,span.end)
      if(raw.length>60_000)throw Error('A passage has over 60,000 characters without enough word breaks. Check the source formatting.')
      const input=maskSources(raw).trimEnd()
      const r=await detectQuick(input,source,profile)
      model=r.version
      const n=r.lines.reduce((s,l)=>s+(l.excluded?0:l.words),0)
      const eligible=r.involvement!=null && !span.detail
      const excluded=r.lines.filter(l=>l.excluded).map(({start,end})=>({start,end}))
      passages.push({...span,excluded:excluded.length?excluded:undefined,words:n,signal:eligible || n>=20 && r.engines[0]?.score!=null?r.score:null,
        bands:eligible?{
          balanced:instantMode(r,'balanced').band,strict:instantMode(r,'strict').band,
          conservative:instantMode(r,'conservative').band,
        }:null})
    }
    sections.push({...part,passages})
  }
  if(!model)throw Error('No readable passages found. Try a text document with English prose.')
  return {id:crypto.randomUUID(),model,sections,context:!!context.trim(),profile:!!profile}
}
