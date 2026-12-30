import React, { useState, useEffect, useCallback, useRef } from 'react'
import { apiError } from '../services/apiError'
import { autofarmService } from '../services/api'
import { useLanguage } from '../services/i18n'
import { usePageActive } from '../services/useAutoRefresh'
import Icon from './Icon'

/* Drucker-Übersicht + Arm-Status (Phase 4.7)
   ──────────────────────────────────────────
   Die Kachel erscheint NUR, wenn ein Farm-Layout mit Druckern eingerichtet ist. Bei einer
   klassischen Ein-Drucker-Installation gibt es nichts zu vergleichen, dann bleibt
   die Ansicht wie bisher.

   Der wichtigste Teil ist der Arm: Er ist die geteilte Ressource. Werden zwei
   Drucker gleichzeitig fertig, muss sichtbar sein, wer gerade bedient wird und
   wer wartet — sonst wirkt die Farm „hängend", obwohl sie nur der Reihe nach
   arbeitet. */

export const PRINTER_FAILURES = 3      // so viele Fehler in Folge, dann gilt der Stand als unbekannt

/* Drucker und Arm-Stand: EINMAL geladen für die Kopfzeile und das Panel.
   `data` = null heißt unbekannt (noch nicht oder nicht mehr geladen). */
export function useFarmPrinters() {
  const active = usePageActive()
  const [data, setData] = useState(null)

  // Ein einzelner Aussetzer lässt den letzten Stand stehen, sonst verschwände das Panel kurz.
  const failures = useRef(0)
  const reload = useCallback(() => autofarmService.farmPrinters()
    .then(r => { failures.current = 0; setData(r.data) })
    .catch(e => {
      failures.current += 1
      if (failures.current >= PRINTER_FAILURES) setData(null)
      console.warn('Drucker-Stand nicht geladen:', e?.message || e)
    }), [])

  useEffect(() => {
    if (!active) return undefined
    reload()
    const t = setInterval(reload, 5000)
    return () => clearInterval(t)
  }, [active, reload])

  return { data, reload }
}

/* Arm-Stand für die Kopfzeile der Seite, immer sichtbar. */
export function ArmBadge({ data }) {
  const { tr } = useLanguage()
  const arm = data?.arm
  return (
    <span className={`text-[11px] font-mono px-1.5 py-0.5 rounded border ${
      arm?.busy ? 'border-blue-800/60 bg-blue-950/30 text-blue-300'
                : 'border-surface-700/50 bg-surface-800/30 text-surface-500'}`}
      title={tr('Der OTTOeject kann immer nur an EINER Station sein')}>
      <Icon name="arm" size={12} /> {!arm ? tr('Arm unbekannt') : arm.busy ? tr('Arm: {0}', arm.holder || '—') : tr('Arm frei')}
      {arm?.waiting?.length ? ` · ${tr('{0} wartet', arm.waiting.length)}` : ''}
    </span>
  )
}

export default function PrinterOverview({ data, reload }) {
  const { tr } = useLanguage()
  const [plan, setPlan] = useState(null)
  const [busy, setBusy] = useState(false)

  const printers = data?.printers ?? []
  if (printers.length < 1) return null      // kein Layout → nichts anzeigen

  const arm = data?.arm ?? {}

  const preview = async (apply) => {
    setBusy(true)
    try {
      const r = await autofarmService.dispatch(apply)
      setPlan(r.data)
      if (apply) { setTimeout(() => setPlan(null), 4000); reload() }
    } catch (e) {
      setPlan({ error: apiError(e) })
    } finally { setBusy(false) }
  }

  return (
    <div className="card p-3 space-y-2.5">
      <p className="section-label">{tr('Drucker')}</p>

      <div className="grid gap-2 sm:grid-cols-2">
        {printers.map(p => (
          <div key={p.id} className={`rounded-lg border px-3 py-2 ${
            p.busy ? 'border-blue-800/50 bg-blue-950/15'
                   : p.enabled ? 'border-surface-700 bg-surface-900/50'
                               : 'border-surface-700 bg-surface-900/30 opacity-60'}`}>
            <div className="flex items-center gap-2">
              <span className={`dot shrink-0 ${p.busy ? 'dot-blue animate-pulse' : p.enabled ? 'dot-green' : 'dot-gray'}`} />
              <span className="text-sm text-surface-200 truncate">{p.name}</span>
              {arm.holder === p.id && (
                <span className="text-[11px] font-mono text-blue-400 shrink-0">{tr('am Arm')}</span>
              )}
              {arm.waiting?.includes(p.id) && (
                <span className="text-[11px] font-mono text-amber-400 shrink-0">{tr('wartet')}</span>
              )}
            </div>
            <p className="text-[11px] text-surface-500 font-mono mt-0.5">
              {tr('{0} frei', p.free_slots)} · {tr('{0} in Warteschlange', p.queue_len)}
              {p.racks?.length ? ` · ${tr('R{0}', p.racks.join(','))}` : ''}
            </p>
          </div>
        ))}
      </div>

      {printers.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-surface-700">
          <button onClick={() => preview(false)} disabled={busy}
            className="btn btn-ghost btn-sm text-xs disabled:opacity-50">{tr('Verteilung ansehen')}</button>
          <button onClick={() => preview(true)} disabled={busy}
            className="btn btn-secondary btn-sm text-xs disabled:opacity-50">{tr('⇉ Jetzt verteilen')}</button>
          {plan?.error && <span className="text-[11px] text-red-400">{plan.error}</span>}
          {plan && !plan.error && (
            <span className="text-[11px] text-surface-400">
              {plan.applied ? tr('✓ übernommen') : tr('Vorschau')}: {' '}
              {plan.plan.filter(x => x.printer).length}/{plan.plan.length} {tr('zugewiesen')}
              {plan.unassigned?.length ? ` · ${tr('{0} ohne Drucker', plan.unassigned.length)}` : ''}
            </span>
          )}
        </div>
      )}
    </div>
  )
}
