import { detectQuick, example, setBase } from './detector'
import { learn } from './learning'
import type { Sample } from './storage'
import { scanBook } from './bookScan'

type Task = {id:number;base:string;op:'analyze'|'learn'|'example'|'book';text:string;context:string;docs:Sample[]}
self.onmessage=async({data}:{data:Task})=>{
  const {id,base,op,text,context,docs}=data
  try{
    setBase(base)
    if(op==='example'){self.postMessage({id,result:await example(text)});return}
    const profile=docs.length?await learn(docs):null
    if(op==='book'){
      const result=await scanBook(text,context,profile?.state??null,(done,total,title)=>
        self.postMessage({progress:{done,total,title}}))
      self.postMessage({result})
      return
    }
    if(op==='learn'){self.postMessage({id,result:profile??await learn([])});return}
    const result=await detectQuick(text,context,profile?.state)
    self.postMessage({id,result})
  }catch(error){self.postMessage({id,error:error instanceof Error?error.message:'Local analysis failed.'})}
}
