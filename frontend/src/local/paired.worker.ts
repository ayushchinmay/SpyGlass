import { DebertaV2Tokenizer, env, LogLevel } from '@huggingface/transformers'
import * as ort from 'onnxruntime-web/webgpu'
import { wasm } from './neuralFiles'
import { paragraphs } from './paragraphs'
import { aggregate, classify, readCurves, registers } from './pairedCore'
import { locationFor, validate, verify, type Job } from './pairedFiles'

// No network even when a tokenizer config names a remote asset.
globalThis.fetch = async () => { throw Error('Unexpected network request') }

async function open(job:Job){
  if(new URL(job.root).origin!==location.origin || !job.scope.startsWith('spyglass-paired:'+job.root+':'))
    throw Error('Unexpected origin')
  const cache=await caches.open(job.scope)
  const load=async(name:string)=>{
    const response=await cache.match(locationFor(job.root,name))
    if(!response) throw Error('Missing file: '+name)
    return response
  }
  const manifest=validate(await (await load('manifest.json')).json())
  const read=async(name:string)=>{
    const data=await (await load(name)).arrayBuffer()
    await verify(data,name==='runtime'?{size:wasm.size,sha256:wasm.sha}:manifest.files[name])
    return data
  }
  const curves=readCurves(JSON.parse(new TextDecoder().decode(await read('calibration.json'))))
  env.useWasmCache=false
  ort.env.wasm.wasmBinary=await read('runtime')
  ort.env.wasm.numThreads=1
  ort.env.wasm.proxy=false
  ort.env.wasm.wasmPaths=undefined
  env.useBrowserCache=env.useCustomCache=env.useFSCache=false
  env.allowRemoteModels=false
  env.allowLocalModels=true
  env.hfToken=null
  env.logLevel=LogLevel.NONE
  env.localModelPath='/offline/'
  env.fetch=async input=>{
    const path=['tokenizer.json','tokenizer_config.json'].find(p=>String(input)==='/offline/paired/'+p)
    return path?new Response(await read(path)):new Response(null,{status:404})
  }
  const tokenizer=await DebertaV2Tokenizer.from_pretrained('paired',{local_files_only:true})
  const provider=!job.wasmOnly && 'gpu' in navigator?'webgpu':'wasm'
  const classifier=await ort.InferenceSession.create(new Uint8Array(await read('model.onnx')),{
    executionProviders:[provider],graphOptimizationLevel:'all',logSeverityLevel:3,
  })
  const encode=(text:string)=>tokenizer.encode(text,{add_special_tokens:false})
  // Reuse unchanged windows within this worker's lifetime, including when
  // only one paragraph changes. Never persist source words or token IDs.
  const recent=new Map<string,number[]>()
  async function processSpan(text:string,parts:string[]){
    const ids=encode(text)
    if(!ids.length) throw Error('No input tokens')
    const starts=[0], windows:number[][]=[]
    while(starts[starts.length-1]+190<ids.length)
      starts.push(Math.min(starts[starts.length-1]+128,ids.length-190))
    for(const start of starts){
      const tokens=[1,...ids.slice(start,start+190),2]
      const input=new BigInt64Array(192)
      input.set(BigInt64Array.from(tokens,BigInt))
      const key=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',input))).join('.')
      const cached=recent.get(key)
      if(cached){ windows.push(cached);continue }
      const mask=new BigInt64Array(192).fill(1n,0,tokens.length)
      const feeds={
        input_ids:new ort.Tensor('int64',input,[1,192]),
        attention_mask:new ort.Tensor('int64',mask,[1,192]),
      }
      const {logits}=await classifier.run(feeds)
      const values=Array.from(logits.data,Number)
      logits.dispose()
      if(values.length!==8 || values.some(v=>!Number.isFinite(v))) throw Error('Invalid head outputs')
      if(recent.size>=64) recent.delete(recent.keys().next().value!)
      recent.set(key,values)
      windows.push(values)
    }
    const lengths=parts.map(t=>t?encode(t).length:0)
    const raw=aggregate(ids.length,starts,windows,lengths)
    return {...raw,windows:windows.length}
  }
  return async ({text,parts}:Job)=>{
    const raw=await processSpan(text,parts)
    const context=raw.logits.slice(5)
    const register=registers[context.indexOf(Math.max(...context))]
    const prediction=classify(raw.logits,curves[register])
    const result={...raw,register,prediction,device:provider==='webgpu'?'WebGPU':'WASM',curves,
      modelHash:manifest.files['model.onnx'].sha256,calibrationHash:manifest.files['calibration.json'].sha256}
    const blocks=manifest.localization==='paragraph-v1'?paragraphs(text):[]
    if(!blocks.length) return result
    // Keep the calibrated whole-document logits unchanged. Only the extent
    // estimate and contextual line evidence use the separate block scans.
    const indices=blocks.map(()=>[] as number[])
    let cursor=0, block=0
    for(let i=0;i<parts.length;i++){
      if(!parts[i]) continue
      const at=text.indexOf(parts[i],cursor)
      if(at<0) continue
      cursor=at+parts[i].length
      while(block+1<blocks.length&&blocks[block+1].start<=at) block++
      indices[block].push(i)
    }
    let extent=0,words=0
    for(let i=0;i<blocks.length;i++){
      const span=await processSpan(blocks[i].text,indices[i].map(j=>parts[j]))
      indices[i].forEach((j,k)=>{ result.lineLogits[j]=span.lineLogits[k] })
      extent+=blocks[i].words/(1+Math.exp(-span.logits[0]))
      words+=blocks[i].words
    }
    prediction.intensity=extent/words
    return {...result,segmentIntensity:extent/words,segments:blocks.length}
  }
}

let run:ReturnType<typeof open>|undefined
let queue=Promise.resolve()
self.onmessage=({data}:MessageEvent<Job>)=>{
  queue=queue.then(async()=>{
    try {
      const infer=await (run??=open(data))
      self.postMessage({id:data.id,result:await infer(data)})
    } catch(e) {
      self.postMessage({id:data.id,error:String(e).slice(0,200)})
    }
  })
}
