import React, { useState, useEffect, useCallback } from 'react'
import { apiError } from '../services/apiError'
import { onlineService, systemService } from '../services/api'
import { useLanguage } from '../services/i18n'
import { timeAgo } from '../services/timeAgo'
import Sheet from './Sheet'
import Switch from './Switch'
import Icon from './Icon'

/* ── Online-Dienste (Opt-in) ─────────────────────────────────────────────────
   Printloom verbindet sich NIE ungefragt nach außen. Hier schaltet der Nutzer
   einzelne Funktionen frei; vor der ersten Aktivierung kommt ein Hinweis, dass
   dabei ein Server AUSSERHALB des eigenen Netzwerks kontaktiert wird.
   Bibliotheks-Inhalte werden immer erst als VORSCHAU gezeigt und nur auf Klick
   übernommen — Sequenzen bewegen Hardware. */

const FEATURES = [
  { key: 'update_check', label: 'Update-Prüfung im Internet',
    desc: 'Prüft bei GitHub, ob eine neuere Printloom-Version da ist. Aus = Printloom prüft nichts von allein; du kannst jederzeit von Hand prüfen.' },
  { key: 'notices',      label: 'Bekannte Probleme & Hinweise',
    desc: 'Lädt Warnungen zur laufenden Version (z. B. „Fehler in 1.0.158"), damit du von Fehlern erfährst, ohne auf ein Update zu warten.' },
  { key: 'library',      label: 'Sprachpakete & Bibliothek',
    desc: 'Katalog mit Sprachpaketen, Drucker-Profilen und Sequenzen. Wird nur angezeigt — übernommen erst nach deiner Bestätigung.' },
]

const SEV_STYLE = {
  critical: 'border-red-800/60 bg-red-950/25 text-red-300',
  warning:  'border-amber-800/60 bg-amber-950/20 text-amber-300',
  info:     'border-surface-700 bg-surface-900/40 text-surface-300',
}
const SEV_ICON = { critical: <Icon name="ban" size={11} />, warning: '⚠', info: 'ℹ' }

export default function OnlineServices({ setCurrentPage }) {
  const { tr } = useLanguage()
  const [cfg, setCfg]         = useState(null)
  const [busy, setBusy]       = useState(false)
  const [askConsent, setAsk]  = useState(null)   // { feature } — Dialog vor der ersten Aktivierung
  const [notices, setNotices] = useState(null)
  const [library, setLibrary] = useState(null)   // nur für die Anzahl-Anzeige
  const [msg, setMsg]         = useState(null)   // { text, err }

  const load = useCallback(async () => {
    try { setCfg((await onlineService.getSettings()).data) } catch { setCfg(null) }
  }, [])
  useEffect(() => { load() }, [load])

  const loadNotices = useCallback(async (refresh) => {
    try { setNotices((await onlineService.getNotices(refresh)).data) } catch { /* leise */ }
  }, [])
  const loadLibrary = useCallback(async () => {
    try { setLibrary((await onlineService.getLibrary()).data) } catch { /* leise */ }
  }, [])

  useEffect(() => { if (cfg?.consented && cfg?.notices) loadNotices(false) }, [cfg?.consented, cfg?.notices, loadNotices])
  useEffect(() => { if (cfg?.consented && cfg?.library) loadLibrary() }, [cfg?.consented, cfg?.library, loadLibrary])

  const save = async (patch) => {
    setBusy(true); setMsg(null)
    try {
      setCfg((await onlineService.saveSettings(patch)).data)
    } catch (e) {
      setMsg({ text: apiError(e), err: true })
    } finally { setBusy(false) }
  }

  // Einschalten einer Funktion: ohne Zustimmung erst den Hinweis zeigen.
  const toggleFeature = (key) => {
    const turningOn = !cfg?.[key]
    if (turningOn && !cfg?.consented) { setAsk({ feature: key }); return }
    save({ [key]: turningOn })
  }

  const acceptConsent = () => {
    const f = askConsent?.feature
    setAsk(null)
    save({ consented: true, ...(f ? { [f]: true } : {}) })
  }

  const revoke = async () => {
    await save({ consented: false })
    setNotices(null); setLibrary(null)
    try { await onlineService.clearCache() } catch { /* egal */ }
    setMsg({ text: tr('Verbindung abgelehnt — alle Online-Funktionen aus, Zwischenspeicher gelöscht.'), err: false })
  }

  if (!cfg) {
    return (
      <div className="card p-4">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Online-Dienste')}</h2>
        <p className="text-[11px] text-surface-600 mt-2">{tr('Lade …')}</p>
      </div>
    )
  }

  const anyOn = cfg.consented && FEATURES.some(f => cfg[f.key])

  return (
    <div className="card p-4 space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-[15px] font-semibold text-surface-100">{tr('Online-Dienste')}</h2>
          <p className="text-[11px] text-surface-500 mt-1">
            {tr('Alles freiwillig. Ist hier nichts eingeschaltet, verbindet sich Printloom mit KEINEM Server außerhalb deines Netzwerks — die App funktioniert vollständig offline.')}
          </p>
        </div>
        <span className={`text-[10px] px-2 py-0.5 rounded shrink-0 ${anyOn ? 'bg-blue-950/50 text-blue-300' : 'bg-surface-800 text-surface-400'}`}>
          {anyOn ? tr('teilweise aktiv') : tr('komplett aus')}
        </span>
      </div>

      {/* Einzelschalter */}
      <div className="space-y-2 pt-1 border-t border-surface-700">
        {FEATURES.map(f => (
          <label key={f.key} className="flex items-start gap-2.5 min-h-[44px] cursor-pointer">
            <Switch on={!!cfg[f.key]} disabled={busy} onChange={() => toggleFeature(f.key)} label={tr(f.label)} />
            <span className="min-w-0">
              <span className={`block text-[12px] ${cfg[f.key] ? 'text-surface-200' : 'text-surface-400'}`}>{tr(f.label)}</span>
              <span className="block text-[10px] text-surface-600 leading-relaxed">{tr(f.desc)}</span>
            </span>
          </label>
        ))}
      </div>

      {cfg.consented && (
        <div className="flex items-center gap-2 flex-wrap pt-1 border-t border-surface-700">
          <span className="text-[10px] text-surface-600">
            {tr('Server')}: <span className="font-mono text-surface-500">{cfg.server_url}</span>
          </span>
          <button onClick={revoke} disabled={busy}
            className="btn btn-ghost btn-sm ml-auto">
            {tr('Verbindung widerrufen & Zwischenspeicher löschen')}
          </button>
        </div>
      )}

      {/* Bekannte Probleme */}
      {cfg.consented && cfg.notices && (
        <div className="pt-2 border-t border-surface-700 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[11px] font-medium text-surface-300">
              {tr('Hinweise zu Version {0}', notices?.version || '—')}
            </p>
            <div className="flex items-center gap-2">
              <span className="text-[10px] text-surface-600">{tr('Stand')}: {timeAgo(notices?.fetched_at, tr)}</span>
              <button onClick={() => loadNotices(true)} className="btn btn-ghost btn-sm">{tr('⟳ prüfen')}</button>
            </div>
          </div>
          {notices?.error && <p className="text-[10px] text-amber-400">{tr('Abruf fehlgeschlagen')}: {notices.error}</p>}
          {notices && !notices.notices?.length && !notices.error && (
            <p className="text-[10px] text-emerald-400/90">{tr('✓ Keine bekannten Probleme für diese Version.')}</p>
          )}
          {notices?.notices?.map(n => (
            <div key={n.id} className={`rounded-lg border px-3 py-2 ${SEV_STYLE[n.severity] || SEV_STYLE.info}`}>
              <p className="text-[11px] font-medium">{SEV_ICON[n.severity] || 'ℹ'} {n.title}</p>
              {n.text && <p className="text-[10px] opacity-90 mt-0.5 leading-relaxed">{n.text}</p>}
              {n.url && (
                <a href={n.url} target="_blank" rel="noopener noreferrer"
                  className="text-[10px] underline opacity-80 hover:opacity-100">{tr('Mehr dazu')}</a>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Bibliothek: eigener Tab (Autor/Version/Beschreibung + Vorschau) — hier nur
          der Verweis, damit es nicht zwei Ansichten für dasselbe gibt. */}
      {cfg.consented && cfg.library && (
        <div className="pt-2 border-t border-surface-700 flex items-center justify-between gap-3">
          <p className="text-[10px] text-surface-500 min-w-0">
            {tr('Bibliothek freigeschaltet — Einträge mit Autor, Version und Vorschau findest du im Tab „Bibliothek".')}
            {library?.items?.length ? ' ' + tr('({0} Einträge)', library.items.length) : ''}
          </p>
          <button onClick={() => setCurrentPage?.('library')}
            className="btn-secondary text-xs shrink-0">{tr('Bibliothek öffnen →')}</button>
        </div>
      )}

      {/* Diagnose-Paket — rein lokal, kein Upload */}
      <div className="pt-2 border-t border-surface-700 space-y-1">
        <div className="flex items-center justify-between gap-2">
          <p className="text-[11px] font-medium text-surface-300">{tr('Diagnose-Paket (Support)')}</p>
          <a href={systemService.diagnosticsUrl()} download
            className="btn-secondary text-[11px] shrink-0">{tr('⤓ Herunterladen')}</a>
        </div>
        <p className="text-[10px] text-surface-600 leading-relaxed">
          {tr('ZIP mit Konfiguration, Geometrie, Sequenzen, Versions-Infos und den letzten Log-Zeilen — für die Fehlersuche zum Verschicken. Access-Codes, Tokens und Passwörter sind NICHT enthalten, Druckdateien und Kamerabilder auch nicht. Es wird nichts automatisch verschickt: die Datei landet nur in deinem Download-Ordner.')}
        </p>
      </div>

      {msg && <p className={`text-[11px] ${msg.err ? 'text-red-400' : 'text-emerald-400'}`}>{msg.text}</p>}

      {/* ── Hinweis-Dialog VOR der ersten Aktivierung ── */}
      {askConsent && (
        <Sheet title={tr('⚠ Verbindung nach außen bestätigen')} onClose={() => setAsk(null)}
          footer={<button type="button" onClick={acceptConsent} className="btn btn-primary">{tr('Verstanden — verbinden')}</button>}>
          <div className="space-y-3">
            <p className="text-[12px] text-surface-300 leading-relaxed">
              {tr('Damit verbindet sich Printloom mit einem Server AUSSERHALB deines Netzwerks:')}
            </p>
            <p className="font-mono text-[12px] text-blue-300 bg-surface-950/60 border border-surface-700 rounded px-2 py-1">
              {cfg.server_url}
            </p>
            <ul className="text-[11px] text-surface-400 space-y-1 list-disc pl-5 leading-relaxed">
              <li>{tr('Es werden nur Daten ABGERUFEN (lesende Anfragen).')}</li>
              <li>{tr('Es werden KEINE Drucker-Daten, Dateinamen, Zugangsdaten oder Nutzungsstatistiken gesendet.')}</li>
              <li>{tr('Der Abruf läuft über den Printloom-Server, nicht über deinen Browser.')}</li>
              <li>{tr('Alles wird lokal zwischengespeichert und funktioniert danach auch offline.')}</li>
              <li>{tr('Du kannst das jederzeit wieder abschalten und den Zwischenspeicher löschen.')}</li>
            </ul>
            <p className="text-[10px] text-amber-400/90">
              {tr('Die Update-Prüfung geht zusätzlich an GitHub (github.com / ghcr.io), da dort die Versionen liegen.')}
            </p>
          </div>
        </Sheet>
      )}

    </div>
  )
}
