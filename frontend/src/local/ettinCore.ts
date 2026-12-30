import { Tokenizer } from '@huggingface/tokenizers'
import * as ort from 'onnxruntime-web/webgpu'

// The pinned Ettin export has two logits, human first. Match the model card's
// 512-token limit and preserve the final separator on truncated inputs.
export async function openEttin(runtime: ArrayBuffer, read: (name:string)=>Promise<ArrayBuffer>) {
  ort.env.wasm.wasmPaths = undefined
  ort.env.wasm.wasmBinary = runtime
  ort.env.wasm.proxy = false
  ort.env.wasm.numThreads = 1
  const json = async (name:string) => JSON.parse(new TextDecoder().decode(await read(name)))
  const tokenizer = new Tokenizer(await json('tokenizer.json'), await json('tokenizer_config.json'))
  const session = await ort.InferenceSession.create(new Uint8Array(await read('model.onnx')), {
    executionProviders: ['wasm'], logSeverityLevel: 3,
  })
  const tensor = (ids:number[]) => new ort.Tensor('int64', BigInt64Array.from(ids, BigInt), [1, ids.length])
  return {
    close: () => session.release(),
    async score(text:string) {
      const tokens = tokenizer.encode(text, {add_special_tokens:true})
      const truncated = tokens.ids.length > 512
      const ids = truncated ? [...tokens.ids.slice(0,511), tokens.ids.at(-1)!] : tokens.ids
      const result = await session.run({
        input_ids: tensor(ids), attention_mask: tensor(tokens.attention_mask.slice(0,512)),
      })
      const logits = result.logits.data
      const human = Number(logits[0]), ai = Number(logits[1])
      if (logits.length !== 2 || !Number.isFinite(human) || !Number.isFinite(ai)) throw Error('Invalid Ettin scores')
      return { score:1/(1+Math.exp(human-ai)), truncated, tokens:ids.length }
    },
  }
}
