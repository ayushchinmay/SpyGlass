// The source card and ONNX conversion both specify MIT. Only the opt-in installer
// reads the four pinned public files. No training data or user content is cached.
export const repository = 'onnx-community/tmr-ai-text-detector-ONNX'
const revision = 'b9aa251e5bcda7e429fcc936767d921435945b60'
const remote = 'https://huggingface.co/' + repository + '/resolve/' + revision + '/'
export const cacheName = (root: string) => 'spyglass-neural:' + root + ':tmr-b9aa251e-ort-1311'
export const files = [
  { path: 'config.json', size: 866, sha: 'd9d45b537b9cf386a0ce958f8b2f840b0529ed846e45c4e26bc53a62dcb06f1f' },
  { path: 'tokenizer_config.json', size: 1354, sha: '288b4077af1ffb3beead6d96fccfc93beb2df9b689cbb038c4eb329165efc43a' },
  { path: 'tokenizer.json', size: 3558741, sha: '1f33749d010b4d63908e5c174c341622cb45039dd73a139dcd95bd74cc7e304b' },
  { path: 'onnx/model_quantized.onnx', size: 125855418, sha: 'a1ff8a917090467375ceaf47667459e431217d5691df463c57b7194624f3ff79' },
].map(x => ({ ...x, url: remote + x.path }))
export const wasm = { size: 28747738, sha: 'ca319e9539cd0f1e291cf56074760121eaf39650f5dbf84b6e52c07f4b2944ec' }
export const totalBytes = files.reduce((n, f) => n + f.size, wasm.size)

export type Job = { root: string; runtime: string } & ({ action: 'install' } | { action: 'scan'; text: string })
export type Score = { type: 'result'; device: 'WebGPU' | 'WASM'; score: number; used: number; windows: number }
export type Reply = Score | { type: 'progress'; progress: number; message: string } | { type: 'error'; message: string }
