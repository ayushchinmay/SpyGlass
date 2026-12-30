import { useEffect, useSyncExternalStore } from 'react'
import { Download, Trash2 } from 'lucide-react'
import { Toggle } from './ui'
import { cancelNeural, checkNeural, enableNeural, getNeural, installNeural, removeNeural, subscribeNeural } from './local/neural'
import { repository } from './local/neuralFiles'

export function EnhancedSettings() {
  const s = useSyncExternalStore(subscribeNeural, getNeural)
  useEffect(() => { void checkNeural() }, [])
  return <section className="form-block">
    <div className="section-head">
      <h3>Enhanced Neural Detector</h3>
      <Toggle label="Enhanced Neural Detector" value={s.enabled} change={enableNeural}
        disabled={!s.supported || s.busy || (!s.ready && !s.enabled)} />
    </div>
    <p>Show a second opinion in the engine breakdown for English scans of 80+ words. This experimental score leaves the verdict and highlights unchanged.</p>
    <p className="notice">High false alert risk. At a 50% cutoff the original FP32 model flagged 70 of 120 human prompt responses. The browser conversion can also make confident mistakes.</p>
    <p><a className="accent" href={'https://huggingface.co/' + repository} target="_blank" rel="noreferrer">Desklib DeBERTa</a> · MIT · INT8 weights, FP32 activations · WebGPU or WASM</p>
    {!s.supported ? <p className="notice">A secure browser with offline storage is required.</p> :
      s.busy ? <div className="browser-progress" role="status">
        <progress aria-label="Neural detector download" max={1} value={s.progress || undefined} />
        <span>{s.message} · {Math.round(s.progress * 100)}%</span>
        <button className="text-btn" type="button" onClick={cancelNeural}>Cancel</button>
      </div> : <>
        {!s.ready ? <p>Download about 562 MB from Hugging Face and this site once. Your writing stays in this browser. Allow extra memory for inference. A scan may take a minute. Installation enables the detector immediately.</p> :
          <p>Saved in this browser. Changes apply immediately. Memory is released after each scan.</p>}
        {s.message && <p role="status">{s.message}</p>}
        {s.scanning ? <button type="button" className="text-btn" onClick={cancelNeural}>Cancel neural analysis</button> :
          <div className="flex flex-wrap gap-3 items-center">
            <button type="button" className="btn secondary" onClick={installNeural}>
              <Download />{s.ready ? 'Verify & enable' : 'Download & enable'}
            </button>
            {s.partial && <button type="button" className="text-btn danger" onClick={removeNeural}>
              <Trash2 />Remove neural files
            </button>}
          </div>}
      </>}
    {s.error && <div role="alert" className="notice error">{s.error}</div>}
  </section>
}
