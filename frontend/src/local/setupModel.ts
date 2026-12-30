// Loaded only by the download build. Setup never receives an editor value.
export const choices = [
  { id: 'qwen2.5:1.5b', label: 'Small', size: '986 MB', hint: 'Try short rewrites with less disk space.' },
  { id: 'qwen2.5:7b', label: 'Standard', size: '4.7 GB', hint: 'A starting point for everyday edits.' },
  { id: 'qwen2.5:14b', label: 'Large', size: '9 GB', hint: 'Needs more memory and may run slowly.' },
] as const
export type Download = typeof choices[number]
export type Progress = { message: string; fraction?: number }

export async function pullModel(model: Download, signal: AbortSignal, update: (p:Progress)=>void) {
  if (!choices.some(c=>c.id===model.id)) throw Error('Choose a listed model.')
  const res = await fetch('http://localhost:11434/api/pull', {
    method:'POST', credentials:'omit', redirect:'error', cache:'no-store', referrerPolicy:'no-referrer',
    headers:{'Content-Type':'application/json'}, signal,
    body:JSON.stringify({model:model.id,stream:true}),
  })
  if (!res.ok || !res.body) throw Error('Ollama could not start the download.')
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  function read(line:string) {
    if (!line.trim()) return false
    const event=JSON.parse(line)
    if (event.error) throw Error('Ollama could not finish the download.')
    if (event.status==='success') return true
    const {total,completed}=event
    if (Number.isFinite(total) && total>0 && Number.isFinite(completed)) {
      update({message:'Downloading model files',fraction:Math.max(0,Math.min(completed/total,1))})
    } else {
      update({message:/verif|writ|remov/.test(event.status) ? 'Checking the download' : 'Getting model files'})
    }
    return false
  }
  try {
    while (true) {
      const {value,done}=await reader.read()
      signal.throwIfAborted()
      buffer+=value??''
      const lines=buffer.split('\n')
      buffer=done ? '' : lines.pop()!
      if (buffer.length>65536) throw Error('Invalid Ollama response.')
      for (const line of lines) if (read(line)) return
      if (done) throw Error('Download interrupted.')
    }
  } finally { await reader.cancel().catch(()=>{}) }
}
