import React, { useState, useEffect, useCallback, useRef } from 'react'
import PageHeader from '../components/PageHeader'
import { withBase } from '../services/basePath'
import { apiError, apiDetail } from '../services/apiError'
import HoldButton from '../components/HoldButton'
import GlideTabs from '../components/GlideTabs'
import Maintenance from '../components/Maintenance'
import Nightly from '../components/Nightly'
import { systemService, healthService, pushService } from '../services/api'
import SetupHealth from '../components/SetupHealth'
import OnlineServices from '../components/OnlineServices'
import DataFiles from '../components/DataFiles'
import { pushSupported, pushUnsupportedReason, isSubscribed, syncSubscription, subscribe as pushSubscribe, unsubscribe as pushUnsubscribe } from '../services/push'
import { VERSION } from '../version'
import { THEMES, getTheme, applyTheme } from '../services/theme'
import ThemeEditor from '../components/ThemeEditor'
import InstallApp from '../components/InstallApp'
import { activeTheme } from '../services/customTheme'
import { ThemeIcon } from '../components/ThemeToggle'
import { useLanguage, setLanguage, availableLanguages } from '../services/i18n'
import { getHoldMode, setHoldMode } from '../services/hold'
import Switch from '../components/Switch'
import { updateFailed } from '../services/updateOutcome'
import { CHANGELOG } from '../changelog'
import Icon from '../components/Icon'
import BusyButton from '../components/BusyButton'

function ThemePicker() {
  const { tr } = useLanguage()
  const [theme, setTheme] = useState(getTheme())
  const pick = (id) => { applyTheme(id); setTheme(id) }
  // Der Umschalter oben rechts stellt dasselbe ein — mitziehen.
  useEffect(() => {
    const sync = () => setTheme(getTheme())
    window.addEventListener('printloom:themeChanged', sync)
    return () => window.removeEventListener('printloom:themeChanged', sync)
  }, [])
  // Vorschau je Thema: Seite · Block · Akzent (feste Farben, damit man sieht,
  // wie es aussieht, BEVOR man umschaltet). Bei eigenen Farben deren Werte.
  const own = activeTheme()
  const PREVIEW = {
    light: own ? [own.light.frame, own.light.paper, own.light.cta] : ['#dfdfd8', '#fcfcf7', '#303e34'],
    dark:  own ? [own.dark.frame, own.dark.paper, own.dark.cta] : ['#191e1a', '#222922', '#cde2d2'],
  }
  return (
    <div className="card space-y-3">
      <h2 className="section-label mb-0">{tr('Darstellung')}</h2>
      <p className="text-xs text-surface-400">{tr('Farbschema der Oberfläche. Wird auf diesem Gerät gespeichert.')}</p>
      <div className="grid grid-cols-3 gap-3 max-w-md">
        {THEMES.map(t => {
          const [page, block, accent] = PREVIEW[t.id] ?? PREVIEW.light
          return (
            <button
              key={t.id}
              onClick={() => pick(t.id)}
              className={`flex flex-col gap-2 p-2 rounded border text-sm transition-colors ${
                theme === t.id
                  ? 'border-cta bg-select text-ink font-semibold'
                  : 'border-surface-700 bg-surface-800 text-surface-300 hover:border-surface-600'
              }`}
              aria-pressed={theme === t.id}
            >
              {t.id === 'auto' ? (
                <span className="flex h-10 rounded-sm overflow-hidden border border-surface-700">
                  <span className="flex-1" style={{ background: PREVIEW.light[0] }} />
                  <span className="flex-1" style={{ background: PREVIEW.dark[0] }} />
                </span>
              ) : (
                <span className="h-10 rounded-sm border border-surface-700 p-1.5 flex items-start" style={{ background: page }}>
                  <span className="flex-1 h-full rounded-sm border-l-[3px]" style={{ background: block, borderLeftColor: accent }} />
                </span>
              )}
              <span className="inline-flex items-center justify-center gap-1.5"><ThemeIcon id={t.id} /> {tr(t.label)}</span>
            </button>
          )
        })}
      </div>
      <ThemeEditor />
      <LanguagePicker />
      <HoldModePicker />
    </div>
  )
}

/* Die Sprachwahl steht auch unten in der Leiste — dort aber nur, wenn die Leiste breit ist. */
function LanguagePicker() {
  const { tr, lang } = useLanguage()
  return (
    <div className="border-t border-surface-700 pt-3 max-w-md">
      <label className="label" htmlFor="system-lang">{tr('Sprache')}</label>
      <select id="system-lang" className="input" value={lang} onChange={e => setLanguage(e.target.value)}>
        {availableLanguages().map(l => <option key={l.code} value={l.code}>{l.name}</option>)}
      </select>
    </div>
  )
}

/* Alternative zum Halten für alle, die nicht lange drücken können (Design 06, M07). */
function HoldModePicker() {
  const { tr } = useLanguage()
  const [mode, setMode] = useState(getHoldMode)
  const label = tr('Zweimal aktivieren statt halten')
  return (
    <div className="border-t border-surface-700 pt-3 flex items-center justify-between gap-4 max-w-md">
      <div>
        <p className="text-sm text-ink">{label}</p>
        <p className="text-xs text-surface-400">{tr('Für Löschen, Stoppen und Fahrten. Wird auf diesem Gerät gespeichert.')}</p>
      </div>
      <Switch label={label} on={mode === 'twice'} onChange={on => { setHoldMode(on ? 'twice' : 'hold'); setMode(getHoldMode()) }} />
    </div>
  )
}

function PushNotifications() {
  const { tr } = useLanguage()
  const [supported]   = useState(pushSupported())
  const [reason]      = useState(pushUnsupportedReason())
  const [available, setAvailable] = useState(null) // server-side push deps present?
  const [subscribed, setSubscribed] = useState(false)
  const [busy, setBusy]   = useState(false)
  const [msg, setMsg]     = useState(null)

  useEffect(() => {
    pushService.getStatus().then(r => setAvailable(r.data.available)).catch(() => setAvailable(false))
    isSubscribed().then(sub => {
      setSubscribed(sub)
      // If the browser already holds a subscription, make sure the backend knows
      // it too (heals a desync that otherwise makes "Test" report 0 devices).
      if (sub) syncSubscription().catch(() => {})
    }).catch(() => {})
  }, [])

  const flash = (text, ok = true) => { setMsg({ text, ok }); setTimeout(() => setMsg(null), 5000) }

  const enable = async () => {
    setBusy(true)
    try { await pushSubscribe(); setSubscribed(true); flash(tr('Push aktiviert — du bekommst jetzt Benachrichtigungen')) }
    catch (e) { flash(e.message || tr('Aktivierung fehlgeschlagen'), false) }
    finally { setBusy(false) }
  }
  const disable = async () => {
    setBusy(true)
    try { await pushUnsubscribe(); setSubscribed(false); flash(tr('Push deaktiviert')) }
    catch (e) { flash(e.message || tr('Fehler'), false) }
    finally { setBusy(false) }
  }
  const test = async () => {
    setBusy(true)
    try {
      // Ensure THIS device's subscription is registered server-side before testing,
      // so a desync doesn't make the test silently hit 0 devices.
      await syncSubscription().catch(() => {})
      const r = await pushService.test()
      const d = r.data
      if (d.disabled) {
        flash(tr('Server-Push nicht verfügbar (Abhängigkeiten fehlen)'), false)
      } else if ((d.total ?? 0) === 0) {
        flash(tr('Kein Gerät registriert — auf diesem Gerät „Push aktivieren" erneut antippen (über HTTPS).'), false)
      } else if (d.sent > 0) {
        flash(tr('Test gesendet ({0} Gerät(e))', d.sent))
      } else {
        // Device(s) registered but delivery failed — surface the real reason.
        const why = (d.errors && d.errors.length) ? d.errors.join(' · ') : tr('unbekannter Fehler')
        flash(tr('Zustellung an {0} Gerät(e) fehlgeschlagen — {1}', d.total, why), false)
      }
    } catch { flash(tr('Test fehlgeschlagen'), false) }
    finally { setBusy(false) }
  }

  return (
    <div className="card p-6 space-y-4">
      <h2 className="text-[15px] font-semibold text-surface-100">{tr('Push-Benachrichtigungen')}</h2>
      <p className="text-xs text-surface-500">
        {tr('Erhalte auf diesem Gerät Push-Meldungen bei „fertig / Fehler / Eingriff nötig" — auch als Home-Screen-App (iOS 16.4+).')}
      </p>

      {msg && (
        <div className={`px-3 py-2 rounded-lg text-xs border ${msg.ok ? 'bg-emerald-950/40 border-emerald-800 text-emerald-300' : 'bg-red-950/40 border-red-800 text-red-300'}`}>
          {msg.text}
        </div>
      )}

      {!supported ? (
        <p className="text-xs text-amber-400">{reason || tr('Dieser Browser/dieses Gerät unterstützt keine Web-Push-Benachrichtigungen.')}</p>
      ) : available === false ? (
        <p className="text-xs text-amber-400">{tr('Server-seitiger Push ist nicht verfügbar (Abhängigkeiten fehlen). Nach dem nächsten Image-Update aktiv.')}</p>
      ) : (
        <div className="flex gap-3 flex-wrap">
          {!subscribed ? (
            <BusyButton busy={busy} busyLabel={tr('Aktiviere…')} onClick={enable} disabled={busy} className="btn-primary text-sm disabled:opacity-50">{tr('Push aktivieren')}</BusyButton>
          ) : (
            <>
              <button onClick={test} disabled={busy} className="btn-secondary text-sm">{tr('Test senden')}</button>
              <button onClick={disable} disabled={busy} className="btn-secondary text-sm">{tr('Deaktivieren')}</button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

function waitForRestart() {
  return new Promise(resolve => {
    let wentOffline = false
    const deadline = setTimeout(resolve, 120000)
    const poll = setInterval(async () => {
      try {
        await healthService.check()
        if (wentOffline) {
          clearInterval(poll)
          clearTimeout(deadline)
          resolve()
        }
      } catch {
        wentOffline = true
      }
    }, 3000)
  })
}

export default function System({ onUpdateAvailable, onUpdatePhase, setCurrentPage }) {
  const { tr, lang } = useLanguage()
  const [info, setInfo]               = useState(null)
  const [checking, setChecking]       = useState(false)
  const [updating, setUpdating]       = useState(false)
  const [phase, setPhase]             = useState(null)
  const [error, setError]             = useState(null)
  // Der Kanal kommt vom Server (laufende Installation), nicht aus dem Browser: Bis
  // v1.1.63 stand er im localStorage, und ein anderer Browser stufte Beta zurück.
  // null = noch nicht geladen → der Server prüft den laufenden Kanal.
  const [channel, setChannel]         = useState(null)
  const [confirmUpdate, setConfirmUpdate] = useState(false)
  const [upToDate, setUpToDate]       = useState(false)
  const [downgrade, setDowngrade]     = useState(null)   // Antwort ZURUECKSTUFEN

  const [backupFeedback, setBackupFeedback] = useState(null)
  const importRef = useRef(null)
  // Zugangsdaten nur auf ausdrücklichen Wunsch ins Backup (seit v1.1.39).
  const [withSecrets, setWithSecrets] = useState(false)
  const [backupPw, setBackupPw]       = useState('')
  // Backup mit verschlüsselten Zugangsdaten wartet aufs Passwort.
  const [pendingImport, setPendingImport] = useState(null)
  const [importPw, setImportPw]       = useState('')

  // `force` = ausdrückliche Prüfung per Knopf. Ohne force respektiert das Backend
  // den Opt-in-Schalter „Update-Prüfung im Internet" und geht NICHT ins Netz.
  const checkVersion = useCallback(async (silent = false, force = false) => {
    if (!silent) setChecking(true)
    setError(null)
    try {
      const r = await systemService.getVersion(channel, force)
      setInfo(r.data)
      if (channel == null && r.data?.running_channel) setChannel(r.data.running_channel)
      onUpdateAvailable?.(r.data.update_available)
      // Auch nach einem Neuladen sichtbar: Das letzte Update hat nichts gewechselt.
      if (r.data?.update_result?.state === 'failed') {
        setError(tr('Letztes Update fehlgeschlagen — es läuft weiter Version {0}', r.data.current))
      }
    } catch {
      if (!silent) setError(tr('Versionscheck fehlgeschlagen — GitHub/Registry nicht erreichbar?'))
    } finally {
      if (!silent) setChecking(false)
    }
  }, [onUpdateAvailable, channel])

  useEffect(() => { checkVersion() }, [checkVersion])

  // Nach dem Neustart: Hat die Version gewechselt? Bis v1.1.60 hieß es immer „Fertig",
  // auch wenn der neue Container nicht startete und das alte Image zurückkam.
  const finishAfterRestart = async (before) => {
    await waitForRestart()
    let after = null
    try { after = (await systemService.getVersion(channel, false)).data } catch (e) {
      console.warn('Version nach dem Neustart nicht lesbar:', e?.message || e)
    }
    if (updateFailed(before, info, after)) {
      setPhase(null)
      setError(tr('Neu gestartet, Version unverändert — Update fehlgeschlagen?'))
      onUpdatePhase?.(null)
      return
    }
    setPhase('done')
    onUpdatePhase?.('done')
    setTimeout(() => window.location.reload(), 2500)
  }

  // Wechsel auf einen Kanal mit älterer Version: Der Server antwortet 409 ZURUECKSTUFEN.
  // Dann geschieht nichts weiter, bis die Taste „Zurückstufen“ gehalten wurde (force).
  const triggerWithDowngradeCheck = async (force) => {
    try {
      return await systemService.triggerUpdate(channel, force)
    } catch (e) {
      const d = apiDetail(e)
      if (force || e.response?.status !== 409 || d?.error !== 'ZURUECKSTUFEN') throw e
      setDowngrade(d)
      return null
    }
  }

  const triggerUpdate = async (force = false) => {
    setDowngrade(null)
    setUpdating(true)
    setPhase('running')
    setError(null)
    setUpToDate(false)
    onUpdatePhase?.('running')
    try {
      // Native Desktop-App: der Server lädt den Installer und startet ihn; die App
      // wird vom Installer geschlossen → NICHT auf Neustart warten / neu laden.
      if (info?.runtime === 'native') {
        const r = await triggerWithDowngradeCheck(force)
        if (!r) { setPhase(null); onUpdatePhase?.(null); return }
        if (r.data?.reason === 'up_to_date') {
          setPhase(null)
          setUpToDate(true)
          onUpdatePhase?.(null)   // sonst bliebe das Vollbild „Update läuft…“ bis F5
          return
        }
        setPhase('native-launched')
        onUpdatePhase?.(null)
        return
      }
      if (!(await triggerWithDowngradeCheck(force))) { setPhase(null); onUpdatePhase?.(null); return }
      await finishAfterRestart(info?.current)
    } catch (e) {
      if (e.response) {
        // Backend answered with an error → the update did NOT start. Show the real
        // reason (e.g. private ghcr package, no Docker socket) instead of waiting.
        // Objekt-Details (z. B. {error, message}) nie direkt rendern — React stürzt sonst ab.
        const raw = e.response.data?.detail
        const detail = (typeof raw === 'string' ? raw : raw?.message) || tr('Fehler {0}', e.response.status)
        if (e.response.status === 501) {
          setPhase('manual')   // kein Docker-Socket → Befehl für die Kommandozeile zeigen
        } else {
          setPhase(null)
          setError(detail)
        }
        onUpdatePhase?.(null)
      } else {
        // No response = connection dropped because the container restarted mid-request.
        await finishAfterRestart(info?.current)
      }
    } finally {
      setUpdating(false)
    }
  }

  // secrets=true nur aus der Backup-Karte; das Backup vor dem Update bleibt ohne.
  const exportBackup = async (secrets = false) => {
    setBackupFeedback(null)
    try {
      const r = await systemService.exportBackup(
        secrets ? { include_secrets: true, password: backupPw || null } : null)
      const blob = new Blob([JSON.stringify(r.data, null, 2)], { type: 'application/json' })
      const url  = URL.createObjectURL(blob)
      const a    = document.createElement('a')
      a.href     = url
      a.download = `printloom-backup-${new Date().toISOString().split('T')[0]}${secrets ? '-zugangsdaten' : ''}.json`
      a.click()
      URL.revokeObjectURL(url)
      // Ausgelassene Abschnitte (unlesbare Ansichts-Einstellungen) nennt der Server.
      const fehlt = r.data?.skipped_sections
      setBackupFeedback({ ok: true, msg: fehlt?.length
        ? tr('Backup exportiert — ohne diese Abschnitte: {0}', fehlt.join(', ')) : tr('Backup exportiert') })
    } catch (e) {
      const detail = apiError(e, tr('unbekannter Fehler'))
      setBackupFeedback({ ok: false, msg: tr('Export fehlgeschlagen: {0}', detail) })
    } finally {
      setTimeout(() => setBackupFeedback(null), 4000)
    }
  }

  const SECRETS_STATE = {
    restored: tr('Zugangsdaten eingespielt.'),
    skipped:  tr('Zugangsdaten NICHT eingespielt (kein Passwort) — die vorhandenen bleiben.'),
    none:     tr('Das Backup enthält keine Zugangsdaten — die vorhandenen bleiben.'),
  }

  const restoreBackup = async (data, password) => {
    setBackupFeedback(null)
    try {
      const r = await systemService.importBackup(data, password)
      setPendingImport(null)
      setImportPw('')
      const ohne = r.data?.unmapped_printers || []
      // Hinweise des Servers (z. B. „Regal neu angelegt", übersprungene Schritte).
      const notes = r.data?.notes || []
      // Seit v1.1.62: Zugangsdaten, deren Adresse das Backup geändert hat, ohne sie
      // mitzubringen, verwirft der Server (sonst gingen sie an den neuen Rechner).
      const dropped = Object.entries(r.data?.secrets_dropped || {})
        .map(([dev, keys]) => `${dev}: ${keys.join(', ')}`)
      setBackupFeedback({ ok: true, msg: tr('Backup wiederhergestellt (v{0}, exportiert: {1})', data.current_version ?? '?', data.exported_at?.split('T')[0] ?? '?')
        + ' ' + (SECRETS_STATE[r.data?.secrets] ?? '')
        + (ohne.length ? ' ' + tr('Ohne passendes Gerät (Positionen im Drucker-Tab zuordnen): {0}.', ohne.join(', ')) : '')
        + (notes.length ? ' ' + notes.join(' · ') + '.' : '')
        + (dropped.length ? ' ' + tr('Zugangsdaten verworfen, weil sich die Adresse geändert hat (neu eingeben): {0}.', dropped.join('; ')) : '')
        + ' ' + tr('Die Seite lädt gleich neu.') })
      // Neu laden: Versteckt geöffnete Seiten (Drucker-Tab, Sequenz-Editor, Auto Farm)
      // halten noch ihre alte Kopie. Bis v1.1.50 schrieb etwa der Drucker-Tab beim
      // nächsten Speichern die alte Geometrie über die eben eingespielte.
      setTimeout(() => window.location.reload(), ohne.length || notes.length || dropped.length ? 9000 : 2500)
    } catch (err) {
      const detail = apiDetail(err)
      if (detail === 'BACKUP_PASSWORT_FALSCH') {
        setBackupFeedback({ ok: false, msg: tr('Passwort falsch — nichts eingespielt.') })
        return   // Eingabe offen lassen, damit man es nochmal versuchen kann
      }
      if (detail === 'KEIN_PRINTLOOM_BACKUP') {
        setPendingImport(null)
        setBackupFeedback({ ok: false, msg: tr('Das ist kein Printloom-Backup — nichts eingespielt.') })
        return
      }
      setPendingImport(null)
      setBackupFeedback({ ok: false, msg: tr('Import fehlgeschlagen: {0}', apiError(err)) })
    }
  }

  const handleImport = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setBackupFeedback(null)
    try {
      const data = JSON.parse(await file.text())
      // Nichts wird beim Wählen eingespielt: erst zeigen, was in der Datei steht.
      setImportPw('')
      setPendingImport({ data, name: file.name })
    } catch (err) {
      setPendingImport(null)
      setBackupFeedback({ ok: false, msg: err instanceof SyntaxError ? tr('Das ist kein Printloom-Backup — nichts eingespielt.') : tr('Import fehlgeschlagen: {0}', err.message ?? err) })
    } finally {
      e.target.value = ''
    }
  }

  const canUpdate = !updating && !checking
  const isBeta = channel === 'beta'
  const isNative = info?.runtime === 'native'   // native Desktop-App (Windows/macOS) statt Docker
  const isNativeLinux = info?.runtime === 'native-linux'   // nativer Linux-Dienst (systemd, ohne Docker)
  const latestVersion = isBeta ? info?.latest_version : info?.latest

  const switchChannel = (ch) => {
    setChannel(ch)
    setDowngrade(null)
    setInfo(null)
    setPhase(null)
    setError(null)
    setConfirmUpdate(false)
  }

  return (
    <div className="space-y-6">
      <PageHeader title={tr('System')} subtitle={tr('Darstellung, Versionsverwaltung & Updates')} />

      <ThemePicker />

      <InstallApp />

      {/* Setup-Assistent — sitzt hier statt in der Seitenleiste (einmalige Einrichtung) */}
      <div className="card p-4 space-y-2">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Einrichtung')}</h2>
        <div className="flex items-center justify-between gap-3">
          <p className="text-[11px] text-surface-500 min-w-0">
            {tr('Verbaute Komponenten, Drucker, OTTOeject, Regal und Kalibrierung in einem Durchlauf — daraus entsteht die Grundkonfiguration.')}
          </p>
          <button onClick={() => setCurrentPage?.('setup')}
            className="btn-secondary text-sm shrink-0">{tr('🧭 Setup-Assistent öffnen')}</button>
        </div>
      </div>

      {/* Diagnose-Seiten ohne Platz in der Seitenleiste (seit v1.1.77 hier verlinkt; vorher
          nur über die Adresse erreichbar). */}
      <div className="card p-4 space-y-2">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Diagnose')}</h2>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => setCurrentPage?.('diagnose')} className="btn-secondary text-sm">{tr('AMS-Diagnose')}</button>
          <button onClick={() => setCurrentPage?.('analyze')} className="btn-secondary text-sm">{tr('Datei-Analyse')}</button>
        </div>
        <p className="text-[11px] text-surface-500">
          {tr('AMS-Diagnose: was beim Senden an den Drucker passiert ist. Datei-Analyse: Inhalt einer Druckdatei (Filamente, Platten, Zeiten).')}
        </p>
        {/* Support-Bericht (seit v1.1.90): eine englische Textdatei mit Auswertung,
            Geräte-Steckbrief und Log — zum Verschicken bei Fehlern oder neuen Druckern. */}
        <div className="pt-2 border-t border-surface-700 space-y-1.5">
          <a href={systemService.supportReportUrl()} download className="btn btn-primary btn-sm">
            {tr('Support-Bericht herunterladen (Englisch)')}
          </a>
          <p className="text-[11px] text-surface-500">
            {tr('Eine Textdatei mit automatischer Fehlerprüfung, Geräte-Steckbrief und dem Log (Zeitstempel mit Zeitzone). Ohne Zugangsdaten; IP-Adressen und Seriennummern gekürzt. Printloom verschickt nichts — die Datei kannst du bei Problemen oder für einen neuen Drucker weitergeben.')}
          </p>
        </div>
      </div>

      {/* OrcaSlicer-Plugin — kommt vom Server, damit Plugin und Printloom zusammenpassen */}
      <div className="card p-4 space-y-2">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('OrcaSlicer-Plugin')}</h2>
        <div className="flex items-start justify-between gap-3">
          <p className="text-[11px] text-surface-500 min-w-0">
            {tr('Prüft Drucke direkt nach dem Slicen gegen deine Farm (Arm-Kollision, Regalhöhe, Spulen), schickt sie mit „Senden“ in die Warteschlange und zeigt Farm und Drucker in einem eigenen Tab in OrcaSlicer (ab 2.5).')}
          </p>
          <a href={withBase('/api/slicer/plugin')} download="printloom_orca.py"
            className="btn btn-secondary text-sm shrink-0">{tr('↓ Plugin herunterladen')}</a>
        </div>
        <ol className="list-decimal list-inside text-[11px] text-surface-500 space-y-0.5">
          <li>{tr('In OrcaSlicer: Plugins → „Lokales Plugin installieren“ → diese Datei.')}</li>
          <li>{tr('Im neuen Tab „Printloom“ die Adresse dieser Seite eintragen (hinter authentik: Benutzer + App-Passwort).')}</li>
          <li>{tr('Für „Senden“ und „Drucken“: Einstellungen → Entwickler → Experimentelle Funktionen → „Drucker-Agenten anstelle von Druck-Hosts verwenden“, dann im Drucker-Profil (Grundlegende Informationen → Erweiterte Einstellungen) als „Drucker-Agent“ „Printloom“ wählen.')}</li>
        </ol>
      </div>

      {/* Online-Dienste — Opt-in, standardmäßig alles aus */}
      <OnlineServices setCurrentPage={setCurrentPage} />

      <DataFiles />

      {/* Release-Kanal: Auswahl aus zwei benannten Möglichkeiten */}
      <div className="card p-4 space-y-3">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Release-Kanal')}</h2>
        <GlideTabs label={tr('Release-Kanal')} value={channel} onChange={switchChannel} className="!flex w-full [&>button]:flex-1"
          options={[
            { id: 'latest', label: 'Latest', title: tr('Stabil'), content: <>🏷️ Latest<span className="hidden sm:inline">· {tr('Stabil')}</span></> },
            { id: 'beta', label: 'Beta', title: tr('Entwicklung'), content: <>🧪 Beta<span className="hidden sm:inline">· {tr('Entwicklung')}</span></> },
          ]} />
        {/* Beta = Warnung „auf eigene Gefahr"; Latest = neutraler Hinweis */}
        {isBeta ? (
          <div className="flex items-start gap-2 bg-amber-500/10 border border-amber-500/40 rounded-lg px-3 py-2">
            <span className="text-amber-400 text-sm mt-0.5">⚠</span>
            <p className="text-amber-300 text-[11px] leading-relaxed">
              {tr('Beta ist NICHT stabil und kann Fehler enthalten — Nutzung auf eigene Gefahr. Vor dem Wechsel ein Backup exportieren.')}
              {!isNative && <>{' '}<span className="font-mono bg-amber-950/40 px-1 rounded">:beta</span></>}
            </p>
          </div>
        ) : (
          <p className="text-[11px] text-surface-600">{tr('Stabile Releases — empfohlen für den Produktivbetrieb.')}</p>
        )}
      </div>

      {/* Version card */}
      <div className="card p-6 space-y-5">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Version')}</h2>

        <div className="flex items-end gap-8">
          <div>
            <p className="text-xs text-surface-500 mb-1">{tr('Installiert')}</p>
            <p className="text-3xl font-mono font-bold text-surface-100">v{VERSION}</p>
          </div>
          {/* Beta: Version aus dem Image-Label (seit v1.1.39) — ältere Images haben
              keines, dann bleibt nur „beta". */}
          {latestVersion && (
            <div>
              <p className="text-xs text-surface-500 mb-1">{tr('Neueste')}</p>
              <p className={`text-3xl font-mono font-bold ${info.update_available ? 'text-amber-400' : 'text-emerald-400'}`}>
                v{latestVersion}
              </p>
            </div>
          )}
          {isBeta && (
            <div>
              <p className="text-xs text-surface-500 mb-1">{tr('Kanal')}</p>
              <p className="text-xl font-mono font-bold text-blue-400">beta</p>
            </div>
          )}
        </div>

        {/* Update status (both channels) */}
        {info && !['done', 'running'].includes(phase) && (() => {
          if (info.error)
            return (
              <div className="bg-surface-800 rounded-lg px-4 py-3">
                <p className="text-surface-400 text-xs">{info.error}</p>
              </div>
            )
          if (info.update_available)
            return (
              <div className="flex items-center gap-2 bg-amber-500/10 border border-amber-500/30 rounded-lg px-4 py-3">
                <span className="w-2 h-2 rounded-full bg-amber-400 flex-shrink-0" />
                <span className="text-amber-300 text-sm font-medium">
                  {isBeta && !latestVersion ? tr('Beta-Update verfügbar') : tr('Update verfügbar — v{0}', latestVersion)}
                </span>
              </div>
            )
          return (
            <div className="flex items-center gap-2 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-4 py-3">
              <span className="w-2 h-2 rounded-full bg-emerald-400 flex-shrink-0" />
              <span className="text-emerald-400 text-sm">
                {isBeta ? tr('Beta ist aktuell') : tr('App ist aktuell (v{0})', info.latest)}
              </span>
            </div>
          )
        })()}

        {/* Für Promote (Beta → Stabil): genau dieses Image wird stabil (seit v1.1.75). */}
        {info?.installed_digest && (
          <p className="text-[11px] text-surface-500 font-mono select-all">
            {tr('Installiertes Image: {0}', info.installed_digest)}
          </p>
        )}

        {/* GitHub hat schon eine neuere Version, das Image dazu ist noch im Bau.
            Vorher hieß es in dieser Zeit „App ist aktuell" — und man wartete. */}
        {info?.building && !info.error && !['done', 'running'].includes(phase) && (
          <p className="text-[11px] text-blue-300 bg-blue-500/10 border border-blue-500/30 rounded-lg px-3 py-2">
            {tr('v{0} wird gerade gebaut (dauert 3–8 Minuten) — danach erneut prüfen.', info.building)}
          </p>
        )}
        {/* Seit v1.1.74: Ein gescheiterter Build stand vorher für immer als „wird gebaut“ da. */}
        {info?.build_failed && !info.error && !['done', 'running'].includes(phase) && (
          <p className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2">
            {tr('Der Build für v{0} ist fehlgeschlagen — es gibt dafür kein Image. Die installierte Version läuft weiter.', info.build_failed)}
          </p>
        )}

        {phase === 'running' && (
          <div className="flex items-center gap-2 bg-blue-500/10 border border-blue-500/30 rounded-lg px-4 py-3">
            <span className="w-2 h-2 rounded-full bg-blue-400 animate-pulse flex-shrink-0" />
            <span className="text-blue-300 text-sm">
              {isBeta ? tr('Beta wird installiert/gewechselt') : tr('Update läuft')}{tr(' — App startet neu, bitte warten…')}
            </span>
          </div>
        )}
        {phase === 'done' && (
          <div className="flex items-center gap-2 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-4 py-3">
            <span className="w-2 h-2 rounded-full bg-emerald-400 flex-shrink-0" />
            <span className="text-emerald-400 text-sm">{tr('Fertig — Seite wird neu geladen…')}</span>
          </div>
        )}
        {phase === 'native-launched' && (
          <div className="flex items-start gap-2 bg-blue-500/10 border border-blue-500/30 rounded-lg px-4 py-3">
            <span className="text-blue-400 mt-0.5"><Icon name="arrowDown" /></span>
            <p className="text-blue-300 text-sm">
              {tr('Installer wurde gestartet. Printloom wird geschlossen und aktualisiert — folge dem Installer und starte die App danach neu.')}
            </p>
          </div>
        )}
        {phase === 'manual' && (
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg px-4 py-4 space-y-3">
            <p className="text-amber-300 text-sm font-medium">{tr('Kein Docker-Socket — Update auf dem Server ausführen:')}</p>
            <pre className="bg-surface-900 rounded-lg px-3 py-2 text-xs font-mono text-emerald-300 select-all overflow-x-auto">
{`docker compose pull
docker compose up -d`}
            </pre>
            <button onClick={() => setPhase(null)} className="text-xs text-surface-500 hover:text-surface-300">{tr('Schließen')}</button>
          </div>
        )}
        {downgrade && (
          <div className="bg-amber-500/10 border border-amber-500/40 rounded-lg px-4 py-3 space-y-2" role="alert">
            <p className="text-amber-300 text-sm">
              {tr('Zurückstufen von v{0} auf v{1} ({2}). Neuere Daten können dabei verloren gehen — vorher ein Backup ziehen.', downgrade.from, downgrade.to ?? '?', downgrade.channel)}
            </p>
            <HoldButton onConfirm={() => triggerUpdate(true)} disabled={!canUpdate}
              targetKey={`${downgrade.channel}:${downgrade.to}`}
              hint={tr('Die ältere Version wird installiert.')}>{tr('Zurückstufen')}</HoldButton>
          </div>
        )}
        {upToDate && (
          <p className="text-sm text-emerald-400" role="status">{tr('Bereits aktuell — nichts zu installieren.')}</p>
        )}
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 rounded-lg px-4 py-3">
            <p className="text-red-400 text-sm">{error}</p>
          </div>
        )}

        {/* No Docker socket → one-click update can't work; tell the user up front.
            Nicht in den nativen Betriebsarten (dort ist Docker erwartungsgemäß nicht da). */}
        {info && info.docker_available === false && !isNative && !isNativeLinux && !['done', 'running'].includes(phase) && (
          <div className="flex items-start gap-2 bg-amber-500/10 border border-amber-500/30 rounded-lg px-4 py-3">
            <span className="text-amber-400 text-sm mt-0.5">⚠</span>
            <p className="text-amber-300 text-xs">
              {tr('Kein Docker-Socket erkannt — Ein-Klick-Update ist nicht möglich. In der Compose-Datei')}
              {' '}<span className="font-mono bg-amber-950/40 px-1 rounded">/var/run/docker.sock</span>{' '}
              {tr('in den App-Container mounten (siehe')} <span className="font-mono">docker-compose.yml</span>).
            </p>
          </div>
        )}

        {/* Automatische Prüfung ist aus → sagen, dass hier nichts ins Netz geht */}
        {info?.online_disabled && (
          <p className="text-[11px] text-surface-500 bg-surface-900/50 border border-surface-700 rounded-lg px-3 py-2">
            {tr('Die automatische „Update-Prüfung im Internet" ist aus — Printloom fragt von allein NICHT bei GitHub nach. „Jetzt prüfen" macht eine einmalige Abfrage. Dauerhaft einschalten kannst du sie unter „Online-Dienste".')}
          </p>
        )}

        {/* Action buttons (both channels) */}
        <div className="flex gap-3 flex-wrap items-center">
          <BusyButton busy={checking} busyLabel={tr('Prüfe…')}
            onClick={() => checkVersion(false, true)}
            disabled={!canUpdate}
            className="btn-secondary text-sm"
          >{(info?.online_disabled ? tr('Jetzt prüfen (einmalig)') : tr('Auf Updates prüfen'))}</BusyButton>

          {/* Der auffordernde Knopf erscheint NUR, wenn es wirklich etwas zu
              installieren gibt. Vorher stand hier dauerhaft ein blauer Knopf mit
              „Neu installieren", obwohl die App aktuell war — das sieht aus wie
              eine offene Aufgabe, ist aber keine.

              Ohne Update bleibt der Weg als unauffälliger Link offen. Er wird
              gebraucht: der KANAL-Wechsel zurück von Beta auf Stabil meldet nie
              ein „Update" (die Stabil-Version ist ja älter), und eine
              Neuinstallation ist manchmal die Reparatur. Auch wenn die Prüfung
              selbst scheitert (GitHub nicht erreichbar), soll man noch handeln
              können. */}
          {!confirmUpdate && !isNativeLinux && !['done', 'running'].includes(phase) && (
            info?.update_available ? (
              <button
                onClick={() => setConfirmUpdate(true)}
                disabled={!canUpdate}
                className="btn-primary text-sm"
              >
                {updating
                  ? tr('Aktualisiert…')
                  : isBeta ? tr('Beta installieren / wechseln') : tr('Update installieren')}
              </button>
            ) : (
              <BusyButton busy={updating} busyLabel={tr('Aktualisiert…')}
                onClick={() => setConfirmUpdate(true)}
                disabled={!canUpdate}
                className="hit text-xs text-surface-500 hover:text-surface-300 underline
                           underline-offset-2 disabled:opacity-50"
              >{tr('Trotzdem neu installieren / Kanal wechseln')}</BusyButton>
            )
          )}
        </div>

        {/* Backup-Disclaimer vor dem Update */}
        {confirmUpdate && !['done', 'running'].includes(phase) && (
          <div className="bg-amber-500/10 border border-amber-500/40 rounded-lg px-4 py-4 space-y-3">
            <p className="text-amber-300 text-sm font-medium">{tr('⚠ Vor dem Update ein Backup machen')}</p>
            <p className="text-amber-200/80 text-xs">
              {tr('Ein Update kann Einstellungen verändern. Exportiere zur Sicherheit zuerst ein Backup deiner Konfiguration (Geräte, Rack, Sequenzen, Zeitpläne) — dann erst aktualisieren.')}
            </p>
            <div className="flex gap-2 flex-wrap">
              <button onClick={() => exportBackup()} className="btn-secondary text-sm">{tr('↓ Backup exportieren')}</button>
              <HoldButton
                onConfirm={() => { setConfirmUpdate(false); return triggerUpdate() }}
                disabled={!canUpdate}
                className="btn btn-primary btn-sm"
                hint={tr('Das Update wird installiert, die App startet neu.')}
              >
                {isBeta ? tr('Verstanden — Beta installieren / wechseln') : tr('Verstanden — jetzt aktualisieren')}
              </HoldButton>
              <button onClick={() => setConfirmUpdate(false)} className="btn-ghost text-sm">{tr('Abbrechen')}</button>
            </div>
          </div>
        )}

        {isNativeLinux ? (
          <div className="space-y-1.5">
            <p className="text-[11px] text-surface-600">
              {tr('Native Installation ohne Docker — Updates laufen per SSH-Befehl auf dem Gerät:')}
            </p>
            <pre className="bg-surface-900 rounded-lg px-3 py-2 text-xs font-mono text-emerald-300 select-all overflow-x-auto">bash ~/printloom/scripts/update-native.sh</pre>
          </div>
        ) : isNative ? (
          <p className="text-[11px] text-surface-600">
            {tr('Updates laufen')} <span className="text-surface-400">{tr('nur auf Knopfdruck')}</span> {tr('— kein automatisches Update im Hintergrund. Ein Klick lädt den passenden Installer vom GitHub-Release und startet ihn; die App wird geschlossen und aktualisiert.')}
          </p>
        ) : (
          <p className="text-[11px] text-surface-600">
            {tr('Updates laufen')} <span className="text-surface-400">{tr('nur auf Knopfdruck')}</span> {tr('— kein automatisches Update im Hintergrund. Ein Klick zieht das gewählte Kanal-Image (')}<span className="font-mono">:latest</span>{tr(' bzw.')}
            <span className="font-mono"> :beta</span>{tr(') und startet die App neu (auch der Kanalwechsel). Voraussetzung: Docker-Socket gemountet (siehe Compose).')}
          </p>
        )}

        {/* Patchnotes der letzten Updates — ganz unten, damit die Backup-Warnung
            direkt am Installieren-Knopf bleibt (Sprache folgt der Auswahl unten links) */}
        {CHANGELOG.length > 0 && (
          <div className="pt-3 border-t border-surface-700 space-y-3">
            <p className="text-xs text-surface-500 uppercase tracking-wider">{tr('Was ist neu')}</p>
            <div className="space-y-3">
              {CHANGELOG.slice(0, 5).map(entry => (
                <div key={entry.version} className="space-y-1">
                  <p className="text-sm font-mono font-semibold text-surface-300">v{entry.version}</p>
                  <ul className="list-disc list-inside space-y-0.5">
                    {/* Jede Sprache außer Deutsch liest den englischen Changelog (bis v1.1.90
                        stand er für Sprachpakete deutsch da). */}
                    {((lang === 'de' ? entry.de : entry.en) ?? entry.de).map((line, i) => (
                      <li key={i} className="text-xs text-surface-400 leading-snug">{line}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* 2.9 — Einrichtungs-Status / Health-Checkliste */}
      <div className="card p-6 space-y-3">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Einrichtungs-Status')}</h2>
        <SetupHealth />
      </div>

      <Maintenance />

      <Nightly />

      {/* Backup & Restore */}
      <div className="card p-6 space-y-4">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Backup & Restore')}</h2>
        <p className="text-xs text-surface-500">
          {tr('Sichert die')} <span className="text-surface-300">{tr('komplette Konfiguration')}</span> {tr('als JSON: Geräte, Drucker-/Kamera-/HA-Einstellungen, Drucker-Geometrie, Profile, Sequenzen, Farm-Einstellungen, Regal, Projekte, AMS-Zuordnungen, Filamente & Sprachpakete.')}
        </p>
        <p className="text-[11px] text-surface-500">
          {tr('Zugangsdaten (Drucker-Access-Code, Home-Assistant-Token, Steckdosen-Passwort) sind standardmäßig NICHT enthalten. Beim Einspielen bleiben die vorhandenen erhalten.')}
        </p>

        <div className="space-y-2">
          <label className="flex items-center gap-2 text-xs text-surface-300 cursor-pointer">
            <input type="checkbox" checked={withSecrets} onChange={e => setWithSecrets(e.target.checked)} />
            {tr('Zugangsdaten mitsichern (für einen Umzug auf ein neues Gerät)')}
          </label>
          {withSecrets && (
            <div className="pl-6 space-y-1.5">
              <input type="password" value={backupPw} onChange={e => setBackupPw(e.target.value)}
                autoComplete="new-password" placeholder={tr('Passwort (mind. 8 Zeichen, empfohlen)')}
                className="text-sm w-full max-w-xs" />
              <p className={`text-[11px] ${backupPw ? 'text-surface-500' : 'text-amber-500/90'}`}>
                {backupPw
                  ? tr('Die Zugangsdaten werden mit diesem Passwort verschlüsselt. Ohne das Passwort lässt sich das Backup nur ohne Zugangsdaten einspielen.')
                  : tr('⚠ Ohne Passwort stehen die Zugangsdaten im Klartext in der Datei. Sicher aufbewahren und nicht teilen.')}
              </p>
            </div>
          )}
        </div>

        {backupFeedback && (
          <div className={`px-3 py-2 rounded-lg text-xs border ${backupFeedback.ok ? 'bg-emerald-950/40 border-emerald-800 text-emerald-300' : 'bg-red-950/40 border-red-800 text-red-300'}`}>
            {backupFeedback.msg}
          </div>
        )}

        <div className="flex gap-3 flex-wrap">
          <button onClick={() => exportBackup(withSecrets)} className="btn-secondary text-sm"
            disabled={withSecrets && backupPw.length > 0 && backupPw.length < 8}>
            {tr('↓ Backup exportieren')}
          </button>
          <div>
            <input
              type="file"
              accept=".json"
              ref={importRef}
              onChange={handleImport}
              className="hidden"
            />
            <button onClick={() => importRef.current?.click()} className="btn-secondary text-sm">
              {tr('↑ Backup importieren')}
            </button>
          </div>
        </div>

        {pendingImport && (
          <div className="bg-surface-900/60 border border-surface-700 rounded-lg px-4 py-3 space-y-2">
            <p className="text-xs text-surface-200 break-all">{pendingImport.name}</p>
            <p className="text-[12px] text-surface-400">
              {tr('Version {0}, exportiert: {1}', pendingImport.data.current_version ?? tr('unbekannt'),
                pendingImport.data.exported_at?.split('T')[0] ?? tr('unbekannt'))}
            </p>
            <p className="text-[12px] text-surface-400 break-words">
              {tr('Enthält: {0}', Object.keys(pendingImport.data)
                .filter(k => !['schema', 'current_version', 'exported_at', 'secrets', 'skipped_sections'].includes(k)).join(', ') || '—')}
            </p>
            {pendingImport.data.secrets?.encrypted && (<>
              <p className="text-xs text-surface-300">
                {tr('Die Zugangsdaten in diesem Backup sind verschlüsselt. Passwort eingeben — oder ohne Zugangsdaten einspielen.')}
              </p>
              <input type="password" value={importPw} onChange={e => setImportPw(e.target.value)}
                autoComplete="off" autoFocus placeholder={tr('Backup-Passwort')}
                className="text-sm w-full max-w-xs" />
            </>)}
            <div className="flex gap-2 flex-wrap">
              <HoldButton onConfirm={() => restoreBackup(pendingImport.data, importPw || undefined)}
                disabled={!!pendingImport.data.secrets?.encrypted && !importPw}
                targetKey={pendingImport.name}
                hint={tr('Die aktuellen Einstellungen werden durch die aus dem Backup ersetzt.')}>
                {tr('Einspielen')}
              </HoldButton>
              {pendingImport.data.secrets?.encrypted && (
                <HoldButton onConfirm={() => restoreBackup(pendingImport.data)} targetKey={pendingImport.name}
                  hint={tr('Die aktuellen Einstellungen werden durch die aus dem Backup ersetzt.')}>
                  {tr('Ohne Zugangsdaten einspielen')}
                </HoldButton>
              )}
              <button type="button" onClick={() => { setPendingImport(null); setImportPw('') }} className="btn btn-ghost btn-sm">
                {tr('Abbrechen')}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Push notifications */}
      <PushNotifications />

    </div>
  )
}
