/* Vorschau vor dem Start: was die Farm der Reihe nach drucken wird, wohin es kommt und wann
   es ungefähr fertig ist. Fach und Plattenquelle sagt das Backend voraus (/autofarm/forecast),
   die Zeiten rechnet dieselbe Stelle wie die Restzeit im Dashboard. */
import React, { useEffect, useState } from 'react'
import Sheet from './Sheet'
import { autofarmService } from '../services/api'
import { apiError } from '../services/apiError'
import { ensureMeta, fmtDur, getCachedMeta, queueTimeline } from '../services/useQueueEta'
import { locale, useLanguage } from '../services/i18n'
import { previewRows } from '../services/startPreview'

const clock = (t) => {
  const d = new Date(t), today = new Date().toDateString() === d.toDateString()
  return d.toLocaleString(locale(), { ...(today ? {} : { weekday: 'short' }), hour: '2-digit', minute: '2-digit' })
}

export default function StartPreview({ jobs, numbers, onStart, onClose }) {
  const { tr } = useLanguage()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const key = JSON.stringify(jobs.map(j => [j.id, j.status]))

  useEffect(() => {
    let gone = false
    const load = async () => {
      const [forecast, hist, settings] = await Promise.all([
        autofarmService.forecast(), autofarmService.getHistory(), autofarmService.getSettings()])
      await Promise.all([...new Set(jobs.map(j => j.fileId))].map(ensureMeta))
      const line = queueTimeline(jobs, getCachedMeta, hist.data, settings.data, Date.now())
      if (!gone) setData({ totalSec: line.totalSec, finishAt: line.finishAt, rows: previewRows(jobs, forecast.data, line, numbers) })
    }
    load().catch(e => { if (!gone) setError(apiError(e)) })
    return () => { gone = true }
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps

  const unknown = data?.rows.filter(r => !r.sec).length ?? 0
  return (
    <Sheet title={tr('Vorschau: das druckt die Farm')} onClose={onClose} width="max-w-2xl" footer={<>
      <button type="button" className="btn btn-secondary" onClick={onClose}>{tr('Abbrechen')}</button>
      <button type="button" className="btn btn-primary" data-autofocus onClick={onStart}>{tr('▶ Farm starten')}</button>
    </>}>
      {error ? <p role="alert" className="text-sm text-amber-300">{tr('Vorschau nicht möglich: {0}. Starten geht trotzdem.', error)}</p>
        : !data ? <p className="text-sm text-surface-400">{tr('Lade…')}</p> : (
          <div className="space-y-3">
            <p className="text-sm text-surface-200">
              {!data.rows.every(r => r.endAt) && data.totalSec > 0
                ? tr('{0} Drucke, {1} Arbeit. Wann alles fertig ist, hängt von den Hinweisen unten ab.', data.rows.length, fmtDur(data.totalSec))
                : data.finishAt ? tr('{0} Drucke, fertig etwa {1} ({2} Arbeit).', data.rows.length, clock(data.finishAt), fmtDur(data.totalSec))
                : tr('{0} Drucke.', data.rows.length)}
              {unknown > 0 && ` ${tr('Bei {0} ist die Druckzeit unbekannt, es dauert also länger.', unknown)}`}
            </p>
            <ol className="divide-y divide-line border-y border-line">
              {data.rows.map(r => (
                <li key={r.id} className="grid grid-cols-[2rem_minmax(0,1fr)_auto] gap-x-2 py-2 text-sm">
                  <span className="font-mono text-surface-400">{r.no ?? '•'}</span>
                  <span className="min-w-0">
                    <span className="block truncate text-surface-100" title={r.name}>{r.name}</span>
                    <span className="block text-xs text-surface-400">
                      {[r.source && (r.magazine ? tr('Platte aus dem Magazin, Regal {0}', r.source.split('-')[0]) : tr('Platte aus Fach {0}', r.source)),
                        r.slot && tr('kommt in Fach {0}', r.slot)].filter(Boolean).join(' · ')}
                    </span>
                    {r.issues.map(i => <span key={i} className="block text-xs text-amber-300">⚠ {tr(i)}</span>)}
                  </span>
                  <span className="text-right font-mono text-xs text-surface-300">
                    {fmtDur(r.sec) ?? '?'}
                    {r.endAt && <span className="block text-surface-400">{tr('bis {0}', clock(r.endAt))}</span>}
                  </span>
                </li>
              ))}
            </ol>
            <p className="text-xs text-surface-400">{tr('Eine Vorhersage: Wer Platten entnimmt oder die Reihenfolge ändert, ändert auch Fach und Zeit.')}</p>
          </div>
        )}
    </Sheet>
  )
}
