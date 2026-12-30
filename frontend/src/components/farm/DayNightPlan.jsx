/* Tag- und Nachtplan: schlägt eine Reihenfolge vor (lange Drucke nachts, kurze am Tag) und
   zeigt, was sie bringt. Umsortiert wird erst mit „Reihenfolge übernehmen“; der laufende
   Druck bleibt, wie er ist. Fächer, Platten und Spulen sagt das Backend für die gedachte
   Reihenfolge voraus (/autofarm/forecast?order=…&spools=1), das liest nur. */
import React, { useEffect, useState } from 'react'
import Sheet from '../Sheet'
import BusyButton from '../BusyButton'
import { autofarmService } from '../../services/api'
import { apiError } from '../../services/apiError'
import { better, loadNight, needsHands, rate, saveNight, suggestOrder, validNight } from '../../services/dayNightPlan'
import { locale, useLanguage } from '../../services/i18n'
import { jobTitle, previewRows } from '../../services/startPreview'
import { ensureMeta, fmtDur, getCachedMeta, jobPrintSec, queueTimeline } from '../../services/useQueueEta'

const ROUNDS = 3        // Andere Reihenfolge, andere Spulenlage: so oft nachrechnen
const clock = (t) => new Date(t).toLocaleString(locale(), { weekday: 'short', hour: '2-digit', minute: '2-digit' })

async function compute(jobs, night) {
  const [hist, settings] = (await Promise.all([autofarmService.getHistory(), autofarmService.getSettings()])).map(r => r.data)
  await Promise.all([...new Set(jobs.map(j => j.fileId))].map(ensureMeta))
  const now = Date.now()
  const active = jobs.filter(j => j.status !== 'pending'), waiting = jobs.filter(j => j.status === 'pending')
  const byId = Object.fromEntries(waiting.map(j => [j.id, j]))
  const startAt = queueTimeline(active, getCachedMeta, hist, settings, now).finishAt?.getTime() ?? now

  const judge = async (ids) => {
    const forecast = (await autofarmService.forecast(ids, true)).data
    const skipped = new Set(forecast.jobs.filter(f => ['too_tall', 'height_unknown'].includes(f.reason)).map(f => f.id))
    const line = queueTimeline([...active, ...ids.map(i => byId[i]).filter(j => !skipped.has(j.id))], getCachedMeta, hist, settings, now)
    const times = Object.fromEntries(line.rows.map(r => [r.id, r]))
    const issues = Object.fromEntries(previewRows(ids.map(i => byId[i]), forecast, line).map(r => [r.id, r.issues]))
    const rated = rate(ids.map(id => times[id] ?? { id, sec: 0, startAt: null, endAt: null }), forecast, night)
    return { ids, forecast, skipped, ...rated,
      rows: rated.rows.map(r => ({ ...r, job: byId[r.id], issues: issues[r.id] ?? [], spool: forecast.spools?.[r.id] })) }
  }

  const current = await judge(waiting.map(j => j.id))
  const hands = needsHands(current.forecast)
  let plan = current
  for (let n = 0; n < ROUNDS; n++) {
    const items = waiting.map(j => ({ id: j.id, hand: hands.has(j.id),
      sec: current.skipped.has(j.id) ? 0 : jobPrintSec(j, getCachedMeta(j.fileId), hist).sec }))
    plan = await judge(suggestOrder(items, { startAt, night, settings }))
    const more = [...needsHands(plan.forecast)].filter(id => !hands.has(id))
    if (!more.length) break
    more.forEach(id => hands.add(id))
  }
  return { current, plan, helps: better(plan, current), unknown: current.rows.filter(r => !r.skipped && !(r.sec > 0)).length }
}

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
    compute(list, night).then(d => { if (!gone) setData(d) }).catch(e => { if (!gone) setError(apiError(e)) })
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
  const facts = data && [
    [tr('Halte in der Nacht'), 'stops', v => v], [tr('Plattenwechsel in der Nacht'), 'swaps', v => v],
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
                      <td className="py-2 pr-2 font-mono text-surface-300">{show(data.current[k])}</td>
                      <td className="py-2 font-mono text-surface-100">{show(data.plan[k])}</td></tr>
                  ))}
                </tbody>
              </table>
            ) : <p role="status" className="text-sm text-surface-100">{tr('Deine Reihenfolge passt schon. Umsortieren brächte nichts.')}</p>}
            {data.unknown > 0 && <p className="text-xs text-surface-400">{tr('Bei {0} ist die Druckzeit unbekannt. Diese Drucke stehen am Ende.', data.unknown)}</p>}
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
