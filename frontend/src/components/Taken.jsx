/* „Entnommen“ direkt am Druck, mit 10 Sekunden Rückgängig. Wiederverwendbar, z. B. in Meldungen:

     <TakenControl slot="1-5" />

   Seiten, die das Regal zeigen, laden über useRackChanged neu. */
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import HoldButton from './HoldButton'
import { useLanguage } from '../services/i18n'
import { apiError } from '../services/apiError'
import { pushToast } from '../services/toast'
import { usePageActive } from '../services/useAutoRefresh'
import { RACK_CHANGED_EVENT, subscribeTaken, takenList, takeSlot, undoTaken } from '../services/taken'

export const useTaken = () => useSyncExternalStore(subscribeTaken, takenList, takenList)

/** fn({type, slot}) nach jeder Änderung durch „Entnommen“, Rückgängig oder „Liegt drin“. */
export function useRackChanged(fn) {
  const latest = useRef(fn)
  latest.current = fn
  useEffect(() => {
    const on = (e) => latest.current(e.detail)
    window.addEventListener(RACK_CHANGED_EVENT, on)
    return () => window.removeEventListener(RACK_CHANGED_EVENT, on)
  }, [])
}

function Undo({ entry, label }) {
  const { tr } = useLanguage()
  const active = usePageActive()
  const [, tick] = useState(0)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!active) return undefined
    const t = setInterval(() => tick(n => n + 1), 500)
    return () => clearInterval(t)
  }, [active])
  const undo = async () => {
    setBusy(true)
    try {
      await undoTaken(entry.slot)
      pushToast(tr('Fach {0}: Entnahme zurückgenommen', entry.slot), 'success')
    } catch (e) { pushToast(apiError(e, tr('Aktion fehlgeschlagen')), 'error') }
    finally { setBusy(false) }
  }
  return (
    <button type="button" className="btn btn-secondary btn-sm min-h-[var(--hit)] w-full" onClick={undo} disabled={busy}
      aria-label={tr('Fach {0}: Entnahme rückgängig machen', entry.slot)}>
      {label} ({Math.max(0, Math.ceil((entry.until - Date.now()) / 1000))})
    </button>
  )
}

export function TakenControl({ slot, className = 'btn btn-hold btn-sm min-h-[var(--hit)] w-full' }) {
  const { tr } = useLanguage()
  const entry = useTaken().find(e => e.slot === slot)
  if (entry) return <Undo entry={entry} label={tr('Rückgängig')} />
  return (
    <HoldButton short className={className} targetKey={slot} onConfirm={() => takeSlot(slot)}
      aria-label={tr('Fach {0}: Druck entnommen', slot)}
      hint={tr('Nur bestätigen, wenn die Platte wirklich heraus ist. Das Fach gilt danach als frei.')}>
      {tr('Entnommen')}
    </HoldButton>
  )
}

/** Alle noch zurücknehmbaren Entnahmen, am unteren Rand. Genau einmal eingebaut (App.jsx). */
export function TakenUndoList() {
  const { tr } = useLanguage()
  const open = useTaken()
  if (!open.length) return null
  return (
    <ul className="sticky bottom-2 z-20 mt-2 space-y-1.5" aria-label={tr('Gerade entnommen')}>
      {open.map(entry => (
        <li key={entry.slot} className="flex flex-wrap items-center gap-2 rounded border border-edge bg-surface-900 px-2 py-1.5">
          <span role="status" className="flex-1 min-w-0 text-xs text-surface-200">{tr('Fach {0} entnommen', entry.slot)}</span>
          <span className="w-44"><Undo entry={entry} label={tr('Rückgängig')} /></span>
        </li>
      ))}
    </ul>
  )
}
