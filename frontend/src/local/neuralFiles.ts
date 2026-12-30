// The source card and ONNX conversion both specify MIT. Only the opt-in installer
// reads the four pinned public files. No training data or user content is cached.
export const repository = 'anusreevjn/ai-detector-onnx'
const revision = '405494a4c3b9fdb6ceb49ddffcaa9850ad39190d'
const remote = 'https://huggingface.co/' + repository + '/resolve/' + revision + '/'
export const cacheName = (root: string) => 'spyglass-neural:' + root + ':desklib-405494a4-ort-1311'
export const files = [
  { path: 'tokenizer_config.json', size: 1315, sha: 'e6c4c771911c211618a2d46488dc7e9e499f051773cd4ff4faeca6fe55fdf569' },
  { path: 'tokenizer.json', size: 8656624, sha: '5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964' },
  { path: 'model.onnx.part1', size: 261864925, sha: 'e3f9ac9f9167b032b6287803cd90c51ebad0df0531b627f090c938d40f913f83' },
  { path: 'model.onnx.part2', size: 261864924, sha: '6087e713605b3518d988b6463a5ec6c8b9bb8898831d925ee7b46d2253de6ca7' },
].map(x => ({ ...x, url: remote + x.path }))
export const wasm = { size: 28747738, sha: 'ca319e9539cd0f1e291cf56074760121eaf39650f5dbf84b6e52c07f4b2944ec' }
export const totalBytes = files.reduce((n, f) => n + f.size, wasm.size)

export const ettinScope = (root:string) => 'spyglass-neural:' + root + ':ettin-8b677e1b-ort-1311'
export const ettinFiles = [
  { path:'tokenizer_config.json', size:193, sha:'ae259bc5a759227111e5401566f666b000d430048c6bade7317bb25fcce6204a' },
  { path:'tokenizer.json', size:3579416, sha:'c24b1448c7b6762d0e4bf1c0b7b1e74a360039228f9ecf5a96a5fc789c07f49b' },
  { path:'model.onnx', size:77291480, sha:'d720129864ed3ecb7be5de85acf33d2fd62e5d4f8351de0e4cd1310de03adfe7' },
].map(x=>({...x,url:'https://huggingface.co/Deckard618/textdet/resolve/8b677e1bd3bc6421ae710352cda13ca65502147b/ettin-68m/'+x.path}))
export type Job = { root: string; runtime: string; ettin?:boolean } & ({ action: 'install' } | { action: 'scan'; text: string })
export type Score = { type: 'result'; device: 'WebGPU' | 'WASM'; score: number; used: number; windows: number; truncated?:boolean; tokens?:number }
export type Reply = Score | { type: 'progress'; progress: number; message: string } | { type: 'error'; message: string }
