import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, Download, ExternalLink, Laptop, RefreshCw, ShieldCheck, X } from 'lucide-react'
import { defaultConfig, type Config } from './api'
import { listDesktopModels, ports, verifyDesktop, type Desktop } from './local/desktopAI'
import { choices, pullModel, type Download as Model, type Progress } from './local/setupModel'
import './offlineSetup.css'

type Selection = Pick<Config,'provider'|'port'|'model'>
type Installed = Selection & {provider:Desktop}
const providerName = {ollama:'Ollama', llamacpp:'llama.cpp'}
const choice = (provider:Desktop,model:string): Installed=>({provider,model,port:ports[provider]})

export default function OfflineSetup({finish}:{finish:(choice?:Selection)=>void}) {
  const dialog=useRef<HTMLDialogElement>(null)
  const task=useRef<AbortController|null>(null)
  const [step,show]=useState<'welcome'|'models'|'ready'>('welcome')
  const [installed,models]=useState<Installed[]>([])
  const [available,setAvailable]=useState(false)
  const [selected,select]=useState<Model>(choices[1])
  const [ready,setReady]=useState<Installed>()
  const [progress,report]=useState<Progress>()
  const [error,warn]=useState('')
  useEffect(()=>{
    const el=dialog.current!
    el.showModal()
    return ()=>{task.current?.abort();el.close()}
  },[])
  useEffect(()=>{
    dialog.current?.querySelector('h2')?.focus()
    dialog.current?.scrollTo(0,0)
  },[step])
  const close=(value?:Selection)=>{task.current?.abort();finish(value)}
  function cancel(){
    task.current?.abort()
    task.current=null
    report(undefined)
    warn('Setup stopped. Ollama may keep partial files. Check again to see installed models.')
  }
  async function run(message:string, action:(signal:AbortSignal)=>Promise<void>, failure:string){
    if(task.current) return
    const current=task.current=new AbortController()
    warn('')
    report({message})
    try { await action(current.signal) }
    catch { if (!current.signal.aborted) warn(failure) }
    finally { if(task.current===current){ task.current=null;report(undefined) } }
  }
  function find(){
    show('models')
    void run('Checking this computer…', async signal=>{
      const [ollama,cpp]=await Promise.all([
        listDesktopModels('ollama',signal).catch(()=>null),
        listDesktopModels('llamacpp',signal).catch(()=>[]),
      ])
      signal.throwIfAborted()
      setAvailable(ollama!==null)
      models([...(ollama??[]).map(m=>choice('ollama',m)),...cpp.map(m=>choice('llamacpp',m))])
    },'Could not check this computer. Start Ollama and try again.')
  }
  async function verify(item:Installed,signal:AbortSignal){
    report({message:'Checking that the model is on this computer…'})
    await verifyDesktop(item,item.provider,signal)
    signal.throwIfAborted()
    setReady(item)
    show('ready')
  }
  function download(){
    void run('Contacting Ollama…', async signal=>{
      await pullModel(selected,signal,p=>{ if(!signal.aborted) report(p) })
      signal.throwIfAborted()
      await verify(choice('ollama',selected.id),signal)
    },'The model could not be downloaded or verified. Check your internet connection, disk space and Ollama, then choose Check again. You can also use the built-in tools.')
  }
  const missing=choices.filter(c=>!installed.some(m=>m.provider==='ollama' && m.model===c.id))
  useEffect(()=>{
    if(missing.length&&!missing.includes(selected))select(missing[0])
  },[installed,selected])
  return <dialog className="download-tour" aria-labelledby="tour-heading" ref={dialog}
    onCancel={e=>{e.preventDefault();progress?cancel():close()}}>
    <header><span><ShieldCheck size={17}/> SpyGlass · Offline setup</span>
      <button className="icon-btn" aria-label="Close setup" disabled={!!progress} onClick={()=>close()}><X size={18}/></button>
    </header>
    {step==='welcome' ? <>
      <h2 id="tour-heading" tabIndex={-1}>How would you like to write?</h2>
      <p>Every option includes text analysis, book reports and the thesaurus. A writing model only changes how you rewrite text.</p>
      <button className="tour-choice" onClick={()=>close({provider:'rules',model:defaultConfig.model,port:defaultConfig.port})}>
        <Check/><span><b>Use built-in tools</b>Start now with basic edits. Works offline without any downloads.</span><ArrowRight/>
      </button>
      <button className="tour-choice" onClick={find}>
        <Laptop/><span><b>Set up a writing model</b>Find models on this computer or choose a download. Nothing installs automatically.</span><ArrowRight/>
      </button>
      <small>Change your mind anytime in Settings → Open setup tour.</small>
    </> : step==='ready' && ready ? <>
      <h2 id="tour-heading" tabIndex={-1}>Your model is connected</h2>
      <p><b>{providerName[ready.provider]}</b> confirmed that <b>{ready.model}</b> is installed. No writing was sent during setup.</p>
      <p>Keep {providerName[ready.provider]} open. Select a sentence and try <b>Paraphrase</b> or <b>Humanize</b>. That text and any active writing profile samples go to the selected service on this computer.</p>
      <small>Model access lasts for this tab. After reopening, select your installed model again in Settings. You won’t need to download it twice.</small>
      <button className="btn primary" onClick={()=>close(ready)}>Use this model <ArrowRight size={16}/></button>
    </> : <>
      <h2 id="tour-heading" tabIndex={-1}>Choose a writing model</h2>
      {progress ? <div className="tour-progress" role="status">
        <b>{progress.message}</b>
        <progress max={1} value={progress.fraction} aria-label="Setup progress"/>
        {progress.fraction!=null && <small>{Math.floor(progress.fraction*100)}% of this file</small>}
        <button className="btn secondary" onClick={cancel}>Cancel setup</button>
      </div> : <>
        {error && <p className="notice error" role="alert">{error}</p>}
        {!!installed.length && <section>
          <h3>Already on this computer</h3>
          {installed.map(m=><button className="tour-choice" key={m.provider+'/'+m.model}
            onClick={()=>void run('Checking model…',s=>verify(m,s),'Could not verify that model. Choose a local text model and check that its app is still running.')}>
            <Laptop/><span><b>{m.model}</b>{providerName[m.provider]} · Use existing model</span><ArrowRight/>
          </button>)}
        </section>}
        {!available ? <section>
          <h3>{installed.length?'Want more choices?':'Install or open Ollama'}</h3>
          <p>Ollama is a free app that runs models on your computer. We couldn’t reach it yet.</p>
          <ol><li>Install Ollama if needed, then open it.</li><li>Return here and choose <b>Check again</b>. Allow local network access if prompted.</li></ol>
          <a href="https://ollama.com/download" className="btn secondary" target="_blank" rel="noreferrer">Get Ollama <ExternalLink size={15}/></a>
          <small>Already using llama.cpp? Start it with one local model on port 8080, then check again.</small>
        </section> : missing.length>0 && <section>
          <h3>Download with Ollama</h3>
          <p>Choose one model. You’ll need internet for the download and extra disk space. The model stays in Ollama for offline use.</p>
          <fieldset><legend className="sr-only">Model download size</legend>
            {missing.map(m=><label key={m.id}>
              <input type="radio" name="model-size" checked={m.id===selected.id} onChange={()=>select(m)}/>
              <span><b>{m.label} · {m.size}</b>{m.hint}</span>
            </label>)}
          </fieldset>
          <small>Review the <a href={'https://ollama.com/library/'+selected.id} target="_blank" rel="noreferrer">{selected.id} model and terms</a>. Download sizes are approximate.</small>
          <button className="btn primary" disabled={!missing.includes(selected)} onClick={download}><Download size={16}/>Download {selected.size}</button>
        </section>}
        <footer><button className="text-btn" onClick={find}><RefreshCw size={14}/> Check again</button>
          <button className="text-btn" onClick={()=>close({provider:'rules',model:defaultConfig.model,port:defaultConfig.port})}>Use built-in tools</button>
        </footer>
      </>}
    </>}
  </dialog>
}
