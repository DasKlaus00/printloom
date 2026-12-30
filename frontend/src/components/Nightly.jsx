/* System → „Jede Nacht“: tägliche Sicherung auf diesem Rechner, Zurückholen und der
   Morgenbericht (backend/app/services/nightly.py). */
import React, { useCallback, useEffect, useState } from 'react'
import BusyButton from './BusyButton'
import HoldButton from './HoldButton'
import Switch from './Switch'
import { systemService } from '../services/api'
import { apiError } from '../services/apiError'
import { locale, useLanguage } from '../services/i18n'
import { isSubscribed } from '../services/push'
import { reloadAfterRestore, restoreNotes } from '../services/restoreNotes'
import { pushToast } from '../services/toast'

const SHOWN = 5
const when = (iso) => new Date(iso).toLocaleString(locale(), { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })

export default function Nightly() {
  const { tr } = useLanguage()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [all, setAll] = useState(false)
  const [restored, setRestored] = useState(null)      // Hinweise nach dem Zurückholen; die Seite lädt gleich neu
  const [here, setHere] = useState(true)          // bekommt dieses Gerät Meldungen?

  const load = useCallback(() => systemService.getNightly()
    .then(r => { setData(r.data); setError('') }).catch(e => setError(apiError(e))), [])
  useEffect(() => { load(); isSubscribed().then(setHere).catch(() => setHere(false)) }, [load])

  const run = async (call, ok) => {
    setBusy(true)
    try { const r = await call(); setData(d => ({ ...d, ...r.data })); if (ok) pushToast(ok, 'success') }
    catch (e) { pushToast(apiError(e), 'error'); load() }
    finally { setBusy(false) }
  }
  const restore = async (name) => {
    setBusy(true)                                      // bleibt gesperrt, bis die Seite neu lädt
    try {
      const notes = restoreNotes((await systemService.restoreSaved(name)).data)
      setRestored(notes)
      reloadAfterRestore(notes)
    } catch (e) { pushToast(apiError(e), 'error'); setBusy(false); load() }
  }
  const save = (body) => run(() => systemService.saveNightly(body))

  if (error) return <div className="card p-4 text-sm text-amber-300" role="alert">{error}</div>
  if (!data) return null
  const s = data.settings
  const list = all ? data.backups : data.backups.slice(0, SHOWN)
  const time = (key, label) => (
    <label className="flex items-center gap-2 text-sm text-surface-300">{label}
      <input key={s[key]} type="time" defaultValue={s[key]} disabled={busy} className="!w-32"
        onBlur={e => { if (e.target.value && e.target.value !== s[key]) save({ [key]: e.target.value }) }} />
    </label>
  )

  return (
    <div className="card p-4 space-y-4">
      <section className="space-y-3" aria-label={tr('Automatische Sicherung')}>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-[15px] font-semibold text-surface-100">{tr('Automatische Sicherung')}</h2>
          <Switch on={s.backup_enabled} disabled={busy} label={tr('Automatische Sicherung')} onChange={v => save({ backup_enabled: v })} />
        </div>
        <p className="text-[13px] text-surface-400">{tr('Einmal am Tag sichert Printloom alle Einstellungen auf diesem Rechner, ohne Zugangsdaten. Gegen einen kaputten Rechner hilft nur ein Backup, das woanders liegt.')}</p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {time('backup_time', tr('Uhrzeit'))}
          <label className="flex items-center gap-2 text-sm text-surface-300">{tr('Tage aufheben')}
            <input key={s.backup_keep} type="number" min={data.keep_range[0]} max={data.keep_range[1]} defaultValue={s.backup_keep}
              disabled={busy} className="!w-20" onBlur={e => { if (+e.target.value !== s.backup_keep) save({ backup_keep: +e.target.value }) }} />
          </label>
          <BusyButton busy={busy} className="btn btn-secondary btn-sm" onClick={() => run(systemService.backupNow, tr('Gesichert'))}>{tr('Jetzt sichern')}</BusyButton>
        </div>
        {restored && (
          <div role="status" className="space-y-1 text-sm text-surface-200">
            <p>{tr('Zurückgeholt. Der Stand davor ist als eigene Sicherung gespeichert.')} {tr('Die Seite lädt gleich neu.')}</p>
            {restored.map(n => <p key={n} className="text-amber-300">{n}</p>)}
          </div>
        )}
        {!data.backups.length ? <p className="text-sm text-surface-400">{tr('Noch keine Sicherung vorhanden.')}</p> : (
          <ul className="divide-y divide-line border-y border-line">
            {list.map(b => (
              <li key={b.name} className="flex flex-wrap items-center gap-2 py-2">
                <span className="basis-full sm:basis-0 sm:flex-1 text-sm text-surface-200">{when(b.saved_at)}
                  {b.before_restore && <span className="block text-xs text-surface-400">{tr('Stand vor dem Zurückholen')}</span>}
                  {b.by_hand && <span className="block text-xs text-surface-400">{tr('Von Hand gesichert')}</span>}</span>
                <a className="btn btn-ghost btn-sm" href={systemService.savedBackupUrl(b.name)} download aria-label={tr('Sicherung vom {0} herunterladen', when(b.saved_at))}>{tr('Herunterladen')}</a>
                <HoldButton disabled={busy} targetKey={b.name} onConfirm={() => restore(b.name)}
                  hint={tr('Einstellungen, Positionen und Abläufe werden durch diesen Stand ersetzt. Fachbelegung und Warteschlange bleiben. Vorher wird der jetzige Stand gesichert.')}>{tr('Zurückholen')}</HoldButton>
              </li>
            ))}
          </ul>
        )}
        {data.backups.length > SHOWN && (
          <button type="button" className="hit text-sm text-blue-400" aria-expanded={all} onClick={() => setAll(a => !a)}>
            {all ? tr('Weniger zeigen') : tr('Alle {0} zeigen', data.backups.length)}</button>
        )}
      </section>

      <section className="space-y-3 border-t border-line pt-4" aria-label={tr('Morgenbericht')}>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-[15px] font-semibold text-surface-100">{tr('Morgenbericht')}</h2>
          <Switch on={s.report_enabled} disabled={busy} label={tr('Morgenbericht')} onChange={v => save({ report_enabled: v })} />
        </div>
        <p className="text-[13px] text-surface-400">{tr('Eine Meldung aufs Handy: was in den letzten 24 Stunden fertig wurde, was schiefging, wie viele Platten noch da sind. Sie läuft wie alle Meldungen über den Push-Dienst deines Browsers.')}</p>
        {time('report_time', tr('Uhrzeit'))}
        {s.report_enabled && !here && <p className="text-[13px] text-amber-300">{tr('Dieses Gerät bekommt noch keine Meldungen. Einschalten kannst du sie unter Konfiguration.')}</p>}
      </section>
    </div>
  )
}
