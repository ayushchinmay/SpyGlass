import { version } from './pairedCore'
export const paths = ['model.onnx','tokenizer.json','tokenizer_config.json','calibration.json'] as const
export const names = ['manifest.json', ...paths]
export const locationFor = (root:string,name:string)=>new URL('paired-local/'+name,root).href
export type Manifest = { version:string; localization?:'paragraph-v1'; files:Record<string,{size:number;sha256:string}> }
export function validate(m:Manifest){
  if(m.version!==version || (m.localization!==undefined && m.localization!=='paragraph-v1') || !paths.every(name=>{
    const row=m.files?.[name]
    return row && /^[0-9a-f]{64}$/.test(row.sha256) && Number.isSafeInteger(row.size) &&
      row.size>0 && row.size<=(name==='model.onnx'?150_000_000:16_000_000)
  })) throw Error('Expected a SpyGlass 3 research manifest with sizes and SHA-256 digests.')
  return m
}
export async function verify(data:ArrayBuffer,expected:{size:number;sha256:string}){
  if(data.byteLength!==expected.size) throw Error('File size mismatch')
  const bytes=await crypto.subtle.digest('SHA-256',data)
  if(Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('')!==expected.sha256)
    throw Error('File checksum mismatch')
}
export type Job = { id:number; root:string; scope:string; text:string; parts:string[]; wasmOnly?:boolean }
