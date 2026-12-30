import React, { useEffect, useRef, useState } from 'react'
import { navGroups } from '../services/pages'
import { apiError } from '../services/apiError'
import GlideTabs from './GlideTabs'
import { useLanguage, setLanguage, availableLanguages } from '../services/i18n'
import { fileService } from '../services/api'

const icons = {
  rack: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 2v20M19 2v20M5 7h14M5 13h14M5 19h14"/>
    </svg>
  ),
  autofarm: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>
      <circle cx="19" cy="19" r="3" fill="currentColor" className="text-emerald-400"/>
    </svg>
  ),
  history: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 3v5h5"/><path d="M3.05 13A9 9 0 1 0 6 5.3L3 8"/><path d="M12 7v5l3 2"/>
    </svg>
  ),
  library: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/>
      <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
      <path d="M9 6h7"/>
    </svg>
  ),
  projekt: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="18" height="4" rx="1"/>
      <rect x="3" y="10" width="11" height="4" rx="1"/>
      <rect x="3" y="17" width="14" height="4" rx="1"/>
      <circle cx="19" cy="19" r="3" fill="none"/>
      <line x1="17.5" y1="19" x2="20.5" y2="19"/><line x1="19" y1="17.5" x2="19" y2="20.5"/>
    </svg>
  ),
  drucker: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="6 9 6 2 18 2 18 9"/>
      <path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>
      <rect x="6" y="14" width="12" height="8" rx="1"/>
    </svg>
  ),
  dashboard: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>
      <rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>
    </svg>
  ),
  files: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/><line x1="9" y1="13" x2="15" y2="13"/><line x1="9" y1="17" x2="13" y2="17"/>
    </svg>
  ),
  controls: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14M4.93 4.93a10 10 0 0 0 0 14.14"/>
      <path d="M14.66 9.34a5 5 0 0 1 0 5.32M9.34 9.34a5 5 0 0 0 0 5.32"/>
    </svg>
  ),
  ai: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <rect x="4" y="8" width="16" height="12" rx="2"/><path d="M12 8V4M9 4h6M2 13v3M22 13v3"/>
      <path d="M9 13v2M15 13v2"/>
    </svg>
  ),
  system: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>
    </svg>
  ),
  calibrate: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="1.5"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>
    </svg>
  ),
  sequence: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/>
      <line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>
    </svg>
  ),
  profiles: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
      <circle cx="12" cy="14" r="2.2"/><path d="M8.5 19a3.5 3.5 0 0 1 7 0"/>
    </svg>
  ),
  filamente: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="4"/>
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>
    </svg>
  ),
  config: (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3"/>
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
    </svg>
  ),
}

/* Reihenfolge und Gruppen kommen aus services/pages.js. System steht wie jede
   Verwaltungsseite am unteren Ende. Setup-Assistent bewusst NICHT hier — er sitzt in
   System (einmalige Einrichtung). Direktaufruf über /setup bleibt. */
function buildGroups(tr) {
  return navGroups().map(g => ({
    label: g.label ? tr(g.label) : null,
    pages: g.pages.map(p => ({ id: p.id, label: tr(p.title), icon: p.icon })),
  }))
}

/* ─── Schnell-Upload ──────────────────────────────────────────────── */
function QuickUpload({ compact }) {
  const { tr } = useLanguage()
  const [dragging,   setDragging]   = useState(false)
  const [uploading,  setUploading]  = useState(false)
  const [lastFile,   setLastFile]   = useState(null)
  const [err,        setErr]        = useState(null)
  const inputRef = useRef()

  const doUpload = async (files) => {
    const valid = [...files].filter(f => f.name.endsWith('.gcode') || f.name.endsWith('.3mf'))
    if (!valid.length) { setErr(tr('Nur .gcode / .3mf')); setTimeout(() => setErr(null), 3000); return }
    setUploading(true); setErr(null)
    try {
      for (const file of valid) {
        const fd = new FormData()
        fd.append('file', file)
        await fileService.uploadFile(fd)
        setLastFile(file.name.replace(/\.[^.]+$/, ''))
      }
      window.dispatchEvent(new CustomEvent('printloom:fileUploaded'))
      setTimeout(() => setLastFile(null), 4000)
    } catch (e) {
      setErr(apiError(e, tr('Upload fehlgeschlagen')))
      setTimeout(() => setErr(null), 4000)
    }
    setUploading(false)
  }

  const zustand = uploading ? 'border-blue-600 bg-blue-950 text-blue-300'
    : err      ? 'border-red-600 bg-red-950 text-red-300'
    : lastFile ? 'border-emerald-600 bg-emerald-950 text-emerald-300'
    : dragging ? 'border-blue-600 bg-blue-900 text-blue-300'
    :            'border-edge text-sub hover:text-ink hover:bg-paper'

  return (
    <div className="px-2 pb-2">
      <input ref={inputRef} type="file" accept=".gcode,.3mf" multiple className="hidden"
        onChange={e => { doUpload(e.target.files); e.target.value = '' }} />
      <button type="button"
        onClick={() => !uploading && inputRef.current?.click()}
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false) }}
        onDrop={e => { e.preventDefault(); setDragging(false); doUpload(e.dataTransfer.files) }}
        title={tr('Schnell-Upload')}
        className={`w-full min-h-[44px] flex items-center rounded border border-dashed select-none transition-colors ${compact ? 'rail:flex-col rail:justify-center rail:gap-1 rail:px-1 rail:py-1.5 rail:text-center gap-2.5 px-3 py-2 text-left' : 'gap-2.5 px-3 py-2 text-left'} ${zustand}`}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
          className={`flex-none ${uploading ? 'animate-pulse' : ''}`}>
          {lastFile ? <polyline points="20 6 9 17 4 12"/> : err ? (
            <><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></>
          ) : (
            <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></>
          )}
        </svg>
        <span className="min-w-0 leading-tight">
          <span className={`block ${compact ? 'rail:text-xs text-[13px] rail:max-w-[80px]' : 'text-[13px]'} truncate`}>
            {uploading ? tr('Hochladen…') : err ? err : lastFile ? lastFile : dragging ? tr('Hier ablegen') : tr('Hochladen')}
          </span>
          <span className={`block text-xs ${compact ? 'rail:hidden' : ''}`}>
            {lastFile ? tr('Hochgeladen') : '.gcode · .3mf'}
          </span>
        </span>
      </button>
    </div>
  )
}

/* ─── Sprache ─────────────────────────────────────────────────────── */
function LanguageToggle() {
  const { tr, lang } = useLanguage()
  const langs = availableLanguages()
  // Ab vier Sprachen wird die Zeile zu breit für die Leiste → Auswahlliste.
  if (langs.length > 3) {
    return (
      <select value={lang} onChange={e => setLanguage(e.target.value)} aria-label={tr('Sprache')}>
        {langs.map(l => <option key={l.code} value={l.code}>{l.name}</option>)}
      </select>
    )
  }
  return (
    <GlideTabs label={tr('Sprache')} value={lang} onChange={setLanguage}
      options={langs.map(l => ({ id: l.code, title: l.name, label: l.short || l.code.toUpperCase() }))} />
  )
}

/* ─── Hauptnavigation ──────────────────────────────────────────────
   Design 06: links, jeder Bereich mit Symbol UND Text direkt erreichbar.
     bis 640 px    Schublade über die Taste „Menü“
     641–1279 px   schmale Leiste, Symbol über Text
     ab 1280 px    breite Leiste, Symbol neben Text (auf Wunsch schmal)
   Der aktive Bereich geht in die Papierfläche über. Reicht die Höhe nicht, scrollt
   die Leiste; kein Bereich entfällt. */
function Entry({ page, active, compact, onGo, badge }) {
  return (
    <button onClick={() => onGo(page.id)} aria-current={active ? 'page' : undefined}
      className={`relative w-full flex items-center min-h-[46px] border-l-[3px] text-left transition-colors
        ${compact ? 'rail:flex-col rail:justify-center rail:gap-0.5 rail:px-1 rail:py-1.5 rail:text-center gap-3 px-4' : 'gap-3 px-4'}
        ${active ? 'border-emerald-600 bg-paper text-ink font-semibold'
                 : 'border-transparent text-sub hover:bg-tab hover:text-ink'}`}>
      <span className="flex-none">{icons[page.icon]}</span>
      <span className={`min-w-0 leading-tight ${compact ? 'rail:text-xs rail:w-full rail:[overflow-wrap:anywhere]' : 'flex-1 truncate'}`}>{page.label}</span>
      {badge}
    </button>
  )
}

function Navigation({ currentPage, setCurrentPage, updateAvailable, todoCount = 0, collapsed, onToggleCollapsed, mobileOpen, onCloseMobile }) {
  const { tr } = useLanguage()
  const groups = buildGroups(tr)
  const bottom = groups.flatMap(g => g.pages).filter(p => p.id === 'system')
  const go = (id) => { setCurrentPage(id); onCloseMobile?.() }
  // Zugeklappt (Handy) ist die Schublade unsichtbar und damit aus dem Tab-Pfad; geöffnet
  // bekommt der erste Eintrag den Fokus, Escape schließt.
  const navRef = useRef(null)
  useEffect(() => {
    if (mobileOpen) navRef.current?.querySelector('button, a')?.focus()
  }, [mobileOpen])
  const entry = (page) => (
    <Entry key={page.id} page={page} active={currentPage === page.id} compact={collapsed} onGo={go}
      badge={page.id === 'system' && updateAvailable
        ? <span className={`badge badge-amber ${collapsed ? 'rail:text-[11px] rail:px-1' : ''}`}>{tr('Update')}</span>
        : page.id === 'autofarm' && todoCount > 0
          ? <span className={`badge badge-amber ${collapsed ? 'rail:text-[11px] rail:px-1' : ''}`}>
              <span aria-hidden="true">{todoCount}</span><span className="sr-only">{tr('{0} Dinge zu tun', todoCount)}</span>
            </span> : null} />
  )

  return (
    <>
      {mobileOpen && (
        <div className="stage-back fixed inset-0 top-[58px] z-nav rail:hidden" onClick={onCloseMobile} aria-hidden="true" />
      )}
      <nav aria-label={tr('Navigation')} ref={navRef}
        onKeyDown={e => { if (e.key === 'Escape' && mobileOpen) onCloseMobile?.() }}
        className={`flex-shrink-0 bg-frame flex flex-col overflow-hidden transition-transform duration-150 ease-out
          fixed rail:static top-[58px] bottom-0 left-0 z-nav rail:z-auto
          w-[260px] ${collapsed ? 'rail:w-[92px] quer:w-[100px]' : 'rail:w-[212px]'}
          ${mobileOpen ? 'translate-x-0 shadow-lg' : '-translate-x-full rail:translate-x-0 invisible rail:visible'}`}>
        <div className="flex-1 overflow-y-auto overflow-x-hidden pt-1">
          {groups.map((g, gi) => (
            <div key={gi} className={gi ? 'mt-3' : ''}>
              {g.label && (
                <div className={`text-[13px] text-sub px-[19px] pb-0.5 whitespace-nowrap ${collapsed ? 'rail:hidden' : ''}`}>{g.label}</div>
              )}
              {g.pages.filter(p => p.id !== 'system').map(entry)}
            </div>
          ))}
        </div>
        <div className="border-t border-rule pt-1 pb-[env(safe-area-inset-bottom)]">
          {bottom.map(entry)}
          <div className="pt-1"><QuickUpload compact={collapsed} /></div>
          <div className={`px-3 pb-2 ${collapsed ? 'rail:hidden' : ''}`}><LanguageToggle /></div>
          <button onClick={onToggleCollapsed}
            className="hidden xl:flex w-full items-center gap-3 min-h-[44px] text-[13px] text-sub hover:bg-tab hover:text-ink px-4 text-left">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
              className={`flex-none ${collapsed ? 'rotate-180' : ''}`} aria-hidden="true">
              <polyline points="15 18 9 12 15 6"/>
            </svg>
            <span>{collapsed ? tr('Breit') : tr('Schmale Leiste')}</span>
          </button>
        </div>
      </nav>
    </>
  )
}

export default Navigation
