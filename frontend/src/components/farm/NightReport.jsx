/* Bericht am Morgen: was fertig ist und wo es liegt, was nicht geklappt hat, ob die Farm steht.
   Zeitraum seit dem letzten Schließen, höchstens 16 Stunden (GET /autofarm/night-report). */
import React, { useCallback, useState } from 'react'
import { autofarmService } from '../../services/api'
import { useLanguage } from '../../services/i18n'
import { clockText, hasNews, loadSeen, saveSeen } from '../../services/nightPlan'
import { jobTitle } from '../../services/startPreview'
import { trFarmText } from '../../services/faultHelp'
import { useAutoRefresh } from '../../services/useAutoRefresh'

const STOPPED = { manual: 'Von Hand gestoppt.', Notaus: 'Notaus ausgelöst.', completed: 'Alle Aufträge sind erledigt.' }

export default function NightReport() {
  const { tr, locale } = useLanguage()
  const [report, setReport] = useState(null)
  const [seen, setSeen] = useState(loadSeen)

  const load = useCallback(() => autofarmService.nightReport(seen.since)
    .then(r => setReport(r.data))
    .catch(e => console.warn('Bericht nicht geladen:', e?.message || e)), [seen.since])
  useAutoRefresh(load, 60000)

  if (!report?.farm || !hasNews(report, seen)) return null

  const clock = (iso) => clockText(iso, locale, tr)
  const name = (x) => jobTitle({ ...x, fileName: x.name })
  const place = (slot) => tr('Regal {0}, Fach {1}', ...slot.split('-'))
  const { farm } = report
  // Meldungen der Farm sind ganze Server-Sätze mit Namen und Zahlen darin.
  const why = farm.error && trFarmText(farm.error)
  const stillOpen = report.open.filter(o => !o.listed)
  const state = {
    off: [tr('Die Farm ist aus.'), STOPPED[farm.stop_reason] && tr(STOPPED[farm.stop_reason]), why],
    paused: [tr('Die Farm ist angehalten.'), why],
    waiting: [tr('Die Farm wartet.'), why],
    running: [tr('Die Farm läuft.')],
  }[farm.state].filter(Boolean).join(' ')

  return (
    <section className="card" aria-label={tr('Seit dem letzten Ansehen')}>
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0">
          <p className="section-label">{tr('Seit dem letzten Ansehen')}</p>
          <p className="text-[11px] text-surface-500">
            {tr('Seit {0}. Gezählt wird ab dem letzten Schließen dieser Karte, höchstens die letzten 16 Stunden.', clock(report.since))}
          </p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSeen(saveSeen(report))}>{tr('Schließen')}</button>
      </div>
      <p className={`text-sm mt-2 ${farm.state === 'running' ? 'text-surface-300' : 'text-amber-300'}`}>
        {state}{report.pending > 0 ? ` ${tr('Wartende Aufträge: {0}', report.pending)}` : ''}
      </p>
      {report.done.length > 0 && (
        <div className="mt-2">
          <p className="text-xs font-medium text-emerald-300">{tr('Fertig ({0})', report.done.length)}</p>
          <ul className="text-[11px] text-surface-300 space-y-0.5">
            {report.done.map((d, i) => (
              <li key={i} className="break-words">
                {name(d)} · {d.slot ? place(d.slot) : tr('Fach unbekannt')}
                {d.there === false ? ` (${tr('schon entnommen')})` : ''} · {clock(d.ended_at)}
              </li>
            ))}
          </ul>
        </div>
      )}
      {(report.failed.length > 0 || stillOpen.length > 0) && (
        <div className="mt-2">
          <p className="text-xs font-medium text-red-300">{tr('Nicht geklappt')}</p>
          <ul className="text-[11px] text-surface-300 space-y-0.5">
            {report.failed.map((f, i) => (
              <li key={`h${i}`} className="break-words">
                {name(f)} · {f.status === 'ejected' ? tr('ausgeworfen') : tr('fehlgeschlagen')}
                {f.reason ? `: ${trFarmText(f.reason)}` : ''} · {clock(f.ended_at)}
              </li>
            ))}
            {stillOpen.map(o => (
              <li key={o.id} className="break-words">
                {name(o)} · {o.status === 'deferred' ? tr('zurückgestellt') : tr('steht mit Fehler in der Warteschlange')}
                {o.reason ? `: ${trFarmText(o.reason)}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
