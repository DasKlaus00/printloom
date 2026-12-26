/* KI-Zugriff (MCP): Betriebsart, Schlüssel, Anleitung und Rechte je Bereich (eigene Seite
   seit v1.1.96, vorher in System). Der Server steht in backend/app/routers/mcp.py und setzt
   die Rechte durch. Der Schlüssel kommt genau einmal vom Server und bleibt nur im Speicher
   dieser Seite. */
import React, { useCallback, useState } from 'react'
import { apiError } from '../services/apiError'
import { mcpService } from '../services/api'
import { copyText } from '../services/clipboard'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { mcpSetup } from '../services/mcpSetup'
import { useLanguage } from '../services/i18n'
import { pushToast } from '../services/toast'
import { AREA_TEXT, LEVELS, effective } from '../services/aiRights'
import BedCheck from '../components/BedCheck'
import BusyButton from '../components/BusyButton'
import GlideTabs from '../components/GlideTabs'
import HoldButton from '../components/HoldButton'
import PageHeader from '../components/PageHeader'

function Snippet({ label, text }) {
  const { tr } = useLanguage()
  const copy = async () => {
    if (await copyText(text)) pushToast(tr('Kopiert'), 'success')
    else pushToast(tr('Kopieren nicht möglich — Text antippen und von Hand kopieren'), 'error')
  }
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] text-surface-400">{label}</span>
        <button type="button" onClick={copy} className="btn btn-ghost btn-sm">{tr('Kopieren')}</button>
      </div>
      <pre className="select-all whitespace-pre-wrap break-all font-mono text-[11px] text-surface-200 bg-surface-900 border border-surface-700 rounded px-3 py-2">{text}</pre>
    </div>
  )
}

/* Eine Zeile je Bereich, eine Spalte je Stufe. Echte Radioknöpfe: Pfeiltasten und
   Vorlesen gehen ohne eigenes Zutun, und die ganze Zelle ist Trefferfläche. */
function RightsTable({ rights, mode, onChange }) {
  const { tr } = useLanguage()
  return (
    <div className="card p-0 overflow-hidden">
      <div className="p-4 space-y-1">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Rechte der KI')}</h2>
        <p className="text-[12px] text-surface-400">
          {tr('Gesperrt: Die KI sieht den Bereich nicht. Lesen: Sie darf nachsehen. Ändern: Sie darf auch eingreifen, das schließt Lesen ein. Änderungen gelten sofort.')}
        </p>
        {mode === 'read' && (
          <p className="text-[12px] text-amber-300">{tr('Oben ist „Nur lesen“ gewählt: „Ändern“ wirkt erst mit „Lesen und steuern“.')}</p>
        )}
      </div>
      <table className="w-full table-fixed text-sm">
        <thead>
          <tr className="text-[12px] text-surface-400 border-y border-surface-700">
            <th scope="col" className="text-left font-medium px-4 py-2">{tr('Bereich')}</th>
            {LEVELS.map(l => <th key={l.id} scope="col" className="w-[4.6rem] sm:w-28 font-medium py-2 text-[11px] sm:text-[12px]">{tr(l.label)}</th>)}
          </tr>
        </thead>
        <tbody>
          {rights.map(r => {
            const text = AREA_TEXT[r.area]
            const name = text ? tr(text.title) : r.area
            const now = effective(r, mode)
            return (
              <tr key={r.area} className="border-b border-surface-700 last:border-0">
                <th scope="row" className="text-left font-normal px-4 py-2.5 align-top">
                  <span className="block font-medium text-surface-100">{name}</span>
                  {text && <span className="block text-[12px] text-surface-400">{tr(text.desc)}</span>}
                </th>
                {LEVELS.map(l => (
                  <td key={l.id} className={`p-0 h-px ${r.level === l.id && now === l.id && l.id !== 'none' ? 'bg-emerald-950' : ''}`}>
                    {r.levels.includes(l.id) ? (
                      <label className={`flex items-center justify-center h-full min-h-[44px] cursor-pointer ${mode === 'read' && l.id === 'write' ? 'opacity-50' : ''}`}>
                        <input type="radio" name={`ai-right-${r.area}`} checked={r.level === l.id}
                          aria-label={`${name}: ${tr(l.label)}`} onChange={() => onChange(r.area, l.id)} />
                      </label>
                    ) : <span className="flex justify-center text-surface-500" aria-hidden="true">–</span>}
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function AiAccess() {
  const { tr } = useLanguage()
  const [cfg, setCfg] = useState(null)
  const [key, setKey] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try { setCfg((await mcpService.getAccess()).data); setError('') } catch (e) { setError(apiError(e)) }
  }, [])
  useAutoRefresh(load, 0)      // auch beim Wiederkommen: Ein zweites Gerät kann Rechte geändert haben

  const setMode = async (mode) => {
    try { setCfg((await mcpService.setMode(mode)).data) } catch (e) { pushToast(apiError(e), 'error') }
  }
  const setRight = async (area, level) => {
    const show = (l) => setCfg(c => ({ ...c, rights: c.rights.map(r => (r.area === area ? { ...r, level: l } : r)) }))
    const before = cfg.rights.find(r => r.area === area).level
    show(level)
    try { await mcpService.setRights({ [area]: level }) } catch (e) {
      show(before); pushToast(apiError(e), 'error')
      load()      // ging nur die Antwort verloren, gilt das neue Recht: den echten Stand zeigen
    }
  }
  const createKey = async () => {
    setBusy(true)
    try {
      const { key: fresh, ...rest } = (await mcpService.newKey()).data
      setKey(fresh); setCfg(rest)
    } catch (e) { pushToast(apiError(e), 'error') } finally { setBusy(false) }
  }

  const setup = mcpSetup(key)
  return (
    <div className="space-y-4">
    <PageHeader title={tr('KI-Zugriff')} subtitle={tr('Claude Code und andere KI-Programme verbinden und festlegen, was sie dürfen.')} />
    <div className="card p-4 space-y-3">
      <h2 className="text-[15px] font-semibold text-surface-100">{tr('Verbindung (MCP)')}</h2>
      <p className="text-[11px] text-surface-500">
        {tr('Verbindet Claude Code und andere KI-Programme mit Printloom: Status, Warteschlange, Regal und Kamera lesen, Druckdateien hochladen und einreihen, Ordner anlegen, Dateien verschieben, Farm starten und anhalten.')}
      </p>
      <p className="text-[11px] text-surface-400">
        {tr('Was die KI abfragt (auch Dateinamen, Log und Kamerabild), geht an den Anbieter deines KI-Programms. Printloom selbst baut dafür keine Verbindung ins Internet auf.')}
      </p>
      {error && (
        <div className="flex items-center gap-3">
          <p className="text-[12px] text-red-400">{error}</p>
          <button type="button" onClick={load} className="btn btn-ghost btn-sm">{tr('Erneut versuchen')}</button>
        </div>
      )}
      {cfg && (
        <>
          <GlideTabs label={tr('KI-Zugriff')} value={cfg.mode} onChange={setMode} className="!flex w-full [&>button]:flex-1"
            options={[
              { id: 'off', label: tr('Aus') },
              { id: 'read', label: tr('Nur lesen') },
              { id: 'control', label: tr('Lesen und steuern') },
            ]} />
          {cfg.mode === 'control' && (
            <p className="text-[12px] text-amber-300 bg-amber-500/10 border border-amber-500/40 rounded px-3 py-2">
              {tr('Die KI kann jetzt Drucke starten und die Farm fahren lassen. Es gelten dieselben Sperren wie in der Oberfläche. Einen Notaus lösen oder den Greifer als leer bestätigen kannst nur du. Das Druckbett darf sie nur freigeben, wenn du es unten erlaubst.')}
            </p>
          )}
          {cfg.mode !== 'off' && (
            <div className="space-y-3 pt-2 border-t border-surface-700">
              {cfg.has_key ? (
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <span className="text-[12px] text-surface-300">{tr('Schlüssel endet auf …{0}', cfg.key_end)}</span>
                  <HoldButton onConfirm={createKey} targetKey={cfg.key_end}
                    hint={tr('Der bisherige Schlüssel gilt danach nicht mehr. Verbundene Programme brauchen den neuen.')}>
                    {tr('Neuen Schlüssel erzeugen')}
                  </HoldButton>
                </div>
              ) : (
                <BusyButton busy={busy} onClick={createKey} className="btn btn-primary btn-sm">{tr('Schlüssel erzeugen')}</BusyButton>
              )}
              {key && (
                <p className="text-[12px] text-surface-200">
                  {tr('Der Schlüssel steht in den Texten unten und ist nur jetzt zu sehen. Wer ihn hat, kann Printloom über die KI bedienen.')}
                </p>
              )}
              {cfg.has_key && (
                <>
                  <Snippet label={tr('Claude Code: im Terminal ausführen')} text={setup.command} />
                  <Snippet label={tr('Andere KI-Programme (Streamable HTTP)')} text={setup.json} />
                  {!key && <p className="text-[11px] text-surface-500">{tr('<KEY> durch deinen Schlüssel ersetzen.')}</p>}
                  <p className="text-[11px] text-surface-500">
                    {tr('Das KI-Programm muss Printloom unter dieser Adresse direkt erreichen. Hinter einer Anmeldung wie authentik die Adresse im Heimnetz nehmen.')}
                  </p>
                </>
              )}
            </div>
          )}
        </>
      )}
    </div>
    {cfg && cfg.mode !== 'off' && (
      <>
        <RightsTable rights={cfg.rights} mode={cfg.mode} onChange={setRight} />
        <BedCheck />
        <p className="text-[12px] text-surface-400">
          {tr('Die Rechte gelten für den Zugriff mit dem Schlüssel. Ein KI-Programm, das auf deinem Rechner selbst Befehle ausführt, könnte Printloom im Heimnetz auch ohne Schlüssel ansprechen, solange keine Anmeldung davor sitzt.')}
        </p>
      </>
    )}
    </div>
  )
}
