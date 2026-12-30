/* Tag- und Nachtplan: schlägt eine Reihenfolge vor (lange Drucke nachts, kurze am Tag) und
   zeigt, was sie bringt. Umsortiert wird erst mit „Reihenfolge übernehmen“; der laufende
   Druck bleibt, wie er ist. Fächer, Platten und Spulen sagt das Backend für die gedachte
   Reihenfolge voraus (/autofarm/forecast?order=…&spools=1), das liest nur. */
import React, { useEffect, useState } from 'react'
import Sheet from '../Sheet'
import BusyButton from '../BusyButton'
import { apiError } from '../../services/apiError'
import { computePlan } from '../../services/dayNightCompute'
import { loadNight, saveNight, validNight } from '../../services/dayNightPlan'
import { locale, useLanguage } from '../../services/i18n'
import { jobTitle } from '../../services/startPreview'
import { fmtDur } from '../../services/useQueueEta'

const clock = (t) => new Date(t).toLocaleString(locale(), { weekday: 'short', hour: '2-digit', minute: '2-digit' })

export default function DayNightPlan({ jobs, onApply, onClose }) {
  const { tr } = useLanguage()
  const [night, setNight] = useState(loadNight)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const list = jobs.filter(j => ['pending', 'running', 'printing', 'sending'].includes(j.status))
  const waiting = list.filter(j => j.status === 'pending').length
  const key = JSON.stringify([list.map(j => [j.id, j.status]), night])

  useEffect(() => {
    if (waiting < 2 || !validNight(night)) { setData(null); return undefined }
    let gone = false
    setData(null); setError('')
    computePlan(list, night).then(d => { if (!gone) setData(d) }).catch(e => { if (!gone) setError(apiError(e)) })
    return () => { gone = true }
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps

  const change = (field) => (e) => {
    const n = { ...night, [field]: e.target.value }
    setNight(n)
    if (validNight(n)) saveNight(n)
  }
  const apply = async () => {
    setBusy(true)
    try { await onApply(data.plan.ids); onClose() } catch (e) { setError(apiError(e)); setBusy(false) }
  }

  const spoolText = (s) => (s?.state === 'short' ? tr('Filament reicht wohl nicht (AMS-Fach {0}).', s.trays.join(', '))
    : s?.state === 'no_material' ? tr('Passendes Filament ist nicht eingelegt.') : null)
  const shown = data && (data.helps ? data.plan : data.current)
  const least = (v, p) => (p.open ? tr('mindestens {0}', v) : v)
  const facts = data && [
    [tr('Halte in der Nacht'), 'stops', least], [tr('Plattenwechsel in der Nacht'), 'swaps', least],
    [tr('Fertig etwa'), 'finishAt', v => (v ? clock(v) : '?')]]

  return (
    <Sheet title={tr('Tag- und Nachtplan')} onClose={onClose} width="max-w-2xl" footer={<>
      <button type="button" className="btn btn-secondary" onClick={onClose}>{data?.helps ? tr('Abbrechen') : tr('Schließen')}</button>
      {data?.helps && <BusyButton busy={busy} className="btn btn-primary" onClick={apply}>{tr('Reihenfolge übernehmen')}</BusyButton>}
    </>}>
      <div className="space-y-4">
        <p className="text-sm text-surface-300">{tr('Lange Drucke in die Nacht, kurze an den Tag. Was einen Handgriff braucht, soll nicht nachts drankommen. Der laufende Druck bleibt.')}</p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-surface-300">
          <label className="flex items-center gap-2">{tr('Nacht von')}
            <input type="time" className="!w-32" value={night.start} onChange={change('start')} /></label>
          <label className="flex items-center gap-2">{tr('bis')}
            <input type="time" className="!w-32" value={night.end} onChange={change('end')} /></label>
        </div>
        {!validNight(night) ? <p role="alert" className="text-sm text-amber-300">{tr('Beginn und Ende der Nacht müssen verschieden sein.')}</p>
          : waiting < 2 ? <p className="text-sm text-surface-400">{tr('Dafür müssen mindestens zwei Drucke warten.')}</p>
          : error ? <p role="alert" className="text-sm text-amber-300">{tr('Plan nicht möglich: {0}', error)}</p>
          : !data ? <p role="status" className="text-sm text-surface-400">{tr('Rechne…')}</p> : <>
            {data.helps ? (
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs text-surface-400">
                  <th scope="col" className="py-1 font-normal"><span className="sr-only">{tr('Vergleich')}</span></th>
                  <th scope="col" className="py-1 font-normal">{tr('Jetzt')}</th><th scope="col" className="py-1 font-normal">{tr('Vorschlag')}</th></tr></thead>
                <tbody className="divide-y divide-line border-y border-line">
                  {facts.map(([label, k, show]) => (
                    <tr key={k}><th scope="row" className="py-2 pr-2 text-left font-normal text-surface-300">{label}</th>
                      <td className="py-2 pr-2 font-mono text-surface-300">{show(data.current[k], data.current)}</td>
                      <td className="py-2 font-mono text-surface-100">{show(data.plan[k], data.plan)}</td></tr>
                  ))}
                </tbody>
              </table>
            ) : <p role="status" className="text-sm text-surface-100">{data.runningUnknown
              ? tr('Wie lange der laufende Druck noch braucht, ist unbekannt. Ohne diese Zeit gibt es keinen Vorschlag.')
              : data.current.open ? tr('Kein Vorschlag: Mindestens eine Druckzeit ist unbekannt, damit lässt sich nicht vergleichen.')
              : tr('Kein besserer Vorschlag gefunden. Deine Reihenfolge kann so bleiben.')}</p>}
            {data.unknown > 0 && <p className="text-xs text-surface-400">{tr('Unbekannte Druckzeit: {0}', data.unknown)}</p>}
            <ol className="divide-y divide-line border-y border-line">
              {shown.rows.map((r, i) => (
                <li key={r.id} className="grid grid-cols-[1.5rem_minmax(0,1fr)_auto] gap-x-2 py-2 text-sm">
                  <span className="font-mono text-surface-400">{i + 1}</span>
                  <span className="min-w-0">
                    <span className="block truncate text-surface-100" title={r.job.fileName}>{jobTitle(r.job)}</span>
                    {[...r.issues, spoolText(r.spool)].filter(Boolean).map(t => <span key={t} className="block text-xs text-amber-300">⚠ {tr(t)}</span>)}
                    {r.stop && <span className="block text-xs text-amber-300">⚠ {tr('Hier steht die Farm nachts, bis jemand kommt.')}</span>}
                  </span>
                  <span className="text-right font-mono text-xs text-surface-300">
                    {r.skipped ? '—' : fmtDur(r.sec) ?? '?'}
                    {!r.skipped && !r.unsure && <span className="block text-surface-400">{tr('ab {0}', clock(r.startAt))}</span>}
                    {r.night && !r.unsure && <span className="badge badge-blue mt-1 inline-block">{tr('nachts')}</span>}
                  </span>
                </li>
              ))}
            </ol>
            <p className="text-xs text-surface-400">{tr('Gerechnet ab jetzt. Die Zeiten sind geschätzt und gelten, wenn tagsüber bei einem Halt bald jemand kommt.')}</p>
          </>}
      </div>
    </Sheet>
  )
}
