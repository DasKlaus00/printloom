/* KI-Zugriff (MCP): Betriebsart, Schlüssel und Anleitung. Der Server steht in
   backend/app/routers/mcp.py. Der Schlüssel kommt genau einmal vom Server und bleibt nur
   im Speicher dieser Seite. */
import React, { useCallback, useEffect, useState } from 'react'
import { apiError } from '../services/apiError'
import { mcpService } from '../services/api'
import { mcpSetup } from '../services/mcpSetup'
import { useLanguage } from '../services/i18n'
import { pushToast } from '../services/toast'
import BusyButton from './BusyButton'
import GlideTabs from './GlideTabs'
import HoldButton from './HoldButton'

function Snippet({ label, text }) {
  const { tr } = useLanguage()
  const copy = async () => {
    try {
      // Über http://<IP> gibt es keine Zwischenablage: dann von Hand markieren.
      await navigator.clipboard.writeText(text)
      pushToast(tr('Kopiert'), 'success')
    } catch {
      pushToast(tr('Kopieren nicht möglich — Text antippen und von Hand kopieren'), 'error')
    }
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

export default function AiAccess() {
  const { tr } = useLanguage()
  const [cfg, setCfg] = useState(null)
  const [key, setKey] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try { setCfg((await mcpService.getAccess()).data); setError('') } catch (e) { setError(apiError(e)) }
  }, [])
  useEffect(() => { load() }, [load])

  const setMode = async (mode) => {
    try { setCfg((await mcpService.setMode(mode)).data) } catch (e) { pushToast(apiError(e), 'error') }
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
    <div className="card p-4 space-y-3">
      <h2 className="text-[15px] font-semibold text-surface-100">{tr('KI-Zugriff (MCP)')}</h2>
      <p className="text-[11px] text-surface-500">
        {tr('Verbindet Claude Code und andere KI-Programme mit Printloom: Status, Warteschlange, Regal und Kamera lesen, Druckdateien hochladen und einreihen, Farm starten und anhalten.')}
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
          <GlideTabs label={tr('KI-Zugriff (MCP)')} value={cfg.mode} onChange={setMode} className="!flex w-full [&>button]:flex-1"
            options={[
              { id: 'off', label: tr('Aus') },
              { id: 'read', label: tr('Nur lesen') },
              { id: 'control', label: tr('Lesen und steuern') },
            ]} />
          {cfg.mode === 'control' && (
            <p className="text-[12px] text-amber-300 bg-amber-500/10 border border-amber-500/40 rounded px-3 py-2">
              {tr('Die KI kann jetzt Drucke starten und die Farm fahren lassen. Es gelten dieselben Sperren wie in der Oberfläche. Einen Notaus lösen oder bestätigen, dass Greifer und Druckbett leer sind, kannst nur du.')}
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
  )
}
