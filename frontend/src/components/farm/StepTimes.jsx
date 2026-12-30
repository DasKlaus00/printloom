/* Dauer je Schritt des letzten Plattenwechsels (Druckende bis nächster Druckstart), daneben
   der Schnitt der letzten zehn. Nur Anzeige; gemessen wird im Backend (services/step_times).
   Wartezeiten (Pause, leere Warteschlange) stehen getrennt und zählen nicht in den Schnitt.
   Zuletzt = gefüllter Balken, Schnitt = umrandeter: auch ohne Farbe unterscheidbar. */
import React, { useCallback, useState } from 'react'
import { autofarmService } from '../../services/api'
import { apiError } from '../../services/apiError'
import { fmtSec } from '../../services/format'
import { useLanguage } from '../../services/i18n'
import { useAutoRefresh } from '../../services/useAutoRefresh'

export default function StepTimes() {
  const { tr } = useLanguage()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => autofarmService.stepTimes()
    .then(r => { setData(r.data); setError('') })
    .catch(e => setError(apiError(e))), [])
  useAutoRefresh(load, 10000)

  const last = data?.last
  const active = (s) => Math.max(0, s.seconds - s.wait_s)
  const max = Math.max(1, ...(last?.steps ?? []).flatMap(s => [active(s), s.average_s ?? 0]))
  const width = (v) => `${Math.max(1, (v / max) * 100)}%`

  return (
    <div className="card">
      <p className="section-label">{tr('Schrittdauer')}</p>
      {error && <p className="text-[12px] text-red-400 mb-2" role="alert">{tr('Nicht geladen: {0}', error)}</p>}
      {!data && !error && <p className="text-[12px] text-surface-500">{tr('Wird geladen…')}</p>}
      {data && !last && (
        <p className="text-[12px] text-surface-500">
          {tr('Noch kein Plattenwechsel gemessen. Gemessen wird vom Druckende bis zum nächsten Druckstart.')}
        </p>
      )}
      {last && (
        <>
          <p className="text-[13px] text-surface-100">
            {tr('Letzter Wechsel: {0}', fmtSec(Math.max(0, last.total_s - last.wait_s)))}
            {last.wait_s >= 1 && <span className="text-surface-500"> · {tr('zusätzlich gewartet: {0}', fmtSec(last.wait_s))}</span>}
          </p>
          <p className="text-[12px] text-surface-400">
            {data.average_total_s == null
              ? tr('Noch kein Schnitt: Es wurde noch kein Wechsel abgeschlossen.')
              : tr('Schnitt: {0} (Anzahl Wechsel: {1})', fmtSec(data.average_total_s), data.count)}
          </p>
          {!last.complete && (
            <p className="text-[12px] text-amber-300">{tr('Nicht abgeschlossen: zählt nicht in den Schnitt.')}</p>
          )}
          <ul className="mt-3 space-y-2.5">
            {last.steps.map((s, i) => (
              <li key={i}>
                <div className="flex items-baseline justify-between gap-2 flex-wrap">
                  <span className="text-[12px] text-surface-100 min-w-0">{tr(s.label)}</span>
                  <span className="text-[11px] text-surface-500 font-mono">{tr('Start nach {0}', fmtSec(s.start_s))}</span>
                </div>
                <div className="grid grid-cols-[1fr_auto] items-center gap-x-2 gap-y-0.5 text-[11px] font-mono">
                  <div aria-hidden="true"><div className="h-2 rounded-sm bg-blue-600" style={{ width: width(active(s)) }} /></div>
                  <span className="text-surface-100 text-right">{tr('zuletzt {0}', fmtSec(active(s)))}</span>
                  <div aria-hidden="true">
                    {s.average_s != null && <div className="h-2 rounded-sm border border-surface-400" style={{ width: width(s.average_s) }} />}
                  </div>
                  <span className="text-surface-400 text-right">
                    {s.average_s == null ? tr('Schnitt —') : tr('Schnitt {0} (aus {1})', fmtSec(s.average_s), s.average_n)}
                  </span>
                </div>
                {s.wait_s >= 1 && <p className="text-[11px] text-surface-500">{tr('zusätzlich gewartet: {0}', fmtSec(s.wait_s))}</p>}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
