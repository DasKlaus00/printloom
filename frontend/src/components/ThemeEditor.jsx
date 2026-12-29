/* System → Darstellung → Farben: „OG Printloom“ und eigene Paletten.
   Rechenweg, Prüfung und Speicher stehen in services/customTheme.js. */
import React, { useEffect, useRef, useState } from 'react'
import { useLanguage } from '../services/i18n'
import { usePageActive } from '../services/useAutoRefresh'
import { applyPalette, getTheme, previewPalette, resolveTheme } from '../services/theme'
import {
  FILE_MAX, NAME_MAX, OG, OG_ID, OG_NAME, MODES, ROLE_GROUPS, THEMES_MAX,
  activeId, cleanName, contrastProblems, copyOf, deleteTheme, isHex, loadThemes, makeReadable,
  parseThemeFile, saveTheme, storeIsDamaged, themeFile,
} from '../services/customTheme'
import { pushToast } from '../services/toast'
import HoldButton from './HoldButton'

const MODE_LABEL = { light: 'Hell', dark: 'Dunkel' }
const currentMode = () => resolveTheme(getTheme())

function Swatches({ theme }) {
  return (
    <span className="flex gap-1" aria-hidden="true">
      {MODES.map(mode => (
        <span key={mode} className="flex rounded-sm overflow-hidden border border-rule">
          {['frame', 'paper', 'cta', 'select', 'ink'].map(role => (
            <svg key={role} width="12" height="22"><rect width="12" height="22" fill={theme[mode][role]} /></svg>
          ))}
        </span>
      ))}
    </span>
  )
}

/* Farbwähler plus Hex-Feld. Das Feld darf unfertig sein; übernommen wird nur #rrggbb. */
function ColorRow({ label, value, original, onChange }) {
  const { tr } = useLanguage()
  const [text, setText] = useState(value)
  useEffect(() => setText(value), [value])
  const type = (next) => {
    setText(next)
    const hex = next.trim().startsWith('#') ? next.trim() : `#${next.trim()}`
    if (isHex(hex)) onChange(hex.toLowerCase())
  }
  return (
    <div className="flex items-center gap-2 py-1">
      <input type="color" value={value} onChange={e => onChange(e.target.value)} aria-label={label}
        className="w-11 h-11 flex-none rounded border border-edge bg-paper p-1 cursor-pointer" />
      <span className="flex-1 min-w-0 text-sm text-ink">{label}</span>
      <input type="text" value={text} onChange={e => type(e.target.value)} onBlur={() => setText(value)}
        maxLength={7} spellCheck={false} aria-label={`${label}: ${tr('Farbwert')}`} aria-invalid={text !== value}
        className="input !w-24 flex-none font-mono text-sm" />
      <button type="button" className="btn-icon flex-none" disabled={value === original}
        style={{ visibility: value === original ? 'hidden' : 'visible' }}
        onClick={() => onChange(original)} title={tr('Auf OG-Farbe zurücksetzen')}
        aria-label={`${label}: ${tr('Auf OG-Farbe zurücksetzen')}`}>↺</button>
    </div>
  )
}

export default function ThemeEditor() {
  const { tr } = useLanguage()
  const active = usePageActive()
  const [themes, setThemes] = useState(loadThemes)
  const [chosen, setChosen] = useState(activeId)
  const [draft, setDraft] = useState(null)
  const [mode, setMode] = useState(currentMode)
  const fileRef = useRef(null)

  // Der Umschalter oben rechts entscheidet, welche Seite man gerade sieht — und bearbeitet.
  useEffect(() => {
    const sync = () => setMode(currentMode())
    window.addEventListener('printloom:themeChanged', sync)
    return () => window.removeEventListener('printloom:themeChanged', sync)
  }, [])

  // Live-Vorschau nur, solange die Seite zu sehen ist: Andere Seiten sollen nicht in
  // ungespeicherten Farben erscheinen.
  useEffect(() => {
    previewPalette(draft && active ? { mode, colors: draft[mode] } : null)
  }, [draft, mode, active])
  useEffect(() => () => previewPalette(null), [])

  const refresh = () => { setThemes(loadThemes()); setChosen(activeId()) }
  const failed = () => pushToast(tr('Farben konnten nicht gespeichert werden — der Browser erlaubt keinen Speicher.'), 'error')

  const choose = (id) => { if (!applyPalette(id)) failed(); refresh() }
  const startCopy = (from) => {
    if (themes.length >= THEMES_MAX) { pushToast(tr('Höchstens {0} eigene Themes. Lösche zuerst eines.', THEMES_MAX), 'error'); return }
    setDraft(copyOf(from, from ? `${from.name} 2` : tr('Meine Farben')))
  }
  const close = () => { setDraft(null); previewPalette(null) }
  const save = () => {
    const name = cleanName(draft.name)
    if (!name || name === OG_NAME) { pushToast(tr('Bitte einen eigenen Namen eingeben.'), 'error'); return }
    if (!saveTheme({ ...draft, name }) || !applyPalette(draft.id)) { failed(); return }
    setDraft(null); refresh()
    pushToast(tr('Theme „{0}“ gespeichert', name))
  }
  const remove = (id) => {
    if (!deleteTheme(id)) { failed(); return }
    applyPalette(activeId()); refresh()
  }
  const setColor = (role, hex) => setDraft(d => ({ ...d, [mode]: { ...d[mode], [role]: hex } }))

  const exportTheme = (theme) => {
    const url = URL.createObjectURL(new Blob([themeFile(theme)], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `printloom-theme-${theme.name.replace(/[^\p{L}\p{N}_-]+/gu, '-')}.json`
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const importTheme = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    const reasons = {
      size: tr('Die Datei ist zu groß für ein Theme.'),
      json: tr('Die Datei ist kein gültiges JSON.'),
      type: tr('Das ist keine Printloom-Theme-Datei.'),
      schema: tr('Die Datei hat eine Theme-Version, die dieses Printloom nicht kennt.'),
      fields: tr('Die Datei enthält unbekannte Angaben.'),
      name: tr('Der Name in der Datei fehlt oder ist zu lang.'),
      colors: tr('Die Farben in der Datei sind unvollständig, unbekannt oder nicht in der Form #rrggbb.'),
    }
    let result
    try { result = file.size > FILE_MAX ? { error: 'size' } : parseThemeFile(await file.text()) }
    catch (err) { console.warn('Theme-Import:', err?.message || err); result = { error: 'json' } }
    if (result.error) { pushToast(reasons[result.error], 'error'); return }
    if (themes.length >= THEMES_MAX) { pushToast(tr('Höchstens {0} eigene Themes. Lösche zuerst eines.', THEMES_MAX), 'error'); return }
    const theme = { ...copyOf(null, result.theme.name), light: result.theme.light, dark: result.theme.dark }
    if (!saveTheme(theme)) { failed(); return }
    refresh()
    pushToast(tr('Theme „{0}“ importiert', theme.name))
  }

  const problems = draft ? contrastProblems(draft[mode], mode) : []
  const list = [{ id: OG_ID, name: OG_NAME, ...OG }, ...themes]

  return (
    <div className="border-t border-surface-700 pt-3 space-y-3 max-w-xl">
      <div>
        <h3 className="text-sm font-semibold text-ink">{tr('Farben')}</h3>
        <p className="text-xs text-surface-400">{tr('„OG Printloom“ bleibt immer erhalten. Eigene Farben gelten für dieses Gerät und gehen nicht ins Internet.')}</p>
      </div>
      {storeIsDamaged() && (
        <p className="text-xs text-amber-400" role="alert">{tr('Ein Teil der gespeicherten Themes ist unlesbar. Beim nächsten Speichern wird davon eine Sicherung angelegt.')}</p>
      )}

      {!draft && (
        <>
          <ul className="space-y-2">
            {list.map(theme => (
              <li key={theme.id} className={`rounded border p-2 flex flex-wrap items-center gap-2 ${chosen === theme.id ? 'border-cta bg-select' : 'border-surface-700'}`}>
                <button type="button" onClick={() => choose(theme.id)} aria-pressed={chosen === theme.id}
                  className="flex-1 min-w-[12rem] min-h-[44px] flex items-center gap-3 text-left">
                  <Swatches theme={theme} />
                  <span className="min-w-0 break-words text-sm text-ink font-medium">{theme.name}</span>
                </button>
                {theme.id === OG_ID ? (
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => startCopy(null)}>{tr('Kopie anlegen und anpassen')}</button>
                ) : (
                  <>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDraft(theme)}>{tr('Anpassen')}</button>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => startCopy(theme)}>{tr('Kopie')}</button>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => exportTheme(theme)}>{tr('Exportieren')}</button>
                    <HoldButton onConfirm={() => remove(theme.id)} targetKey={theme.id} hint={tr('Dieses Theme wird von diesem Gerät gelöscht.')}>
                      {tr('Löschen')}
                    </HoldButton>
                  </>
                )}
              </li>
            ))}
          </ul>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => fileRef.current?.click()}>{tr('Theme aus Datei importieren')}</button>
          <input ref={fileRef} type="file" accept=".json,application/json" className="hidden" onChange={importTheme} />
        </>
      )}

      {draft && (
        <div className="space-y-3">
          <div>
            <label className="label" htmlFor="theme-name">{tr('Name des Themes')}</label>
            <input id="theme-name" className="input" maxLength={NAME_MAX} value={draft.name}
              onChange={e => setDraft(d => ({ ...d, name: e.target.value }))} />
          </div>
          <div className="segmented" role="group" aria-label={tr('Darstellung')}>
            {MODES.map(m => (
              <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}
                className={mode === m ? 'active' : ''}>
                {tr(MODE_LABEL[m])}
              </button>
            ))}
          </div>

          {problems.length > 0 && (
            <div className="fixed-contrast rounded p-3 space-y-2" role="alert">
              <p className="text-sm font-semibold">{tr('Schwer lesbar')}</p>
              <ul className="text-xs space-y-0.5">
                {problems.map(p => (
                  <li key={`${p.label}-${p.bg}`}>{tr(p.label)}: {p.ratio.toFixed(1)} {tr('(nötig: {0})', p.min)}</li>
                ))}
              </ul>
              <button type="button" className="btn btn-sm"
                onClick={() => setDraft(d => ({ ...d, [mode]: makeReadable(d[mode], mode) }))}>{tr('Lesbar machen')}</button>
            </div>
          )}

          {ROLE_GROUPS.map((group, i) => (
            <details key={group.id} open={i < 2} className="rounded border border-surface-700 px-3">
              <summary className="min-h-[44px] flex items-center cursor-pointer text-sm font-semibold text-ink">{tr(group.label)}</summary>
              <div className="pb-2">
                {group.roles.map(role => (
                  <ColorRow key={role.id} label={tr(role.label)} value={draft[mode][role.id]} original={OG[mode][role.id]}
                    onChange={hex => setColor(role.id, hex)} />
                ))}
              </div>
            </details>
          ))}
          <p className="text-xs text-surface-400">{tr('Fehlerfarbe und Notaus sind fest und lassen sich nicht ändern.')}</p>

          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-primary" onClick={save}>{tr('Theme speichern')}</button>
            <HoldButton onConfirm={close} targetKey={draft.id} hint={tr('Die nicht gespeicherten Änderungen gehen verloren.')} className="btn btn-hold">
              {tr('Verwerfen')}
            </HoldButton>
          </div>
        </div>
      )}
    </div>
  )
}
