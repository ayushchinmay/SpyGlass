import { diffWordsWithSpace } from 'diff'
import type { Line } from '../api'
import { maskSources } from './noise'

const usable = (l:Line) => !l.excluded && l.words > 0
const count = (lines: Line[]) => lines.reduce((n,l) => n + l.words,0)
const mean = (lines: Line[]) => lines.reduce((s,l)=>s+l.words*l.score,0)/count(lines)

type Region = { start:number; end:number; strength:number }
function distinct<T extends Region>(regions:T[]) {
  const kept:T[] = []
  for (const r of regions.sort((a,b)=>b.strength-a.strength || a.start-b.start)) {
    if (kept.every(k=>r.start>k.end || r.end<k.start)) kept.push(r)
    if (kept.length===3) break
  }
  return kept
}

// Compare only adjacent, scored sentences. Never step over excluded context.
function neighbor(lines:Line[], from:number, direction:1|-1, limit:number) {
  const result:Line[]=[]
  for (let i=from; lines[i] && usable(lines[i]) && result.length<limit; i+=direction) {
    result.push(lines[i])
    if(result.length>=3 && count(result)>=100) break
  }
  return direction===1 ? result : result.reverse()
}

export function localPeaks(lines:Line[]) {
  const found:(Region & {score:number; nearby:number; focus:number})[]=[]
  for(let start=0;start<lines.length;start++){
    const left=neighbor(lines,start-1,-1,5)
    for(let end=start;end<start+3 && end<lines.length && usable(lines[end]);end++){
      const part=lines.slice(start,end+1)
      if(count(part)<10) continue
      const surrounding=left.concat(neighbor(lines,end+1,1,5))
      if(count(surrounding)<35) continue
      const score=mean(part), nearby=mean(surrounding)
      if(score<.55 || score-nearby<.20) continue
      const focus=part.reduce((best,l)=>l.score>best.score?l:best).index
      found.push({start,end,score,nearby,focus,strength:score-nearby})
    }
  }
  return distinct(found)
}

const common = new Set('a an the and or but so if when while with at by to for from in into of on as that this it its we they you i our he she my their your his her is was were have has had be are'.split(' '))
function style(lines:Line[]) {
  const words=count(lines)
  let jump=0
  const usage=new Map<string,number>()
  lines.forEach((line,i)=>{
    if(i)jump+=Math.abs(line.words-lines[i-1].words)
    for(const w of maskSources(line.text).toLowerCase().match(/\p{L}+/gu)??[]) {
      if(common.has(w))usage.set(w,(usage.get(w)??0)+1)
    }
  })
  return {length:words/lines.length, rhythm:jump/(lines.length-1), usage, words}
}

export function styleBreaks(lines: Line[]) {
  type Section = {length:number; rhythm:number; rate:number}
  const found:(Region & {boundary:number; left:Section; right:Section; word:string})[]=[]
  let comparisons=0
  for(let i=1;i<lines.length;i++){
    const before=neighbor(lines,i-1,-1,5),after=neighbor(lines,i,1,5)
    if(before.length<3||after.length<3||count(before)<40||count(after)<40)continue
    comparisons++
    const a=style(before), b=style(after)
    const rate=(s:ReturnType<typeof style>,w:string)=>100*(s.usage.get(w)??0)/s.words
    let word='', difference=0
    for(const w of new Set([...a.usage.keys(),...b.usage.keys()])){
      const change=Math.abs(rate(a,w)-rate(b,w))
      if(change>difference){word=w;difference=change}
    }
    // Require two independent descriptions of the shift. This ranks areas
    // for reading only and has no path back into any detector or rating.
    const ratios=[Math.abs(a.length-b.length)/8,Math.abs(a.rhythm-b.rhythm)/7,difference/5]
    if(ratios.filter(v=>v>=1).length<2)continue
    const section=(s:typeof a)=>({length:s.length,rhythm:s.rhythm,rate:rate(s,word)})
    found.push({start:i-before.length,end:i+after.length-1,boundary:i,
      left:section(a),right:section(b),word,strength:ratios.reduce((sum,v)=>sum+Math.min(v,2),0)})
  }
  return {shifts:distinct(found),comparisons}
}

const wordCount=(s:string)=>s.match(/[\p{L}\p{N}]+(?:['’\-][\p{L}\p{N}]+)*/gu)?.length??0
export function draftChanges(original:string, current:string, lines:Line[]) {
  const changes=diffWordsWithSpace(original,current,{timeout:100,maxEditLength:3500})
  if(!changes) return null
  let added=0, removed=0, cursor=0, start=0
  const touched=new Set<number>()
  for(const part of changes){
    const end=cursor+(part.removed?0:part.value.length)
    if(part.added) added+=wordCount(part.value)
    if(part.removed) removed+=wordCount(part.value)
    if(part.added || part.removed){
      while(start<lines.length && lines[start].end<=cursor)start++
      // A deleted whole sentence has no span in the new text. Only map
      // additions and deletions inside an existing sentence to its review.
      for(let i=start;i<lines.length && lines[i].start<end;i++){
        if(!lines[i].excluded) touched.add(i)
      }
    }
    cursor=end
  }
  return {changes,added,removed,touched:[...touched]}
}
