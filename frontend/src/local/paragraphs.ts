// Preserve explicit paragraph boundaries. Merge short neighbors so headings
// and single sentences are never counted as independent long-form evidence.
export function paragraphs(text:string){
  const output:{text:string;start:number;words:number}[]=[]
  const breaks=[...text.matchAll(/\n\s*\n/g)].map(x=>x.index!+x[0].length)
  if(!breaks.length) return []
  let start=0
  for(const end of [...breaks,text.length]){
    const segment=text.slice(start,end).trim()
    const words=segment?segment.split(/\s+/).length:0
    if(words>=65){
      output.push({text:segment,start,words})
      start=end
    }
  }
  if(output.length<2) return []
  const last=output[output.length-1]
  last.text=text.slice(last.start).trim()
  last.words=last.text.split(/\s+/).length
  return output
}
