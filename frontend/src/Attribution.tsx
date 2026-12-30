import { useEffect, useRef, useState } from 'react'
import { Download, Network, Trash2, Upload } from 'lucide-react'
import { pct, standalone, type Report, type Band } from './api'
import { Disclosure } from './ui'
import { maskSources } from './local/noise'
import { features, personalBand } from './local/personal'
import { usePersonal } from './PersonalFeedback'
import { attribute, decodeAttribution, maxAttributionBytes } from './local/maa'

const published = standalone && import.meta.env.VITE_PUBLISH_MAA === 'true'
const site = new URL('.', document.baseURI)
const asset = new URL('optional-models/maa.bin', site)
const cacheId = 'spyglass-attribution:' + site.href + ':maa1'
const card = 'https://huggingface.co/datasets/ming9999/maabench'

export function FamilyAnalysis({ band, count, text, expanded=false }: {
  band:Band; count:number; text:string; expanded?:boolean
}) {
  const [selected, setSelected] = useState(false)
  const [consent, setConsent] = useState(false)
  const [available, setAvailable] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<ReturnType<typeof attribute>>()
  const picker = useRef<HTMLInputElement>(null)
  const eligible = count >= 100 && ['Moderately AI-Assisted', 'AI-Generated'].includes(band)
  const storage = globalThis.isSecureContext && !!globalThis.caches && !!crypto.subtle
  useEffect(() => {
    if (!storage) return
    let live = true
    caches.match(asset.href, { cacheName: cacheId }).then(entry => { if (live) setAvailable(!!entry) })
      .catch(() => { if (live) setError('Model storage is unavailable in this browser.') })
    return () => { live = false }
  }, [storage])

  async function compare(file?: File) {
    if (!consent || !eligible || busy || !storage) return
    setError('')
    setBusy(true)
    try {
      const cache = await caches.open(cacheId)
      let data: ArrayBuffer
      if (file) {
        if (file.size > maxAttributionBytes) throw Error('Choose the 2.63 MB maa.bin model file.')
        data = await file.arrayBuffer()
      } else {
        let response = await cache.match(asset.href)
        if (!response && published) {
          response = await fetch(asset, { mode: 'same-origin', redirect: 'error', credentials: 'omit', referrerPolicy: 'no-referrer' })
        }
        if (!response?.ok) throw Error('The optional model is unavailable here. Import a local maa.bin file.')
        data = await response.arrayBuffer()
      }
      const model = await decodeAttribution(data)
      if (file || !available) await cache.put(asset.href, new Response(data))
      setAvailable(true)
      setResult(attribute(maskSources(text), model))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not compare these model families.')
    } finally { setBusy(false) }
  }

  async function remove() {
    try {
      await caches.delete(cacheId)
      setAvailable(false)
      setResult(undefined)
      setConsent(false)
      setError('')
    } catch { setError('Could not remove the cached model from this browser.') }
  }

  return <Disclosure title="Model family comparison" icon={Network} expanded={expanded}>
    {expanded && <p><strong>{available?'MAA1 saved on this device':published?'Optional model · 2.63 MB download':'Optional model · Import maa.bin'}</strong><br/>{count.toLocaleString()} original words · {band}</p>}
    {!eligible ? <p>{count < 100 ? 'At least 100 original words are needed.' :
      'There is insufficient evidence for a family comparison.'} This tool runs only on moderate assistance or AI-generated alerts.</p> :
      !storage ? <p>Open SpyGlass in a secure browser with offline storage to compare families.</p> : <>
        <p>Compare patterns with GPT, Claude, Gemini, Mistral and Llama. A different model, human writing or mixed edits can resemble any of them.</p>
        {band === 'Moderately AI-Assisted' && <p className="notice">This text may be edited. The comparison model was trained on complete model outputs. A match here is especially uncertain.</p>}
        <label className="grid gap-2">Comparison model
          <select className="max-w-full min-w-0" value={selected ? 'maa1' : 'off'} disabled={busy} onChange={e => {
            setSelected(e.target.value === 'maa1'); setConsent(false); setResult(undefined); setError('')
          }}>
            <option value="off">Off</option>
            <option value="maa1">SpyGlass MAA1 · Non-Commercial Research</option>
          </select>
        </label>
        {selected && <>
        <strong>Non-Commercial Research</strong>
        <p>Experimental classifier trained on <a href={card} rel="noreferrer" target="_blank" className="accent">MAABench</a> by Ko et al.
          {' '}It uses word and character patterns and runs separately from the verdict.</p>
        <p><a className="accent" target="_blank" rel="noreferrer" href={published ? './optional-models/MODEL_LICENSE.txt' : 'https://creativecommons.org/licenses/by-nc/4.0/'}>CC BY-NC 4.0</a>
          {' '}· The optional 2.63 MB model stays in this browser. Your writing stays on this device.</p>
        {!result && <>
          <label className="flex gap-2 items-start">
            <input type="checkbox" checked={consent} disabled={busy} onChange={e => setConsent(e.target.checked)} />
            <span>I will use this model for noncommercial purposes under these terms.</span>
          </label>
          <div className="flex flex-wrap gap-2">
            {(published || available) && <button className="btn secondary" type="button" disabled={!consent || busy}
              onClick={() => compare()}>{!available && <Download />}{busy ? 'Comparing…' : available ? 'Compare families' : 'Download & compare'}</button>}
            {!available && <>
              <button className="btn secondary" type="button" disabled={!consent || busy} onClick={() => picker.current?.click()}>
                <Upload />Import maa.bin &amp; compare
              </button>
              <input ref={picker} hidden type="file" accept=".bin" onChange={e => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) void compare(file)
              }} />
            </>}
          </div>
          {!published && !available && <p>Get maa.bin from the <a className="accent" target="_blank" rel="noreferrer" href="https://github.com/ayushchinmay/SpyGlass/releases/tag/v2.2.0">research release</a> or train it locally.</p>}
        </>}
        {result && <div className="grid gap-2" role="status">
          <strong>{result.accepted ? 'Closest family pattern · ' + result.ranked[0].family : 'No clear family match'}</strong>
          {result.accepted ? <>
            <p>Relative scores among five families only. A score near 100% can still be wrong. People and other models are outside this comparison.</p>
            {result.ranked.map(row => <div className="rank" key={row.family}>
              <span>{row.family}</span><div><i style={{ width: pct(row.score, 1) }} /></div><b>{pct(row.score, 1)}</b>
            </div>)}
            <p>Lead over the next candidate · {(100 * result.margin).toFixed(1)} percentage points.</p>
          </> : <p>The leading family lacked sufficient support or separation from the next candidate.</p>}
          <p>On new topics and versions together, this model gave a match to 28% of samples and got 82% of those matches right. It cannot prove authorship.</p>
        </div>}
        </>}
      </>}
    {available && <button className="text-btn danger" type="button" disabled={busy} onClick={remove}><Trash2 />Remove family model</button>}
    {error && <p role="alert" className="notice error">{error}</p>}
  </Disclosure>
}

export function Attribution({report,expanded=false}:{report:Report;expanded?:boolean}){
  const adjusted=usePersonal(features(report))
  const band=personalBand(report,adjusted.signal)
  const lines=report.lines.filter(l=>!l.excluded)
  return <FamilyAnalysis key={report.id+band} band={band} expanded={expanded}
    count={lines.reduce((n,l)=>n+l.words,0)} text={lines.map(l=>l.text).join('\n')}/>
}
