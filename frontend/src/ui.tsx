import { useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Check, ChevronDown, LoaderCircle, X, type LucideIcon } from 'lucide-react'
import { tone, type Band } from './api'

export function IconButton({ icon: Icon, label, className = '', ...attrs }:
  ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return <button title={label} aria-label={label} className={'icon-btn ' + className} {...attrs}><Icon /></button>
}

export function Toggle({ value, change, label, disabled }: {
  value: boolean; change: (val: boolean) => void; label: string; disabled?: boolean
}) {
  return <button type="button" className="toggle" role="switch" aria-label={label} aria-checked={value} disabled={disabled}
    onClick={() => change(!value)}><span /></button>
}

export function Setting({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return <div className="setting"><div><strong>{title}</strong>{note && <p>{note}</p>}</div>{children}</div>
}

export function Drawer({ title, icon: Icon, close, children }: {
  title: string; icon: LucideIcon; close: () => void; children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = dialog.current!
    el.showModal()
    return () => el.close()
  }, [])
  return <dialog ref={dialog} aria-label={title} onCancel={e => { e.stopPropagation(); close() }} className="drawer"
    onMouseDown={e => { if (e.target === dialog.current && e.clientX < e.currentTarget.getBoundingClientRect().left) close() }}>
    <div className="drawer-head"><Icon /><h2>{title}</h2><IconButton label="Close" icon={X} onClick={close} /></div>
    <div className="drawer-body">{children}</div>
  </dialog>
}

export function Disclosure({ title, icon: Icon, badge, children, expanded }: {
  title: string; icon?: LucideIcon; badge?: ReactNode; children: ReactNode; expanded?: boolean
}) {
  return <details className="disclosure" open={expanded}>
    <summary>{Icon && <Icon />}{title}{badge}<ChevronDown className="collapse-icon" /></summary>
    <div className="disclosure-body">{children}</div>
  </details>
}

export function Empty({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children: ReactNode }) {
  return <div className="empty"><div className="empty-icon"><Icon /></div><h3>{title}</h3>{children}</div>
}

export function Busy({ label }: { label: string }) {
  return <div className="busy" role="status"><LoaderCircle className="animate-spin" />{label}</div>
}

export function Badge({ band }: { band: Band }) {
  return <span className={'band ' + tone(band)}><i />{band}</span>
}

export function Toast({ value, clear }: {
  value: { message: string; error?: boolean } | null; clear: () => void
}) {
  if (!value) return null
  return <div className={'toast' + (value.error ? ' error' : '')} role={value.error ? 'alert' : 'status'}>
    {!value.error && <Check />}<span>{value.message}</span><IconButton icon={X} label="Dismiss message" onClick={clear} />
  </div>
}
