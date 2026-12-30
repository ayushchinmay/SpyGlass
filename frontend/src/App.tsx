import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlignLeft, BookOpen, ChartNoAxesCombined, ChevronDown, CircleAlert, Fingerprint, History, Moon, ScanLine,
  Settings2, ShieldCheck, Sparkles, Sun, TextCursorInput, UserRound, WandSparkles,
} from 'lucide-react'
import { Caution } from './PersonalFeedback'
import { Attribution } from './Attribution'
import { BookAnalysis, type Location } from './BookAnalysis'
import { BOOK_LIMIT, suggestBook, type BookReport } from './local/bookPlan'
import { analyzeBook } from './local/bookClient'
import { Guide } from './Guide'
import { Research } from './Research'
import './research.css'
import { checkPaired } from './local/paired'
import { useSensitivity } from './local/sensitivity'
import { instantMode, recalibrate } from './local/pairedCore'
import { Sensitivity } from './EnhancedSettings'
import { Editor, type Selection } from './Editor'
import { Feedback, LineInspector, Overview } from './Analysis'
import { Humanize, Paraphrase } from './Editing'
import { Context, HistoryView, Settings } from './Workspace'
import { Busy, Empty, IconButton, Toast } from './ui'
import {
  api, defaultConfig, errorText, LIMIT, normal, pct, readFile, remember, savedSetting, splice, standalone, stream,
  type Config, type Doc, type Engine, type Notify, type Options, type Panel, type Profile,
  type Report, type SavedDoc, type Span, type Status, type Suggestion,
} from './api'

const example: Doc = {
  title: 'The pocket park on Cedar Street',
  example: true,
  text: 'I counted six people in the park this morning, seven if you include the man who came through on a bicycle. He stopped just long enough to shake a pebble out of his shoe. Three years ago this was a parking lot for the laundromat. I used to leave my car where the pear tree is now.\n\n'
    + 'Didn’t care for the tree much at first, I must admit. A wasp stung me on my thumb the day after the first pear fell. Now there’s a nest about six feet up and I can’t quite make out what sort of bird’s in it, but it has a patch of white under its wing.\n\n'
    + 'The city put up a sign by the gate last week. Here’s what it says.\n\n'
    + 'Small urban parks play a pivotal role in fostering a sense of community. By providing accessible green spaces, they encourage physical activity, promote social connections, and enhance the quality of life for residents. Moreover, these spaces offer a welcome respite from the demands of everyday life.\n\n'
    + 'What I like best is the bench. It faces the bus stop, so you can sit in the shade and still see the number 14 turn the corner. The first bench faced the other way. Somebody had to tell the city about the bus.\n\n'
    + 'Last week a girl in a yellow raincoat planted three sunflower seeds by the fence. I checked on my way home yesterday. Two have come up.',
}
const blank: Doc = { title: 'Untitled document', text: '' }
const tabs = [
  ['overview', 'Overview', ChartNoAxesCombined], ['lines', 'Lines', AlignLeft],
  ['fingerprint', 'Fingerprint', Fingerprint],
  ['humanize', 'Humanize', Sparkles], ['paraphrase', 'Paraphrase', WandSparkles], ['history', 'History', History],
] as const
const initialOptions: Options = { contractions: false, casual: false, relaxed: false, region: 'keep' }
const OfflineSetup = import.meta.env.MODE === 'download' ? lazy(() => import('./OfflineSetup')) : null

function loadPreferences() {
  const settings = savedSetting('config', defaultConfig)
  // Desktop connections require an explicit choice in each tab.
  if (standalone) return {
    ...defaultConfig,
    provider: 'rules' as const,
    history: settings?.history === true, engines: [],
  }
  return ['rules', 'ollama', 'llamacpp'].includes(settings?.provider) ? settings : defaultConfig
}

function cacheReady() {
  try { return standalone && Boolean(navigator.serviceWorker?.controller) }
  catch { return false }
}

export default function App() {
  const [guide, showGuide] = useState(() => location.hash === '#guide')
  const [research, showResearch] = useState(() => location.hash === '#results')
  useEffect(() => {
    const sync = () => showGuide(location.hash === '#guide')
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  function openGuide() {
    window.history.pushState({ fromSpyGlass: true }, '', '#guide')
    showGuide(true)
  }
  function closeGuide() {
    if (window.history.state?.fromSpyGlass) window.history.back()
    else {
      window.history.replaceState(null, '', location.pathname + location.search)
      showGuide(false)
    }
  }
  const [dark, setDark] = useState(() => savedSetting('dark', false))
  const [config, setConfig] = useState<Config>(loadPreferences)
  const [tour, setTour] = useState(() => !!OfflineSetup && !location.hash && !savedSetting('downloadTour', false))
  const [offlineReady, setOfflineReady] = useState(cacheReady)
  const [options, setOptions] = useState<Options>(() => savedSetting('options', initialOptions))
  const [status, setStatus] = useState<Status>()
  const [profiles, setProfiles] = useState<Profile[]>([])
  const [profileId, setProfileId] = useState<string | null>(null)
  const profile = profiles.find(p => p.id === profileId)
  const [drawer, setDrawer] = useState<'settings' | 'profiles' | 'context' | null>(null)
  const [panel, setPanel] = useState<Panel>('overview')
  const [doc, setDoc] = useState<Doc>(example)
  const [dirty, setDirty] = useState(false)
  const [context, setContext] = useState('')
  const [report, setReport] = useState<Report | null>(null)
  const [book,setBook]=useState<BookReport|null>(null)
  const [place,setPlace]=useState<Location|null>(null)
  const autoBook=useMemo(()=>suggestBook(doc.text),[doc.text])
  const mode=useSensitivity()
  useEffect(()=>{
    if(standalone && report?.sensitivity && report.sensitivity!==mode){
      setReport(report.paired?recalibrate(report,report.paired.choice,mode):instantMode(report,mode))
    }
  },[mode,report])
  const [active, setActive] = useState<number | null>(null)
  const [preview, setPreview] = useState<Span | null>(null)
  const [selection, setSelection] = useState<Selection | null>(null)
  const [scanning, setScanning] = useState(false)
  const [progress, setProgress] = useState('')
  const [engines, setEngines] = useState<Engine[]>([])
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [toast, setToast] = useState<{ message: string; error?: boolean } | null>(null)
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const [checking, setChecking] = useState(false)
  const [checkError, setCheckError] = useState('')
  const editor = useRef<HTMLTextAreaElement>(null)
  const inspector = useRef<HTMLDivElement>(null)
  const controller = useRef<AbortController | null>(null)
  const undoStack = useRef<Doc[]>([])
  const redoStack = useRef<Doc[]>([])
  const latest = useRef(doc)
  latest.current = doc
  const lastInput = useRef(0)
  const notify: Notify = (message, error = false) => setToast({ message, error })
  const settings = () => setDrawer('settings')
  const openProfiles = () => setDrawer('profiles')

  function loadStatus() {
    api<Status>('models/status').then(setStatus).catch(() => setStatus(undefined))
  }
  function updateProfile(value: Profile) {
    setProfiles(prev => [...prev.filter(v => v.id !== value.id), value])
  }
  function cancel() {
    controller.current?.abort(); setScanning(false)
  }
  function clearAnalysis() {
    setBook(null);setPlace(null)
    cancel(); setReport(null); setActive(null); setPreview(null); setSelection(null); setError('')
  }
  function changeProfile(id: string | null) {
    if (id !== profileId) { clearAnalysis(); setProfileId(id) }
  }
  function changeConfig(next: Config) {
    if (next.engines.join() !== config.engines.join()) clearAnalysis()
    setConfig(next); remember('config', next)
  }
  function changePanel(key: Panel) {
    if (key !== 'lines') setActive(null)
    if (key === 'lines' && !book) setActive(v => v ?? 0)
    if (key !== 'humanize') setPreview(null)
    if (selection?.show) setSelection({ ...selection, show: false })
    setPanel(key)
    inspector.current?.scrollTo(0, 0)
  }
  async function analyze(value = doc, manual = true, withoutContext = false, split=suggestBook(value.text)) {
    if (!value.text.trim() || value.text.length>BOOK_LIMIT || (split && !manual)) return
    cancel()
    const c = new AbortController()
    controller.current = c
    const save = !value.example && manual && config.history
    setScanning(true); setError(''); setProgress('Reading document'); setEngines([])
    if (manual) changePanel(panel==='fingerprint'?'fingerprint':'overview')
    try {
      if(split){
        const result=await analyzeBook(value.text,context,profileId,c.signal,setProgress)
        c.signal.throwIfAborted()
        setReport(null);setBook(result);setPlace(null)
        if(save && standalone){
          try{
            await api('history',{title:value.title,text:value.text,profile_id:profileId,book:result},c.signal)
            setRevision(n=>n+1)
            if(latest.current===value)setDirty(false)
          }catch{if(!c.signal.aborted)notify('Book analyzed. Browser storage could not save this report. Export it before leaving.',true)}
        }
        return
      }
      await stream('analyze/stream', {
        text: value.text, title: value.title || blank.title, save,
        ...(standalone ? { enhance: manual } : {}),
        engines: value.example && !manual ? [] : config.engines, profile_id: profileId, context: withoutContext ? '' : context,
      }, c.signal, ev => {
        if (ev.type === 'progress') setProgress(ev.message)
        if (ev.type === 'engine') setEngines(items => [...items, ev.engine])
        if (ev.type === 'result') {
          setBook(null);setPlace(null)
          setReport(ev.result)
          if (save) { setRevision(n => n + 1); if (latest.current === value) setDirty(false) }
        }
      })
    } catch (err) {
      if (c.signal.aborted) return
      setError(errorText(err))
      if (!manual && panel !== 'overview') notify(errorText(err), true)
    } finally { if (!c.signal.aborted) setScanning(false) }
  }

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    remember('dark', dark)
  }, [dark])
  useEffect(() => {
    if (!standalone) return
    const ready = () => setOfflineReady(true)
    if (cacheReady()) ready()
    window.addEventListener('spyglass-offline-ready', ready)
    return () => window.removeEventListener('spyglass-offline-ready', ready)
  }, [])
  useEffect(() => {
    loadStatus()
    api<{ profiles: Profile[] }>('profiles').then(r => setProfiles(r.profiles)).catch(err => notify(errorText(err), true))
    let live=true
    if(standalone) void checkPaired().then(()=>{ if(live && latest.current===example) analyze(example,false) })
    else analyze(example,false)
    return () => { live=false; controller.current?.abort() }
    // Initial example and status load once. Later scans run only after a user action.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), toast.error ? 8500 : 3400)
    return () => clearTimeout(timer)
  }, [toast])
  const long=doc.text.length>LIMIT
  const editingText=long?(selection?doc.text.slice(selection.start,selection.end):''):doc.text
  const editingSelection=long&&selection?{...selection,start:0,end:editingText.length}:selection
  const originalSpan=(s:Span)=>long&&selection?{start:s.start+selection.start,end:s.end+selection.start}:s
  useEffect(() => {
    const c = new AbortController()
    setCheckError(''); setSuggestions([])
    if (!editingText.trim() || editingText.length > LIMIT) { setChecking(false); return }
    setChecking(true)
    const timer = setTimeout(() => {
      api<{ suggestions: Suggestion[] }>('humanize/suggest',
        { text: editingText, profile_id: profileId, options }, c.signal)
        .then(r => { if (!c.signal.aborted) setSuggestions(r.suggestions) })
        .catch(err => { if (!c.signal.aborted) setCheckError(errorText(err)) })
        .finally(() => { if (!c.signal.aborted) setChecking(false) })
    }, 280)
    return () => { clearTimeout(timer); c.abort() }
  }, [editingText, profileId, profile, options])

  function setDocument(next: Doc, saved?: Report | null) {
    clearAnalysis(); setDoc(next); setDirty(false); setContext(''); setPanel('overview')
    undoStack.current = []; redoStack.current = []; lastInput.current = 0
    if (saved) setReport(saved)
    if (next.example) analyze(next, false, true)
    requestAnimationFrame(() => {
      editor.current?.scrollTo(0, 0); inspector.current?.scrollTo(0, 0)
      if (!next.text) editor.current?.focus()
    })
  }
  function canOpen() {
    return !dirty || !doc.text.trim() || confirm('Replace this document? Save a draft first to keep unsaved changes.')
  }
  async function openDocument(file?: File) {
    if (!canOpen()) return
    if (!file) return setDocument(blank)
    try {
      const imported = await readFile(file)
      if (latest.current !== doc && !confirm('Replace the text you just edited with the imported document?')) return
      setDocument({ title: imported.title.slice(0, 150), text: normal(imported.text) })
      setDirty(true)
    } catch (err) { notify(errorText(err), true) }
  }
  function load(saved: SavedDoc) {
    if (latest.current !== doc) {
      notify('Your draft changed while opening the saved copy. Your edits were kept.', true)
      return
    }
    if (!canOpen()) return
    setProfileId(profiles.some(p => p.id === saved.profile_id) ? saved.profile_id : null)
    setDocument({ text: saved.text, title: saved.title }, saved.result)
    if(saved.book){setBook(saved.book);notify('Showing the saved book report. Rescan after changing context.')}
    if (saved.result) notify('Showing the saved scan. Analyze again to use current settings.')
  }
  async function save() {
    if (!doc.text.trim()) return
    try {
      await api('history', { title: doc.title || blank.title, text: doc.text, profile_id: profileId, ...(standalone&&book?{book}:{}) })
      if (latest.current === doc) setDirty(false)
      setRevision(r => r + 1); notify('Draft saved to local history.')
    } catch (err) { notify(errorText(err), true) }
  }
  function edit(text: string, rescan = false) {
    if (text === doc.text) return
    const now = Date.now()
    const burst = !rescan && !doc.example && now - lastInput.current < 600 && Math.abs(text.length - doc.text.length) === 1
    if (!burst) {
      undoStack.current.push(doc)
      if (undoStack.current.length > (doc.text.length>LIMIT?8:120)) undoStack.current.shift()
    }
    redoStack.current = []; lastInput.current = rescan ? 0 : now
    const next = { text, title: doc.example && !rescan ? blank.title : doc.title }
    clearAnalysis(); setDoc(next); setDirty(true)
    if (rescan) analyze(next, false)
  }
  function history(dir: number) {
    const source = dir < 0 ? undoStack : redoStack
    const next = source.current.pop()
    if (!next) return
    const other = dir < 0 ? redoStack : undoStack
    other.current.push(doc)
    clearAnalysis(); setDoc(next); setDirty(!next.example); lastInput.current = 0
    analyze(next, false)
  }
  function replace(span: Span, value: string) {
    if (doc.text.slice(span.start, span.end) === value) { setSelection(null); return }
    edit(splice(doc.text, span, normal(value)), true)
    requestAnimationFrame(() => {
      const pos = span.start + normal(value).length
      if (innerWidth > 900) editor.current?.focus({ preventScroll: true })
      editor.current?.setSelectionRange(pos, pos)
    })
  }
  function replaceSelection(span: Span, value: string) {
    if (!selection || span.start < selection.start || span.end > selection.end || latest.current.text !== doc.text) return
    const revised = normal(value)
    const start = selection.start, end = selection.end + revised.length - (span.end - span.start)
    edit(splice(doc.text, span, revised), true)
    setSelection(end > start ? { ...selection, start, end, show: false } : null)
    requestAnimationFrame(() => {
      if (innerWidth > 900) editor.current?.focus({ preventScroll: true })
      editor.current?.setSelectionRange(start, end)
    })
  }
  function openEditing(key: 'humanize' | 'paraphrase') {
    changePanel(key)
    if (innerWidth <= 900) requestAnimationFrame(() => inspector.current?.parentElement?.scrollIntoView({ block: 'start' }))
  }
  function bringIntoView(selector: string) {
    const el = editor.current
    const box = el?.parentElement?.querySelector(selector)?.getBoundingClientRect()
    if (el && box) {
      const target = el.getBoundingClientRect()
      if (box.top < target.top + 12 || box.bottom > target.bottom - 12)
        el.scrollTop += box.top - target.top - target.height * .35
    }
  }
  function inspect(index: number, focus = true) {
    setActive(index); setPanel('lines'); setPreview(null); inspector.current?.scrollTo(0, 0)
    if (focus) requestAnimationFrame(() => bringIntoView('[data-line="' + index + '"]'))
  }
  function pickPassage(at:Location,tab:'lines'|'fingerprint'){
    const p=book?.sections[at.chapter].passages[at.passage]
    setPlace({chapter:at.chapter,passage:at.passage})
    if(panel!==tab)changePanel(tab)
    setPreview(p??null)
    requestAnimationFrame(()=>{
      bringIntoView('.target')
      inspector.current?.querySelector('.book-row[aria-pressed=true]')?.scrollIntoView({block:'nearest'})
      if(innerWidth<=900 && p && tab==='lines')editor.current?.scrollIntoView({block:'center'})
    })
  }
  useEffect(() => {
    function keyboard(e: KeyboardEvent) {
      if (tour || guide || drawer || (!e.ctrlKey && !e.metaKey) || e.altKey || e.isComposing) return
      const k = e.key.toLowerCase()
      if (k === 's') { e.preventDefault(); save() }
      if (k === 'enter') { e.preventDefault(); analyze(doc,true,false,autoBook||!!book) }
      if ((e.target === editor.current || e.target === document.body) && (k === 'z' || k === 'y')) {
        e.preventDefault(); history(k === 'z' && !e.shiftKey ? -1 : 1)
      }
    }
    function paste(e: ClipboardEvent) {
      if (tour || guide || drawer || e.target !== document.body || (!doc.example && doc.text.trim())) return
      const content = e.clipboardData?.getData('text/plain')
      if (content) { e.preventDefault(); edit(normal(content)); editor.current?.focus() }
    }
    function leaving(e: BeforeUnloadEvent) {
      if (dirty && doc.text.trim()) { e.preventDefault(); e.returnValue = true }
    }
    window.addEventListener('keydown', keyboard)
    window.addEventListener('paste', paste)
    window.addEventListener('beforeunload', leaving)
    return () => {
      window.removeEventListener('keydown', keyboard)
      window.removeEventListener('paste', paste)
      window.removeEventListener('beforeunload', leaving)
    }
  })
  const feedback = (scope: 'document' | 'line', text: string) =>
    <Feedback scope={scope} text={text} profile={profile} profiles={openProfiles} update={updateProfile} notify={notify} />
  function analysisView() {
    if (scanning) return <div className="section">
      <Busy label={progress} />
      {engines.map((e, i) => <div key={i} className="section-head"><span>{e.name}</span><b>{pct(e.score)}</b></div>)}
      <div className="skeleton animate-pulse"><i /><i /><i /></div>
    </div>
    if (error) return <Empty icon={CircleAlert} title="Analysis unavailable">
      <p>{error}</p><button className="btn secondary" onClick={() => analyze()}>Retry</button>
    </Empty>
    if(book)return <BookAnalysis report={book} text={doc.text} panel={panel} selected={place}
      pick={pickPassage} back={()=>changePanel('overview')}/>
    if(panel==='fingerprint')return <>
      <div className="section book"><h3><Fingerprint/>AI fingerprinting</h3>
        <p>Which AI family does this writing resemble? Compare its style with OpenAI (GPT), Claude, Gemini, Mistral and Llama.</p>
        {!report&&<><p>Analyze at least 100 original words. You can compare styles after a moderate assistance or AI-generated alert. A style match cannot identify who wrote the text.</p>
          <button className="btn primary mt-3" disabled={!doc.text.trim()||doc.text.length>BOOK_LIMIT}
            onClick={()=>analyze()}>{autoBook?'Analyze book':'Analyze text'}</button></>}
      </div>
      {report&&<Attribution report={report} text={doc.text}/>}
    </>
    if(doc.text.length>BOOK_LIMIT)return <Empty icon={BookOpen} title="Split this manuscript into volumes">
      Use up to 3,000,000 characters per volume. Your text is still in the editor.</Empty>
    if(autoBook&&!report)return <Empty icon={BookOpen} title="Ready for book analysis">
      <p>SpyGlass will find chapter headings and scan passages independently. Without headings, it creates numbered sections.</p>
      <p>Uses the offline Quick scan. Short passages are marked for review. Optional neural models and personal rating offsets are excluded.</p>
      <button className="btn primary" onClick={()=>analyze()}>Analyze book</button>
      {!long&&<button className="text-btn book-action" onClick={()=>analyze(doc,true,false,false)}>Scan as one document</button>}
    </Empty>
    if (!report) return <Empty icon={ScanLine} title="Ready to analyze">
      <p>Screen and rewrite English prose privately, even offline. Highlights show where to look more closely.</p>
      <p>Use at least 80 original words. A scan cannot prove authorship or justify an accusation.</p>
      <button className="btn primary" disabled={!doc.text.trim()} onClick={() => analyze()}>Analyze text</button>
      {doc.text.trim()&&<button className="text-btn book-action" onClick={()=>analyze(doc,true,false,true)}>Analyze by section</button>}
    </Empty>
    if (panel === 'lines') return !report.lines.length ? <Empty icon={TextCursorInput} title="No lines to inspect">
      <p>Add more prose and run another analysis.</p></Empty> :
      <LineInspector report={report} index={active ?? 0} inspect={inspect}
        feedback={feedback('line', report.lines[active ?? 0]?.text ?? '')} suggestions={suggestions}
        humanize={() => changePanel('humanize')} />
    return <Overview guide={openGuide} fingerprint={()=>changePanel('fingerprint')} bookScan={()=>analyze(doc,true,false,true)} report={report} updateReport={setReport} inspect={inspect} active={active} settings={settings}
      feedback={feedback('document', doc.text)} />
  }
  return <>
    <header className="app-head">
      <div className="head-content">
        <div className="brand"><img width="38" height="38" src="./spyglass.svg" alt="" />SpyGlass</div>
        <button className="launch34" title="3.4 Local results" aria-label="3.4 Local results" onClick={()=>showResearch(true)}>3.4 <span>Results</span></button>
        {standalone && <Sensitivity compact />}
        <div className="ml-auto flex items-center gap-1">
          <button className="guide-trigger" aria-label="Guide and FAQ" title="Guide and FAQ" onClick={openGuide}><BookOpen /><span>Guide</span></button>
          {standalone ? <button className="local browser-state" onClick={settings}
            aria-label={offlineReady ? 'Offline ready' : 'Local browser processing'}
            title={offlineReady ? 'Cached for offline use in this browser' : 'Processing locally. Offline cache unconfirmed.'}>
            <ShieldCheck /><span>{offlineReady ? 'Offline ready' : 'Local'}</span>
          </button> : <div className="local" title={status?.offline ? 'Local inference is active' : 'Checking local service'}>
            <ShieldCheck /><span>{status?.offline ? 'Offline' : 'Local'}</span>
          </div>}
          <i className="divider" />
          <button className={'profile-btn' + (profile ? ' selected' : '')} aria-label="Context profiles" onClick={openProfiles}>
            <UserRound /><span className="truncate">{profile?.name ?? 'No profile'}</span><ChevronDown />
          </button>
          <IconButton className="theme" icon={dark ? Sun : Moon} label={dark ? 'Light mode' : 'Dark mode'} onClick={() => setDark(!dark)} />
          <IconButton icon={Settings2} label="Settings" onClick={settings} />
        </div>
      </div>
    </header>
    <main className="workspace">
      <Editor doc={doc} setTitle={title => { setDoc({ ...doc, title, example: false }); setDirty(true) }}
        edit={edit} isDirty={dirty} openDocument={openDocument} save={save} scan={() => analyze(doc,true,false,autoBook||!!book)} cancel={cancel}
        scanning={scanning} report={report} bookMode={autoBook||!!book} history={history} canUndo={!!undoStack.current.length} canRedo={!!redoStack.current.length}
        inspect={inspect} viewLine={() => inspector.current?.parentElement?.scrollIntoView({ block: 'start' })}
        active={active} selection={selection} select={setSelection} replace={replace}
        paraphrase={() => openEditing('paraphrase')} humanize={() => openEditing('humanize')} editor={editor} profileId={profileId} config={config}
        notify={notify} context={() => setDrawer('context')} hasContext={!!context.trim()} preview={preview ?? (panel === 'humanize' ? selection : null)}
        example={() => setDocument(example)} />
      <aside className="paper inspector-card" aria-label="Inspector">
        <nav className="tabs" aria-label="Inspector panels">
          {tabs.map(([key, title, Icon]) => <button key={key} title={key==='fingerprint'?'AI fingerprinting':undefined} aria-pressed={panel === key} onClick={() => changePanel(key)}>
            <span><Icon />{key === 'humanize' && suggestions.length > 0 && <i title={suggestions.length + ' suggestions'} />}</span>
            {key==='lines'&&book?'Passages':title}
          </button>)}
        </nav>
        {(panel==='overview'||panel==='lines'||panel==='fingerprint') && <Caution />}
        <div ref={inspector} className="inspector" key={panel}>
          {panel === 'history' ? <HistoryView revision={revision} load={load} notify={notify} hasText={!!doc.text.trim()} save={save} /> :
            long && (panel==='humanize'||panel==='paraphrase') && (!selection||editingText.length>LIMIT) ?
              <Empty icon={TextCursorInput} title="Select a passage in the book">
                <p>For a manuscript, select up to 60,000 characters. Edits and score comparisons apply to that selection.</p>
              </Empty> :
            panel === 'humanize' ? <Humanize options={options} pending={checking} suggestions={suggestions} profile={profile} report={report} config={config}
              selection={editingSelection} clearSelection={() => setSelection(null)} replaceSelection={(s,v)=>replaceSelection(originalSpan(s),v)}
              text={editingText} context={context} replace={(s,v)=>replace(originalSpan(s),v)} error={checkError} change={o => { setOptions(o); remember('options', o) }}
              highlight={s => { setPreview(s?originalSpan(s):null); if (s) requestAnimationFrame(() => bringIntoView('.target')) }} /> :
              panel === 'paraphrase' ? <Paraphrase text={editingText} profile={profile} selection={editingSelection} config={config}
                replace={(s,v)=>replace(originalSpan(s),v)} context={context} clearSelection={() => setSelection(null)} report={report}
                settings={settings} notify={notify} useRules={() => changeConfig({ ...config, provider: 'rules' })} /> : analysisView()}
        </div>
      </aside>
    </main>
    {drawer === 'settings' ? <Settings config={config} status={status} refresh={loadStatus} apply={changeConfig}
      setup={OfflineSetup ? () => { setDrawer(null); setTour(true) } : undefined}
      offlineReady={offlineReady} cleared={() => { setRevision(v => v + 1); if (!doc.example && doc.text.trim()) setDirty(true) }}
      close={() => setDrawer(null)} /> : drawer && <Context profiles={profiles} profile={profile} context={context}
      setContext={v => { clearAnalysis(); setContext(v) }} choose={changeProfile}
      update={p => { clearAnalysis(); updateProfile(p) }}
      remove={id => setProfiles(profiles.filter(p => p.id !== id))} close={() => setDrawer(null)} mode={drawer} />}
    {OfflineSetup && tour && <Suspense fallback={null}>
      <OfflineSetup finish={choice => {
        if (choice) {
          setConfig({ ...config, ...choice })
          notify(choice.provider === 'rules' ? 'Using built-in editing tools.' : choice.model + ' selected for this tab.')
        }
        remember('downloadTour',true)
        setTour(false)
      }} />
    </Suspense>}
    {guide && <Guide close={closeGuide} />}
    {research && <Research text={doc.text} example={example.text} close={()=>{
      if(location.hash==='#results')window.history.replaceState(null,'',location.pathname)
      showResearch(false)
    }} />}
    <Toast value={toast} clear={() => setToast(null)} />
  </>
}
