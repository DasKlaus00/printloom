/* Vorschau vor der Nacht: bis wann läuft es, und wo klemmt es zuerst? Zeitleiste über der
   Warteschlange; gerechnet wird im Backend (GET /autofarm/night-plan), geändert wird nichts. */
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { autofarmService } from '../../services/api'
import { useLanguage } from '../../services/i18n'
import { clockText, previewLine } from '../../services/nightPlan'
import { jobTitle } from '../../services/startPreview'
import { trFarmText } from '../../services/faultHelp'
import { useAutoRefresh, usePageActive } from '../../services/useAutoRefresh'

const TONES = { good: 'text-emerald-300', warn: 'text-amber-300', plain: 'text-surface-200' }

export default function NightPreview({ jobs, numbers, changeKey }) {
  const { tr, locale } = useLanguage()
  const [plan, setPlan] = useState(null)
  const [failed, setFailed] = useState(false)
  const waiting = jobs.some(j => ['pending', 'running', 'printing', 'sending'].includes(j.status))

  const load = useCallback(() => {
    if (!waiting) return undefined
    return autofarmService.nightPlan()
      .then(r => { setPlan(r.data); setFailed(false) })
      .catch(e => { console.warn('Vorschau nicht geladen:', e?.message || e); setPlan(null); setFailed(true) })
  }, [waiting])
  useAutoRefresh(load, 60000)
  // Nach einer Änderung an Warteschlange, Regal oder Farm gleich neu, leicht verzögert. Beim
  // Öffnen und Wiedersehen lädt schon useAutoRefresh: nicht doppelt, versteckt gar nicht.
  const active = usePageActive()
  const loadedKey = useRef(changeKey)
  useEffect(() => {
    if (loadedKey.current === changeKey) return undefined
    loadedKey.current = changeKey
    if (!active) return undefined
    const timer = setTimeout(load, 600)
    return () => clearTimeout(timer)
  }, [load, changeKey, active])

  if (!waiting) return null
  if (failed || plan?.available === false) {
    return <p className="mb-3 text-[11px] text-amber-300">{tr('Vorschau nicht verfügbar.')}</p>
  }
  if (!plan) return null

  const byId = Object.fromEntries(jobs.map(j => [j.id, j]))
  const name = (id) => (byId[id] ? jobTitle(byId[id]) : '?')
  const clock = (iso) => clockText(iso, locale, tr)
  const rows = plan.rows.filter(r => byId[r.id])
  const line = previewLine(plan, { tr, trFarm: trFarmText, clock, name })
  const marked = plan.halt ?? plan.stop

  return (
    <section aria-label={tr('Vorschau')} className="mb-3 space-y-1.5">
      {line.text && <p className={`text-sm ${TONES[line.tone]}`}>{line.text}</p>}
      {line.detail && <p className="text-[11px] text-surface-300">{line.detail}</p>}
      {plan.spool_unknown != null && (
        <p className="text-[11px] text-surface-400">{tr('Ob das Filament reicht, ist ab „{0}“ unbekannt (Restmenge oder Verbrauch fehlt).', name(plan.spool_unknown))}</p>
      )}
      {plan.waits && <p className="text-[11px] text-blue-300">{tr('inkl. Wartezeit bis zur nächsten Betriebszeit')}</p>}
      <ol className="flex gap-1.5 overflow-x-auto pb-1" tabIndex={0} aria-label={tr('Zeitleiste')}>
        {rows.map((r, i) => (
          <li key={r.id} className={`shrink-0 w-36 rounded-lg border px-2 py-1 ${
            marked?.id === r.id ? 'border-amber-700 bg-amber-950/20' : 'border-surface-700 bg-surface-900'}`}>
            <p className="text-[11px] text-surface-300 truncate" title={name(r.id)}>#{numbers?.[r.id] ?? i + 1} {name(r.id)}</p>
            <p className="text-[11px] font-mono text-surface-500">{r.end ? tr('bis {0}', clock(r.end)) : '—'}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}
