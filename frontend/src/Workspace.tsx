import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import {
  BookUser, Check, CirclePlus, FileText, FolderClock, History, Import, Plus, RefreshCw,
  RotateCcw, Save, Settings2, SlidersHorizontal, Trash2, Undo2, Upload, UserRound,
} from 'lucide-react'
import {
  ACCEPT, api, dateLabel, decimal, errorText, pct, readFile, signalPct, standalone,
  type Config, type HistoryItem, type Notify, type Profile, type Provider, type SavedDoc, type Status,
} from './api'
import { Busy, Disclosure, Drawer, Empty, IconButton, Setting, Toggle } from './ui'
import { providerLabel } from './Editing'
import { browserAIStatus, prepareBrowserAI } from './local/browserAI'
import { desktop, discover, ports, type Installed } from './local/desktopAI'
import { prepareWebLLM, subscribeWebLLM, unloadWebLLM, webLLMState, webLLMSupported } from './local/webllm'
import { EnhancedSettings } from './EnhancedSettings'

export function HistoryView({ revision, load, notify, hasText, save }: {
  revision: number; load: (doc: SavedDoc) => void; notify: Notify; hasText: boolean; save: () => void
}) {
  const [items, setItems] = useState<HistoryItem[]>([])
  const [busy, setBusy] = useState(true)
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    const c = new AbortController()
    api<{ items: HistoryItem[] }>('history', undefined, c.signal).then(data => setItems(data.items))
      .catch(e => { if (!c.signal.aborted) setError(errorText(e)) }).finally(() => setBusy(false))
    return () => c.abort()
  }, [revision])
  async function remove(item: HistoryItem) {
    if (!confirm('Delete this saved copy of “' + item.title + '” from local history?')) return
    try {
      await api('history/' + item.id, undefined, undefined, 'DELETE')
      setItems(items.filter(i => i.id !== item.id))
    } catch (e) { notify(errorText(e), true) }
  }
  const filtered = items.filter(i => i.title.toLowerCase().includes(query.toLowerCase()))
  return <div>
    <div className="section">
      <div className="section-head"><h3>Local history</h3>
        <button className="text-btn" disabled={!hasText} onClick={save}><Save />Save draft</button>
      </div>
      <p className="small muted">{standalone ? 'Saved copies stay in this browser’s site data.' : 'Saved copies stay on this computer.'} Automatic scan history is optional in Settings.</p>
      {!!items.length && <input className="field mt-3" type="search" aria-label="Search history" placeholder="Search by title"
        value={query} onChange={e => setQuery(e.target.value)} />}
    </div>
    {busy ? <Busy label="Loading history" /> : error ? <p className="notice error">{error}</p> :
      !filtered.length ? <Empty icon={FolderClock} title={items.length ? 'No matching titles' : 'No saved documents'}>
        <p>{items.length ? 'Try another search.' : 'Save a draft or enable scan history to revisit earlier writing.'}</p></Empty>
        : filtered.map(item => <div key={item.id} className="history-item">
          <button onClick={() => api<SavedDoc>('history/' + item.id).then(load).catch(e => notify(errorText(e), true))}>
            {item.band ? <History /> : <FileText />}
            <span className="min-w-0"><b className="block truncate">{item.title}</b>
              <span className="small muted">{dateLabel(item.created_at)} · {item.words} words</span>
              <span className="small accent block">{item.band ? signalPct(item.score) + ' · ' + item.band : 'Draft'}</span>
            </span>
          </button>
          <IconButton label="Delete saved copy" icon={Trash2} onClick={() => remove(item)} />
        </div>)}
  </div>
}

function BrowserStorage({ ready, cleared }: { ready: boolean; cleared: () => void }) {
  const [clearing, setClearing] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  async function clearHistory() {
    if (!confirm('Delete all saved drafts and scans in this browser? Profiles and the open document will stay in place.')) return
    setClearing(true); setMessage(''); setError('')
    try {
      await api('history', undefined, undefined, 'DELETE')
      cleared()
      setMessage('Saved history cleared.')
    } catch (e) { setError(errorText(e)) }
    finally { setClearing(false) }
  }
  return <>
    <p className="cache-state"><b>{ready ? 'Offline ready' : 'Local processing'}</b> · {ready
      ? 'SpyGlass is cached in this browser. Reopen this address to use it offline.'
      : 'Analysis runs in this browser. Stay connected until the offline cache is ready.'}</p>
    <p>Saved history and profile references use this browser’s site data. Other sites on the same origin may be able to access them. Clearing site data also removes the offline cache.</p>
    <p>Delete individual drafts in History. Manage or remove profile samples in Context &amp; learning.</p>
    <button type="button" className="text-btn danger" disabled={clearing} onClick={clearHistory}><Trash2 />Clear saved history</button>
    {message && <div role="status" className="notice success">{message}</div>}
    {error && <div role="alert" className="notice error">{error}</div>}
  </>
}

function BrowserModel() {
  const { status, progress, error } = useSyncExternalStore(subscribeWebLLM, webLLMState)
  const supported = webLLMSupported()
  return <>
    <p><b>Qwen2.5 1.5B Instruct · 4-bit</b><br />Runs in a private WebGPU worker. Allow about 1 GB of storage and 2 GB of graphics memory.</p>
    {!supported ? <p className="notice">WebGPU or persistent cache access is unavailable here. Choose another provider.</p> : <>
      <p>Setup fetches missing files from Hugging Face, its delivery network and GitHub. The browser caches them for offline use. Rewrites and voice references stay on this device.</p>
      {status === 'loading' ? <>
        <div className="browser-progress" role="status">
          <progress max={1} value={progress || undefined} aria-label="WebGPU model preparation" />
          <span>Preparing WebGPU model{progress ? ' · ' + pct(progress) : '…'}</span>
        </div>
        <button className="btn secondary" type="button" onClick={unloadWebLLM}>Cancel setup</button>
      </> : status === 'ready' || status === 'writing' || status === 'unloading' ? <>
        <div className="notice success" role="status">{status === 'ready' ? 'WebGPU model ready.' :
          status === 'writing' ? 'Rewrite in progress.' : 'Unloading model…'} Unloading keeps cached files.</div>
        <button type="button" className="btn secondary" disabled={status === 'unloading'} onClick={unloadWebLLM}>Unload model</button>
      </> : <>
        {error && <p role="alert" className="notice error">{error}</p>}
        <button type="button" className="btn secondary" onClick={prepareWebLLM}>Load or download WebGPU model</button>
      </>}
      <p>Reopen Settings to load the cached model after a reload. Clearing site data removes cached files and saved writing.</p>
    </>}
  </>
}

export function Settings({ config, status, refresh, apply, close, offlineReady, cleared }: {
  config: Config; status?: Status; refresh: () => void; apply: (v: Config) => void; close: () => void
  offlineReady: boolean; cleared: () => void
}) {
  const [draft, setDraft] = useState(config)
  const [help, setHelp] = useState<{ id: string; command: string; message: string }>()
  const [availability, setAvailability] = useState('checking')
  const [installing, setInstalling] = useState(false)
  const [progress, setProgress] = useState(0)
  const [setupError, setSetupError] = useState('')
  useEffect(() => {
    if (!standalone || draft.provider !== 'browser' || installing) return
    let current = true
    browserAIStatus().then(state => { if (current) setAvailability(state) })
      .catch(() => { if (current) setAvailability('unavailable') })
    return () => { current = false }
  }, [draft.provider, installing])
  async function prepare() {
    setInstalling(true); setSetupError(''); setProgress(0)
    try {
      await prepareBrowserAI(value => setProgress(Math.max(0, Math.min(1, value))))
      setAvailability(await browserAIStatus())
    } catch (err) { setSetupError(errorText(err)) }
    finally { setInstalling(false) }
  }
  const [installed, setInstalled] = useState<Installed>(() => ({
    ollama: standalone && config.provider === 'ollama' ? [config.model] : [],
    llamacpp: standalone && config.provider === 'llamacpp' ? [config.model] : [],
  }))
  const [searching, setSearching] = useState(false)
  const [searched, setSearched] = useState(false)
  const search = useRef<AbortController | null>(null)
  const gpu = useSyncExternalStore(subscribeWebLLM, webLLMState)
  const providers: Provider[] = standalone ? ['rules', 'ollama', 'llamacpp', 'webllm', 'browser'] : ['ollama', 'llamacpp', 'rules']
  const local = desktop(draft.provider) ? draft.provider : null
  const waiting = searching || !!(standalone && (
    (draft.provider === 'browser' && (availability !== 'available' || installing)) ||
    (draft.provider === 'webllm' && !['ready','writing'].includes(gpu.status)) ||
    (local && !installed[local].includes(draft.model))
  ))
  useEffect(() => () => {
    search.current?.abort()
    if (webLLMState().status === 'loading') unloadWebLLM()
  }, [])
  function choose(provider: Provider, models = installed) {
    if (!desktop(provider)) {
      setDraft({ ...draft, provider })
      return
    }
    const model = (provider === draft.provider && models[provider].includes(draft.model) ? draft.model : models[provider][0])
      ?? (standalone ? '' : provider === 'ollama' ? 'qwen3.5:4b' : 'local')
    setDraft({ ...draft, provider, model, port: ports[provider] })
  }
  async function searchModels() {
    const c = new AbortController()
    search.current = c
    setSearching(true)
    setSearched(false)
    try {
      const models = await discover(c.signal)
      if (c.signal.aborted) return
      setInstalled(models)
      const next = local && models[local].length ? local : models.ollama.length ? 'ollama' : models.llamacpp.length ? 'llamacpp' : null
      if (next) choose(next, models)
    } catch {
      if (!c.signal.aborted) setInstalled({ ollama: [], llamacpp: [] })
    } finally {
      if (!c.signal.aborted) { setSearching(false); setSearched(true) }
    }
  }
  async function installation(id: string) {
    try {
      const data = await api<{ command: string; message: string }>('models/download', { id })
      setHelp({ id, ...data })
    } catch (err) { setHelp({ id, command: '', message: errorText(err) }) }
  }
  return <Drawer title="Settings" icon={Settings2} close={close}>
    <form onSubmit={e => { e.preventDefault(); if (!waiting) { apply(draft); close() } }}>
      <section className="form-block">
        <h3>Privacy & storage</h3>
        {standalone && <BrowserStorage ready={offlineReady} cleared={cleared} />}
        <Setting title="Save scans automatically" note="Retains document text and results locally. Examples and preview scans are never saved automatically.">
          <Toggle label="Save scans automatically" value={draft.history} change={v => setDraft({ ...draft, history: v })} />
        </Setting>
        {import.meta.env.PROD && <nav aria-label="Licenses" className="license-links">
          <a href="./THIRD_PARTY_NOTICES.txt" target="_blank" rel="noopener noreferrer">Dashboard licenses and font notices</a>
          {standalone && <>
            <a href="./dictionary/NOTICES.txt" target="_blank" rel="noopener noreferrer">Dictionary notices</a>
            <a href="./model/NOTICE.txt" target="_blank" rel="noopener noreferrer">Model attribution</a>
          </>}
        </nav>}
      </section>
      <section className="form-block">
        <h3>Paraphraser</h3>
        <label>Local provider
          <select aria-label="Local provider" value={draft.provider} disabled={installing || searching || gpu.status === 'loading'} onChange={e => choose(e.target.value as Provider)}>
            {providers.map(id => <option key={id} value={id}>{providerLabel[id]}</option>)}
          </select>
        </label>
        {draft.provider === 'rules' && <p>On-device edits to phrasing, sentence structure and rhythm. No model download required.</p>}
        {(local || draft.provider === 'rules') && <>
          <p>Find installed models on this computer. Only Ollama (11434) and llama.cpp (8080) are queried. Discovery sends no document text.</p>
          <button type="button" className="btn secondary" disabled={searching} onClick={searchModels}>
            <RefreshCw className={searching ? 'animate-spin' : ''} />{searching ? 'Checking local servers…' : 'Detect local models'}
          </button>
          {searched && <div className={'notice' + (installed.ollama.length + installed.llamacpp.length ? ' success' : '')} role="status">
            {installed.ollama.length + installed.llamacpp.length ?
              'Ollama · ' + installed.ollama.length + '   /   llama.cpp · ' + installed.llamacpp.length :
              'No compatible local models found. Check your server and browser permissions or select Rules.'}
          </div>}
          {local && <>
            {installed[local].length > 0 && <label>Installed model
              <select aria-label="Installed model" value={draft.model} disabled={searching} onChange={e => setDraft({ ...draft, model: e.target.value, port: ports[local] })}>
                {!installed[local].includes(draft.model) && <option value={draft.model}>Choose a model</option>}
                {installed[local].map(name => <option key={name} value={name}>{name}</option>)}
              </select>
            </label>}
            {standalone ? <p>Use a trusted local server with cloud features disabled. Rewriting sends selected text and active voice excerpts to localhost on port {ports[local]}. The server may log requests. This connection lasts for this tab only.</p> : <>
              <div className="grid grid-cols-[1fr_112px] gap-3">
                <label>Model name<input className="field" required value={draft.model} maxLength={160} disabled={searching}
                  onChange={e => setDraft({ ...draft, model: e.target.value })} /></label>
                <label>Port<input className="field" type="number" min={1024} max={65535} required disabled={searching}
                  value={draft.port || ''} onChange={e => setDraft({ ...draft, port: Number(e.target.value) })} /></label>
              </div>
              <p>Only 127.0.0.1 is supported. Use a trusted model with cloud features disabled. Rewrites can include short excerpts from active voice references.</p>
            </>}
          </>}
        </>}
        {draft.provider === 'webllm' && <BrowserModel />}
        {standalone && draft.provider !== 'webllm' && ['ready','writing'].includes(gpu.status) &&
          <button type="button" className="text-btn" onClick={unloadWebLLM}>Unload WebGPU model</button>}
        {draft.provider === 'browser' && <>
          <p>Browser AI uses a built-in model on this device. Rewrites may include short snippets from active voice references.</p>
          {installing ? <div role="status" className="browser-progress">
            <progress max={1} value={progress || undefined} aria-label="Model preparation" />
            <span>Preparing Browser AI{progress > 0 && ' · ' + pct(progress)}</span>
          </div> : availability === 'available' ? <div className="notice success" role="status">Browser AI is ready on this device.</div>
            : availability === 'downloadable' || availability === 'downloading' ? <>
              <p>The browser may need to download several gigabytes of model files. Use a suitable connection and keep this tab open.</p>
              <button type="button" className="btn secondary" onClick={prepare}>
                {availability === 'downloading' ? 'Check download progress' : 'Download browser model'}
              </button>
            </> : availability === 'checking' ? <Busy label="Checking browser support" /> :
              <div className="notice" role="status">Browser AI is unavailable here. Select Rules for offline phrase edits.</div>}
          {setupError && <div className="notice error" role="alert">{setupError}</div>}
        </>}
      </section>
      {standalone ? <>
        <section className="form-block">
          <h3>Analysis model</h3>
          <p>The statistical detector runs locally with bundled weights. The selected rewrite provider does not affect the scoring model.</p>
          {status?.version && <p>Detector version · {status.version}</p>}
        </section>
        <EnhancedSettings />
      </> : <section className="form-block">
        <div className="section-head"><h3>Analysis models</h3>
          <IconButton label="Refresh models" icon={RefreshCw} onClick={refresh} type="button" /></div>
        <p>Built-in statistical analysis runs by default. Additional engines can take longer. Install models separately during setup.</p>
        {!status && <p className="notice">Local model status unavailable.</p>}
        {status?.models.map(m => <div key={m.id} className="model">
          <div className="flex gap-2 justify-between items-center">
            <strong>{m.name}</strong>
            {m.installed || draft.engines.includes(m.id) ? <Toggle value={draft.engines.includes(m.id)} label={m.name}
              change={v => setDraft({ ...draft, engines: v ? [...draft.engines, m.id] : draft.engines.filter(id => id !== m.id) })} /> :
              <button type="button" className="text-btn" onClick={() => installation(m.id)}>Setup</button>}
          </div>
          <p>{m.description}</p>
          <span className="micro muted">{m.license} · {Math.round(m.size_mb).toLocaleString()} MB · {m.installed ? 'Installed' : 'Unavailable'}</span>
          {help?.id === m.id && <div className="notice">
            <p>{help.message}</p>{help.command && <code>{help.command}</code>}
          </div>}
        </div>)}
      </section>}
      <div className="drawer-foot"><button className="btn primary" disabled={waiting}><Check />Apply settings</button></div>
    </form>
  </Drawer>
}

function ProfileForm({ profile, submit, busy }: {
  profile?: Profile; submit: (v: Partial<Profile>) => void; busy: boolean
}) {
  const [name, setName] = useState(profile?.name ?? '')
  const [notes, setNotes] = useState(profile?.notes ?? '')
  const [terms, setTerms] = useState(profile?.whitelist.join(', ') ?? '')
  const [esl, setEsl] = useState(profile?.esl ?? false)
  return <form className="form-block" onSubmit={e => {
    e.preventDefault()
    submit({ name: name.trim(), notes, esl, whitelist: terms.split(/[,\n]/).map(t => t.trim()).filter(Boolean) })
  }}>
    <label>Profile name<input className="field" required value={name} maxLength={80}
      placeholder="My research writing" onChange={e => setName(e.target.value)} /></label>
    <label>Domain notes<textarea className="field" rows={3} value={notes} maxLength={3000}
      placeholder="Genre, audience, register, expected formatting…" onChange={e => setNotes(e.target.value)} /></label>
    <label>Protected terms<input className="field" value={terms}
      placeholder="Comma-separated words or phrases" onChange={e => setTerms(e.target.value)} /></label>
    <Setting title="English as an additional language" note="Optional context for this profile.">
      <Toggle label="English as an additional language" value={esl} change={setEsl} />
    </Setting>
    <button disabled={busy || !name.trim()} className="btn primary">{profile ? <Save /> : <Plus />}{profile ? 'Save profile changes' : 'Create profile'}</button>
  </form>
}

export function Context({ profiles, profile, context, setContext, choose, update, remove, close, mode }: {
  profiles: Profile[]; profile?: Profile; context: string; setContext: (s: string) => void
  choose: (id: string | null) => void; update: (profile: Profile) => void; remove: (id: string) => void
  close: () => void; mode: 'profiles' | 'context'
}) {
  const [page, setPage] = useState<'profiles' | 'context' | 'audit'>(mode)
  const [creating, setCreating] = useState(false)
  const [label, setLabel] = useState('human')
  const [sample, setSample] = useState('')
  const [tag, setTag] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const id = profile?.id
  const url = 'profiles/' + id
  const p = creating ? undefined : profile
  async function run(action: () => Promise<unknown>, msg?: string) {
    setBusy(true); setError(''); setMessage('')
    try { await action(); if (msg) setMessage(msg) }
    catch (err) { setError(errorText(err)) }
    finally { setBusy(false) }
  }
  function changeProfile(nextId: string | null) {
    setMessage(''); setError(''); setCreating(false); setSample(''); setTag(''); choose(nextId)
    if (!nextId) setPage('profiles')
  }
  function profileForm(data: Partial<Profile>) {
    run(async () => {
      const updated = await api<Profile>(p ? url : 'profiles', data, undefined, p ? 'PATCH' : 'POST')
      update(updated); setCreating(false); choose(updated.id)
    }, p ? 'Profile updated.' : 'Profile created and selected.')
  }
  function learning(action: 'reset' | 'rollback') {
    if (!confirm(action === 'reset' ? 'Clear feedback and references for this profile?' : 'Revert the last learning change?')) return
    run(async () => update(await api<Profile>(url + '/' + action, {})), action === 'reset' ? 'Learning reset.' : 'Last change reverted.')
  }
  return <Drawer title="Context & learning" icon={BookUser} close={close}>
    <div className="drawer-tabs">
      {([['profiles', 'Profiles'], ['context', 'Scan context'], ['audit', 'Learning']] as const).map(([key, name]) =>
        <button key={key} aria-pressed={page === key} disabled={busy || (key === 'audit' && !p)}
          onClick={() => { setPage(key); setMessage(''); setError('') }}>{name}</button>)}
    </div>
    {message && <div className="notice success" role="status">{message}</div>}
    {error && <div className="notice error" role="alert">{error}</div>}
    {page === 'context' ? <section className="form-block">
      <h3>Source material</h3>
      <p>Provide the prompt, prior draft, quotations or boilerplate to help identify exact matches. This context applies to the current document only.</p>
      <textarea aria-label="Scan context text" className="field" rows={10} maxLength={60000}
        placeholder="Paste assignment instructions or reference passages…" value={context} onChange={e => setContext(e.target.value)} />
      <div className="flex gap-2">
        <button className="btn primary" onClick={close}><Check />Done</button>
        <button className="btn secondary" onClick={() => setContext('')}>Clear context</button>
      </div>
      <p>Analyze again after changing context.</p>
    </section> : <>
      <div className="form-block">
        <div className="flex gap-2 items-end">
          <label className="flex-1 min-w-0">Active profile
            <select disabled={busy} value={creating ? '__new' : id ?? ''} onChange={e => changeProfile(e.target.value || null)}>
              <option value="">No profile</option>
              {creating && <option value="__new" disabled>New profile</option>}
              {profiles.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}
            </select>
          </label>
          <button className="btn secondary" disabled={busy} onClick={() => {
            setCreating(true); setPage('profiles'); setMessage(''); setError(''); setSample(''); setTag('')
          }}><CirclePlus />New</button>
        </div>
        <p>Use verified samples from one author or writing domain. {standalone
          ? 'Profiles stay in this browser’s site data and may be accessible to other pages on the same origin.'
          : 'Profiles are stored locally in plaintext.'}</p>
      </div>
      {page === 'profiles' ? <>
        {p ? <>
          <div className="form-block">
            <div className="section-head"><h3>Reference samples</h3><span className="small muted">{p.count} verified</span></div>
            <label>Known authorship
              <select value={label} onChange={e => setLabel(e.target.value)}>
                <option value="human">Human</option><option value="ai">AI-generated</option>
              </select>
            </label>
            <textarea className="field" aria-label="Reference sample" rows={5} maxLength={60000}
              placeholder="Paste one known writing sample…" value={sample} onChange={e => setSample(e.target.value)} />
            <input className="field" value={tag} aria-label="Sample tag" maxLength={80} placeholder="Source or tool (optional)" onChange={e => setTag(e.target.value)} />
            <div className="flex flex-wrap items-center gap-3">
              <button className="btn primary" disabled={busy || !sample.trim()} onClick={() => run(async () => {
                update(await api<Profile>(url + '/samples', { text: sample, label, tag })); setSample(''); setTag('')
              }, 'Reference saved. Analyze again to use your changes.')}><Import />Add sample</button>
              <label className="btn secondary upload"><Upload />Import file<input aria-label="Import reference file" hidden type="file"
                disabled={busy} accept={ACCEPT} onChange={e => {
                  const file = e.target.files?.[0]; e.target.value = ''
                  if (file) run(async () => setSample((await readFile(file)).text))
                }} /></label>
            </div>
          </div>
          <Disclosure title="Edit profile" icon={UserRound}>
            <ProfileForm key={id} profile={p} submit={profileForm} busy={busy} />
          </Disclosure>
          <section className="form-block">
            <button className="text-btn danger" disabled={busy} onClick={() => {
              if (confirm('Delete “' + p.name + '” and its profile learning?')) run(async () => {
                await api(url, undefined, undefined, 'DELETE'); remove(p.id); changeProfile(null)
              }, 'Profile deleted.')
            }}><Trash2 />Delete profile</button>
          </section>
        </> : <ProfileForm submit={profileForm} busy={busy} />}
      </> : p && <>
        <section className="form-block">
          <div className="section-head"><h3>Calibration health</h3><span className="eyebrow">Tier {p.tier} · v{p.version}</span></div>
          <p>{p.human} human · {p.assisted} assisted · {p.ai} AI</p>
          <p>Reference matching starts with one human sample. Profile calibration requires at least 10 verified documents and validation checks.</p>
          <div className="flex flex-wrap gap-2">
            <button className="btn secondary" disabled={busy} onClick={() => learning('rollback')}><Undo2 />Roll back</button>
            <button className="btn secondary danger" disabled={busy} onClick={() => learning('reset')}><RotateCcw />Reset profile learning</button>
          </div>
        </section>
        <section className="form-block">
          <h3>Learning audit log</h3>
          {!p.audit.length && <p>No learning changes yet.</p>}
          {p.audit.map((a, i) => <div key={i} className="audit">
            <strong>v{a.version} · {a.action}</strong>
            <p>{a.count} {a.count === 1 ? 'sample' : 'samples'} · {dateLabel(a.created_at)}</p>
            <p>Brier {decimal(a.brier_before, 3)} → {decimal(a.brier_after, 3)} · False positives {pct(a.fpr_before, 1)} → {pct(a.fpr_after, 1)}</p>
          </div>)}
          <p>Missing metrics appear as a dash. Lower values are better.</p>
        </section>
        {!standalone && <section className="form-block">
          <h3>Profile adapter</h3>
          <p>Requires 500 verified documents and independent holdout checks. Training never starts automatically.</p>
          <button className="btn secondary" disabled={busy || p.count < 500} onClick={() => run(async () => {
            setMessage((await api<{ message: string }>(url + '/adapter', {})).message)
            update(await api<Profile>(url))
          })}><SlidersHorizontal />Train profile adapter</button>
        </section>}
      </>}
    </>}
    {page !== 'context' && <div className="drawer-foot"><button className="btn primary" disabled={busy} onClick={close}><Check />Done</button></div>}
  </Drawer>
}
