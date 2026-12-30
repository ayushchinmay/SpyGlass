import type { Style } from '../api'
import type { RewriteMessages } from './rewriteLLM'

type ChromeSession = {
  promptStreaming?: (input: string, options: {signal: AbortSignal}) => ReadableStream<string>
  rewriteStreaming?: (input: string, options: {signal: AbortSignal; context: string}) => ReadableStream<string>
  destroy: () => void
}
type ChromeModel = {
  availability: (options?: object) => Promise<string>
  create: (options?: object) => Promise<ChromeSession>
}
type Monitor = { addEventListener(name: 'downloadprogress',fn:(e:{loaded:number})=>void):void }
const host = globalThis as typeof globalThis & {LanguageModel?:ChromeModel; Rewriter?:ChromeModel}
const promptOptions = {expectedInputs:[{type:'text',languages:['en']}], expectedOutputs:[{type:'text',languages:['en']}]}
async function engine() {
  for(const model of [host.LanguageModel,host.Rewriter]){
    if(!model) continue
    const options=model===host.LanguageModel ? promptOptions : {outputLanguage:'en'}
    try{
      const state=await model.availability(options)
      if(['available','downloadable','downloading'].includes(state)) return {model,options,state}
    }catch{ /* Some browsers expose a disabled API. */ }
  }
}
export async function browserAIStatus():Promise<string>{
  return (await engine())?.state ?? 'unavailable'
}
export async function prepareBrowserAI(progress:(n:number)=>void):Promise<void>{
  const info=await engine()
  if(!info) throw Error('An on-device English model is unavailable in this browser.')
  const session=await info.model.create({...info.options, monitor(m:Monitor){
    m.addEventListener('downloadprogress',e=>progress(Math.max(0,Math.min(1,e.loaded))))
  }})
  session.destroy()
  progress(1)
}

export async function browserRewrite(input:string,style:Style,messages:RewriteMessages,profile:object,
  signal:AbortSignal,emit:(token:string)=>void) {
  const info=await engine()
  if(info?.state!=='available') throw Error('Prepare the local model in Settings or select Rules.')
  const prompt=info.model===host.LanguageModel
  const system=messages[0].content
  const options=prompt?{initialPrompts:[messages[0]]}:{
    sharedContext:system,tone:style==='conversational'?'more-casual':['academic','technical'].includes(style)?'more-formal':'as-is',
    length:style==='concise'?'shorter':'as-is',format:'plain-text'}
  const session=await info.model.create({...info.options,...options,signal})
  try {
    const stream=prompt?session.promptStreaming!(messages[1].content,{signal}):
      session.rewriteStreaming!(input,{context:JSON.stringify(profile),signal})
    const reader=stream.getReader()
    for(;;){
      const {value,done}=await reader.read()
      if(done) break
      if(value) emit(value)
    }
  }finally{session.destroy()}
}
