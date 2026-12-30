import { useEffect, useRef, useSyncExternalStore } from 'react'
import { Download, Trash2, FolderOpen, Server } from 'lucide-react'
import { Toggle } from './ui'
import {desklib, ettin} from './local/neural'
import { repository } from './local/neuralFiles'
import { checkPaired, enablePaired, getPaired, installPaired, removePaired, subscribePaired } from './local/paired'
import './detectors.css'
import { useSensitivity, modes, modeName, setSensitivity } from './local/sensitivity'
import type { Mode } from './local/pairedCore'

export function Sensitivity({compact=false}:{compact?:boolean}){
  const value=useSensitivity()
  if(compact) return <label className="sensitivity-compact">Sensitivity
    <select aria-label="Sensitivity mode" value={value} onChange={e=>setSensitivity(e.target.value as Mode)}>
      {modes.map(key=><option key={key} value={key}>{modeName[key]}</option>)}
    </select>
  </label>
  return <section className="form-block"><h3>Sensitivity mode</h3>
    <div className="sensitivity-modes" role="group" aria-label="Sensitivity mode">
      {modes.map(key=><button key={key} type="button" aria-pressed={value===key}
        onClick={()=>setSensitivity(key)}>{modeName[key]}</button>)}
    </div>
    <p>{value==='strict'?'Formerly Quick Strict. Flags weaker signals and can mislabel human writing.':
      value==='balanced'?'Default. Fewer false alerts than Aggressive. Can miss generated text and subtle edits.':
      'Requires the strongest evidence. More AI edits may go undetected.'}
      {' '}Use results for review only. They cannot prove who wrote a passage.</p>
  </section>
}

export function EnhancedSettings() {
  const p = useSyncExternalStore(subscribePaired, getPaired)
  const files = useRef<HTMLInputElement>(null)
  useEffect(() => { void checkPaired() }, [])
  return <>
    <Sensitivity />
    <section className="form-block model-picker">
      <h3 id="analysis-model">Analysis model</h3>
      <p>Choose the detector for your next scan. Existing results stay with the model that produced them.</p>
      <div className="model-options" role="radiogroup" aria-labelledby="analysis-model">
        <label className="detector-choice">
          <input type="radio" name="detector" value="instant" checked={!p.enabled}
            disabled={p.busy} onChange={() => enablePaired(false)} />
          <span><strong>Instant Offline</strong>
            <small>SG-2.3 Statistical · 6.69 MB · Included</small>
          </span>
        </label>
        <label className="detector-choice">
          <input type="radio" name="detector" value="paired" checked={p.enabled}
            disabled={!p.ready || !p.supported || p.busy} onChange={() => enablePaired(true)} />
          <span><strong>Enhanced Neural</strong>
            <small>SG-3.0 Paired-Edit ONNX · {p.ready ? 'Cached here' : 'Local import'}</small>
          </span>
        </label>
      </div>
      <div className="paired-import">
        <p><b>Non-Commercial Research · CC BY-NC 4.0</b></p>
        <p>{p.ready ? 'Neural is enabled by default after import. Change the writing register in Overview. Human answers can be falsely flagged.' :
          'The 119 MB model adds writing registers. Setup also needs the tokenizer and runtime. This research model had more false alerts on human answers. Import only a trusted export.'}</p>
        {!p.supported ? <div className="notice">A secure browser with offline storage is required.</div>
          : p.busy ? <div className="browser-progress" role="status">
              <progress aria-label="Preparing paired-edit model" /><span>{p.message || 'Preparing model…'}</span>
            </div> : <>
            <details>
              <summary>Which files do I need?</summary>
              <p>Select all five files together from one SG-3.0 export. Include model.onnx, tokenizer.json, tokenizer_config.json, calibration.json and manifest.json. Use a trusted source. The manifest checks file integrity, but cannot prove who created it. First setup needs a connection to this site or your local server for the runtime.</p>
            </details>
            <input type="file" ref={files} multiple accept=".onnx,.json" hidden aria-label="SG-3.0 model files"
              onChange={e => {
                const selected = Array.from(e.currentTarget.files ?? [])
                e.currentTarget.value = ''
                if (selected.length) void installPaired(selected)
              }} />
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className="btn secondary" onClick={() => files.current?.click()}>
                <FolderOpen />{p.ready ? 'Replace files' : 'Import SG-3.0 files'}
              </button>
              {p.ready && <button type="button" className="text-btn danger" onClick={() => void removePaired()}>
                <Trash2 />Remove SG-3.0
              </button>}
            </div>
            {p.message && !p.error && <p role="status">{p.message}</p>}
          </>}
        {p.error && <div role="alert" className="notice error">{p.error}</div>}
      </div>
    </section>
    <SecondOpinion compact />
    <SecondOpinion />
    <section className="form-block">
      <h3 className="flex gap-2 items-center"><Server size={17} />Local Research Server</h3>
      <p>Binoculars runs in the separate Python edition with two local language models. Enable it there to compare how predictable a passage looks to each model. Ollama can handle rewrites in either edition.</p>
    </section>
  </>
}

function SecondOpinion({compact=false}:{compact?:boolean}) {
  const { cancelNeural, checkNeural, enableNeural, getNeural, installNeural, removeNeural, subscribeNeural } = compact ? ettin : desklib
  const s = useSyncExternalStore(subscribeNeural, getNeural)
  useEffect(() => { void checkNeural() }, [checkNeural])
  return <section className="form-block">
    <div className="section-head">
      <h3>{compact ? 'Check inconclusive scans' : 'Independent Second Opinion'}</h3>
      <Toggle label={compact?'Ettin conditional review':'Desklib second opinion'} value={s.enabled} change={enableNeural}
        disabled={!s.supported || s.busy || (!s.ready && !s.enabled)} />
    </div>
    {compact ? <>
      <p>Run Ettin 68M only when a manual Instant Offline scan in Balanced mode is inconclusive. Requires 80 original English words. No desktop app or account needed.</p>
      <p className="notice">Experimental. In testing, 31 of 75 inconclusive human passages scored at least 50% on Ettin. It can also miss edits. It never changes the verdict or highlights.</p>
      <p><a className="accent" href="https://huggingface.co/Deckard618/textdet" target="_blank" rel="noreferrer">Ettin 68M</a> · MIT · WebAssembly · First 512 tokens</p>
    </> : <>
    <p>Add Desklib to the engine breakdown for English scans of 80+ words. This experimental score leaves the verdict and highlights unchanged.</p>
    <p className="notice">High false alert risk. At a 50% cutoff the original FP32 model flagged 70 of 120 human prompt responses. The browser conversion can also make confident mistakes.</p>
    <p><a className="accent" href={'https://huggingface.co/' + repository} target="_blank" rel="noreferrer">Desklib DeBERTa</a> · MIT · INT8 weights, FP32 activations · WebGPU or WASM</p>
    </>}
    {!s.supported ? <p className="notice">A secure browser with offline storage is required.</p> :
      s.busy ? <div className="browser-progress" role="status">
        <progress aria-label="Neural detector download" max={1} value={s.progress || undefined} />
        <span>{s.message} · {Math.round(s.progress * 100)}%</span>
        <button className="text-btn" type="button" onClick={cancelNeural}>Cancel</button>
      </div> : <>
        {!s.ready ? <p>Download about {compact ? '110' : '562'} MB from Hugging Face and this site once. Your writing stays in this browser. Allow extra memory for inference. A scan may take a minute. Installation enables this opinion for future manual scans.</p> :
          <p>Saved in this browser. Changes apply immediately. Memory is released after each scan.</p>}
        {s.message && <p role="status">{s.message}</p>}
        {s.scanning ? <button type="button" className="text-btn" onClick={cancelNeural}>Cancel neural analysis</button> :
          <div className="flex flex-wrap gap-3 items-center">
            <button type="button" className="btn secondary" onClick={installNeural}>
              <Download />{s.ready ? 'Verify & enable' : compact ? 'Download & enable Ettin' : 'Download & enable'}
            </button>
            {s.partial && <button type="button" className="text-btn danger" onClick={removeNeural}>
              <Trash2 />Remove {compact?'Ettin':'Desklib'}
            </button>}
          </div>}
      </>}
    {s.error && <div role="alert" className="notice error">{s.error}</div>}
  </section>
}
