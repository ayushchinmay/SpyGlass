import { useEffect, useMemo, useRef, useState } from 'react'
import { Fingerprint, HardDrive, Trash2, Upload } from 'lucide-react'
import { pct, standalone, type Report, type Band } from './api'
import { features, personalBand } from './local/personal'
import { usePersonal } from './PersonalFeedback'
import { attribute, decodeAttribution, familyComparison, familyInput, maxAttributionBytes, minFamilyWords, minMatchWords } from './local/maa'

const published = standalone && import.meta.env.VITE_PUBLISH_MAA === 'true'
const site = new URL('.', document.baseURI)
const asset = new URL('optional-models/maa.bin', site)
const cacheId = 'spyglass-attribution:' + site.href + ':maa1'
const card = 'https://huggingface.co/datasets/ming9999/maabench'
const terms = standalone && import.meta.env.PROD ? './optional-models/MODEL_LICENSE.txt' : 'https://creativecommons.org/licenses/by-nc/4.0/'
const fileURL = 'https://github.com/ayushchinmay/SpyGlass/releases/download/v2.2.0/maa.bin'
type Model = Awaited<ReturnType<typeof decodeAttribution>>
const nameOf = (family:string) => family === 'GPT' ? 'OpenAI (GPT)' : family
// Each family in the pinned MAABench training split has just one reference version.
const reference: Record<string,string> = {
  GPT: 'GPT‑5', Claude: 'Claude Opus 4.6', Gemini: 'Gemini 2.5 Flash',
  Mistral: 'Mistral Small 24B Instruct 2501', Llama: 'Llama 3 70B Instruct',
}
const share = (v:number) => v < .001 ? '<0.1%' : v > .999 ? '>99.9%' : pct(v, 1)

function Scores({ result, edited }: { result:NonNullable<ReturnType<typeof attribute>>; edited:boolean }) {
  const short = !result.halves.length
  return <div className="family-scores" role="status" aria-label="AI family style scores">
    <div className="family-title">
      <strong>{result.mode !== 'full' ? 'Style scores only' : result.accepted ? 'Closest style · ' + nameOf(result.ranked[0].family) : 'No clear family match'}</strong>
      <span>Experimental</span>
    </div>
    <p>{result.reason ?? 'Both halves resemble the ' + reference[result.ranked[0].family] + ' reference. Other versions can look very different.'}</p>
    <div className="family-chart">
      {result.ranked.map(row => <div className="rank" key={row.family}>
        <span>{nameOf(row.family)}</span>
        <div aria-hidden="true"><i style={{ width: pct(row.score, 4) }} /></div>
        <b>{share(row.score)}</b>
      </div>)}
    </div>
    <p>These five scores share 100% of the comparison. They measure relative style similarity. They cannot tell you who wrote the text or how much each AI wrote.</p>
    <details className="family-import family-reference">
      <summary>{short ? 'Reference models and limitations' : 'Compare passage halves and model versions'}</summary>
      {short ? <p>Reference versions include {Object.values(reference).join(', ')}.</p> : <>
        <p>SpyGlass splits the text at the middle word and scores each half separately. {result.mode === 'light'
          ? 'With a light alert, even agreement between halves cannot support a family match.'
          : 'A match requires the same family to reach 90% in both halves and pass the whole-text checks.'}</p>
        <table aria-label="Style scores by passage half">
          <thead><tr><th scope="col">Reference version</th><th scope="col">First half</th><th scope="col">Second half</th></tr></thead>
          <tbody>{result.ranked.map(row => <tr key={row.family}>
            <th scope="row">{reference[row.family]}</th>
            {result.halves.map((half,i) => <td key={i}>{share(half.find(x => x.i === row.i)!.score)}</td>)}
          </tr>)}</tbody>
        </table>
      </>}
      <p>MAA1 learned from one version per family. On 904 known GPT‑3.5 passages from GRADTEX, it suggested a different family 188 times and found no clear match 716 times. It never correctly named GPT in that test.</p>
    </details>
    {edited && <p className="notice">Edits make this comparison less reliable. The classifier learned from complete AI drafts.</p>}
  </div>
}

export function FamilyAnalysis({ band, count, text }: { band:Band; count:number; text:string }) {
  const [model, setModel] = useState<Model>()
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  const mode = familyComparison(count, band)
  const eligible = mode !== 'off'
  const storage = globalThis.isSecureContext && !!globalThis.caches && !!crypto.subtle
  const result = useMemo(() => eligible && model ? attribute(text, model, {count, band}) : null, [eligible, model, text, count, band])

  // Only the open Fingerprint tab mounts this component. Reuse an explicit opt-in
  // locally. A cache miss must never issue a network request on its own.
  useEffect(() => {
    let live = true
    async function restore() {
      if (!storage) return
      try {
        const entry = await caches.match(asset.href, { cacheName: cacheId })
        if (!live || !entry) return
        setSaved(true)
        if (eligible) {
          const restored = await decodeAttribution(await entry.arrayBuffer())
          if (live) setModel(restored)
        }
      } catch {
        if (live) setError('Could not read the saved classifier. Remove it and enable it again, or import a copy.')
      }
    }
    restore().finally(() => { if (live) setBusy(false) })
    return () => { live = false }
  }, [storage, eligible])

  async function enable(file?: File) {
    if (!eligible || busy || !storage || (!file && !published)) return
    setError('')
    setBusy(true)
    try {
      let data: ArrayBuffer
      if (file) {
        if (file.size > maxAttributionBytes) throw Error('Choose the 2.63 MB maa.bin classifier file.')
        data = await file.arrayBuffer()
      } else {
        const response = await fetch(asset, { mode: 'same-origin', redirect: 'error', credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store' })
        if (!response.ok) throw Error('The classifier is unavailable. Try again later or import a local copy.')
        data = await response.arrayBuffer()
      }
      const verified = await decodeAttribution(data)
      setModel(verified)
      try {
        const cache = await caches.open(cacheId)
        await cache.put(asset.href, new Response(data))
        setSaved(true)
      } catch { setError('Scores are ready, but this browser could not save the classifier for offline reuse.') }
    } catch (err) {
      setError(err instanceof TypeError && !file ? 'Connect once to enable comparison, or import the offline file below.'
        : err instanceof Error ? err.message : 'Could not compare model families.')
    } finally { setBusy(false) }
  }

  async function remove() {
    setBusy(true)
    try {
      await caches.delete(cacheId)
      setSaved(false)
      setModel(undefined)
      setError('')
    } catch { setError('Could not remove the cached classifier from this browser.') }
    finally { setBusy(false) }
  }

  const importButton = <button className="btn secondary" type="button" disabled={busy} onClick={() => picker.current?.click()}>
    <Upload />Import maa.bin &amp; compare
  </button>

  return <section className="section family" aria-label="Model family comparison">
    <p>{count.toLocaleString()} original words · {band}</p>
    {!eligible ? <p>{count < minFamilyWords ? `Add ${minFamilyWords - count} more original word${count === minFamilyWords - 1 ? '' : 's'} to reach ${minFamilyWords} and analyze again.` :
      'No comparison for this verdict. The classifier would still assign scores to human writing.'} Scores require a light assistance, moderate assistance or AI-generated alert.</p> :
      !storage ? <p>Open SpyGlass in a secure browser with offline storage to compare families.</p> :
      result ? <Scores result={result} edited={band === 'Moderately AI-Assisted'}/> :
      model ? <p>Fewer than {minFamilyWords} words remain after exclusions. Check your sources and analyze again.</p> :
      busy ? <p role="status">Preparing the comparison…</p> : <>
        <div className="family-setup">
          <strong>See five style scores</strong>
          {mode === 'light' && <p>Light assistance gives style scores only. It does not support naming a family.</p>}
          {mode === 'short' && <p>This short sample can show scores only. A family match needs at least {minMatchWords} original words.</p>}
          <p>SpyGlass compares word and character patterns on this device. Your text stays private. A style match cannot prove which AI was used.</p>
          <p><HardDrive/>{published ? 'The site saves a 2.63 MB classifier in this browser once. No app or file to install. It works offline afterward.' :
            'This offline copy needs the separate '} {!published && <><a className="accent" href={fileURL} rel="noreferrer" target="_blank">2.63 MB classifier file</a>. Import it once to reuse it offline.</>}</p>
          <p>By enabling or importing MAA1, you agree to use it only for noncommercial purposes under <a className="accent" target="_blank" rel="noreferrer" href={terms}>CC BY-NC 4.0</a>.</p>
          {published ? <button className="btn primary" type="button" onClick={() => enable()}><Fingerprint/>Enable &amp; show scores</button> : importButton}
        </div>
        {published && <details className="family-import" open={!!error}>
          <summary>Already have the offline file?</summary>{importButton}
        </details>}
        <input ref={picker} hidden type="file" accept=".bin" onChange={e => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (file) void enable(file)
        }} />
      </>}
    {error && <p role="alert" className="notice error">{error}</p>}
    {(eligible || saved) && <footer>
      <p>MAA1 · Non-Commercial Research{saved && ' · Saved in this browser'}</p>
      <p>Trained on <a href={card} rel="noreferrer" target="_blank" className="accent">MAABench</a> by Ko et al. · <a className="accent" target="_blank" rel="noreferrer" href={terms}>CC BY-NC 4.0</a></p>
      {saved && <button className="text-btn danger" type="button" disabled={busy} onClick={remove}><Trash2 />Remove family model</button>}
    </footer>}
  </section>
}

export function Attribution({report,text}:{report:Report;text:string}){
  const adjusted=usePersonal(features(report))
  const band=personalBand(report,adjusted.signal)
  const lines=report.lines.filter(l=>!l.excluded)
  return <FamilyAnalysis key={report.id+band} band={band}
    count={lines.reduce((n,l)=>n+l.words,0)} text={familyInput(text,report.lines.filter(l=>l.excluded))}/>
}
