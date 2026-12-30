import type { BookReport } from './bookPlan'
import { standalone } from '../api'

export async function analyzeBook(text:string,context:string,profile:string|null,signal:AbortSignal,
  progress:(message:string)=>void):Promise<BookReport>{
  const docs=profile && standalone ? await (await import('./router')).bookReferences(profile,text) : []
  signal.throwIfAborted()
  // A dedicated worker makes Stop immediate even inside a long chapter.
  const worker=new Worker(new URL('./scan.worker.ts',import.meta.url),{type:'module',name:'SpyGlass book'})
  let abort=()=>{}
  try{
    return await new Promise<BookReport>((resolve,reject)=>{
      abort=()=>reject(signal.reason)
      signal.addEventListener('abort',abort,{once:true})
      worker.onerror=()=>reject(Error('The book analyzer stopped. Retry with a smaller volume.'))
      worker.onmessage=({data})=>{
        if(data.error)reject(Error(data.error))
        else if(data.progress){
          const {done,total,title}=data.progress
          progress('Section '+(done+1)+' of '+total+' · '+title)
        }else resolve(data.result)
      }
      worker.postMessage({op:'book',base:new URL('.',document.baseURI).href,text,context,docs})
    })
  }finally{
    signal.removeEventListener('abort',abort)
    worker.terminate()
  }
}
