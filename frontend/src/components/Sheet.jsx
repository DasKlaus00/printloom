/* Blatt über dem Blatt (Design 06, M04): der einzige Dialog-Rahmen. Hintergrund dunkelt
   ab, der Fokus bleibt darin und geht beim Schließen an den Auslöser zurück. Nur für
   Aufgaben (Eingabe, Vorschau, Auswahl), nie für „Wirklich?“ — dafür gibt es HoldButton. */
import React, { useEffect, useId, useRef } from 'react'
import { useLanguage } from '../services/i18n'

const FOCUS = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

export default function Sheet({ title, onClose, children, footer, width = 'max-w-lg', closeOnBackdrop = true }) {
  const { tr } = useLanguage()
  const ref = useRef(null)
  const id = useId()
  const close = useRef(onClose)
  close.current = onClose

  useEffect(() => {
    const before = document.activeElement
    const el = ref.current
    ;(el.querySelector('[data-autofocus]') || el).focus()
    const onKey = (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); close.current?.(); return }
      if (e.key !== 'Tab') return
      const all = [...el.querySelectorAll(FOCUS)].filter(x => x.offsetParent !== null)
      if (!all.length) { e.preventDefault(); return }
      const first = all[0], last = all.at(-1), now = document.activeElement
      if (e.shiftKey && (now === first || now === el)) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && (now === last || !el.contains(now))) { e.preventDefault(); first.focus() }
    }
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('keydown', onKey); before?.focus?.() }
  }, [])

  return (
    <div className="stage-back fixed inset-0 z-dialog flex items-center justify-center p-3 sm:p-6"
      onPointerDown={e => { if (closeOnBackdrop && e.target === e.currentTarget) onClose?.() }}>
      <section ref={ref} role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1}
        className={`stage-sheet w-full ${width} max-h-full flex flex-col bg-paper border border-rule rounded-lg shadow-2xl outline-none`}>
        <header className="flex items-center gap-3 border-b-2 border-rule px-4 py-2">
          <h2 id={id} className="font-display text-2xl font-semibold leading-tight flex-1 min-w-0">{title}</h2>
          <button type="button" className="btn-icon" onClick={onClose} aria-label={tr('Schließen')}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>
          </button>
        </header>
        <div className="p-4 overflow-y-auto min-h-0">{children}</div>
        {footer && <footer className="border-t border-line px-4 py-3 flex flex-wrap items-center justify-end gap-2">{footer}</footer>}
      </section>
    </div>
  )
}
