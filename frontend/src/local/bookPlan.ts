import type { Band, Span } from '../api'
import type { Mode } from './pairedCore'
import { familyComparison } from './maa'

// Limit the open manuscript, never silently truncate it. Section boundaries
// and reported offsets always refer to the original editor string (UTF-16).
export const BOOK_LIMIT=3_000_000
export const SCAN_LIMIT=60_000
export const sectionLength=18_000
export type Chapter=Span & {title:string; body:number}
export type Passage=Span & {
  words:number; signal:number|null; bands:Record<Mode,Band>|null
  // A short paragraph can be visible inside a grouped passage. It is never
  // an additional vote or another contribution to the document average.
  detail?:boolean; excluded?:Span[]
}
export type BookSection=Chapter & {passages:Passage[]}
export type BookReport={id:string;model:string;sections:BookSection[];context:boolean;profile:boolean}
const heading=/^(?:(?:chapter|part|book|section|act)\s+(?:\d+(?:\.\d+)*|[ivxlcdm]+|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?)|prologue|epilogue|introduction|preface|afterword|appendix(?:\s+[A-Z\d]+)?)(?:[.:\s–—-]*|[ \t]*[.:\-–—][ \t]*.+)$/i
function* headings(text:string){
  for(const line of text.matchAll(/^[^\n]+/gm)){
    if(line[0].length>160)continue
    const s=line[0].trim()
    const md=/^#{1,3}\s+(.+?)\s*#*$/.exec(s)
    const title=md?.[1]??s
    if(!title || /(?:\.{3,}\s*|\s{4,})\d+$/.test(title))continue
    const end=line.index!+line[0].length
    const beginsBlock=!line.index || text.slice(Math.max(0,line.index-2),line.index)==='\n\n'
    const isolated=beginsBlock&&text.slice(end,end+2)==='\n\n'
    const named=/^(?:Chapter|CHAPTER|Book|BOOK|Part|PART|Section|SECTION) (?:\d+|[IVXLCDM]+) [\p{Lu}][^.!?]*$/u.test(title)
    const caps=title.length>=4 && title.length<=90 && /^\p{Lu}[\p{Lu}\p{M} &’'–—,:-]+$/u.test(title)
    const display=isolated && ( /^(?:[IVXLCDM]{1,9}|\d{1,3})\.?$/.test(title) || caps )
    if(beginsBlock && caps && !isolated){
      // Centered print titles can wrap or be followed by an italic subtitle.
      const next=/^\n[ \t]*(\p{Lu}[\p{Lu}\p{M} &’'–—,:-]+|_[^\n]+_|\*[^\n]+\*)[ \t]*(?=\n\n)/u.exec(text.slice(end,end+130))
      if(next){
        yield {start:line.index!,body:end+next[0].length,title:title+' '+next[1].trim().replace(/^[_*]|[_*]$/g,'')}
        continue
      }
    }
    if(md || heading.test(title) || named || display){
      yield {start:line.index!,body:end,title}
    }
  }
}
export function suggestBook(text:string){
  if(text.length>SCAN_LIMIT)return true
  let n=0
  for(const _ of headings(text))if(++n>=2)return true
  return false
}
export function chapters(text:string):Chapter[]{
  if(text.length>BOOK_LIMIT)throw Error('The manuscript exceeds 3,000,000 characters. Split it into volumes.')
  const marks=[...headings(text)]
  const sections:Chapter[]=[]
  function unheaded(start:number,end:number){
    let n=0
    while(start<end){
      let stop=end
      if(end-start>sectionLength*1.25){
        const part=text.slice(start,start+sectionLength)
        let i=part.lastIndexOf('\n\n')
        if(i<sectionLength/2)i=part.lastIndexOf('\n')
        if(i<sectionLength/2)i=part.lastIndexOf('. ')
        if(i<sectionLength/2)i=part.lastIndexOf(' ')
        stop=start+(i<sectionLength/2?sectionLength:i+1)
        if(/[\uDC00-\uDFFF]/.test(text[stop]))stop--
      }
      if(text.slice(start,stop).trim())sections.push({start,body:start,end:stop,
        title:marks.length && !n?'Front matter':'Section '+(n+1)})
      n++;start=stop
    }
  }
  unheaded(0,marks[0]?.start??text.length)
  for(let i=0;i<marks.length;i++){
    const m=marks[i], end=marks[i+1]?.start??text.length
    if(text.slice(m.body,end).trim())sections.push({...m,end})
  }
  return sections
}

export function summarize(items:Passage[],mode:Mode){
  let words=0,weight=0,assessed=0,alerts=0,covered=0,short=0,peak:Passage|undefined
  for(const p of items){
    if(p.signal!==null && (peak?.signal==null || p.signal>peak.signal))peak=p
    if(p.detail)continue
    if(!p.bands || p.signal==null){short+=p.words;continue}
    assessed++;words+=p.words;weight+=p.signal*p.words
    if(isAlert(p,mode)){alerts++;covered+=p.words}
  }
  return {mean:words?weight/words:null,words,short,assessed,alerts,covered,peak}
}
export function isAlert(p:Passage,mode:Mode){
  const b=p.bands?.[mode]
  return !!b && b!=='Inconclusive' && b!=='Human Written'
}
export function canFingerprint(p:Passage,mode:Mode){
  return familyComparison(p.words,p.bands?.[mode]) !== 'off'
}
