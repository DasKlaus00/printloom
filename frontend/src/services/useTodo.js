/* Daten für „Zu tun“ an EINER Stelle (App). Der Farm-Status kommt vom geteilten Live-Kanal; Regal,
   Vorschau, Wartung und Höhengrenze werden nur geholt, wenn sich etwas geändert hat (kein Takt).
   Ein verstecktes Fenster holt nichts. Auto Farm lädt das Regal ohnehin und gibt es über
   `publishRack` weiter, damit Liste und Regal nicht auseinanderlaufen. */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { autofarmService, rackManagerService, systemService } from './api'
import { buildTodo, todoSignature } from './todo'
import { getEmergency, subscribeEmergency } from './emergency'
import { useTaken } from '../components/Taken'

const RETRY_MS = 15000

export const TODO_EVENTS = ['printloom:rackChanged', 'printloom:rackConfigSaved', 'printloom:rackRefresh',
  'printloom:queueChanged', 'printloom:maintenanceChanged']

export function useTodo(status) {
  const [data, setData] = useState({ rack: null, forecast: null, maintenance: null, limit: null })
  const [stale, setStale] = useState(0)
  const signature = todoSignature(status)
  const [emergency, setEmergency] = useState(() => getEmergency().active)
  useEffect(() => {
    setEmergency(getEmergency().active)
    return subscribeEmergency(s => setEmergency(s.active))
  }, [])

  useEffect(() => {
    const again = () => { if (document.visibilityState !== 'hidden') setStale(n => n + 1) }
    TODO_EVENTS.forEach(e => window.addEventListener(e, again))
    window.addEventListener('focus', again)
    document.addEventListener('visibilitychange', again)
    return () => {
      TODO_EVENTS.forEach(e => window.removeEventListener(e, again))
      window.removeEventListener('focus', again)
      document.removeEventListener('visibilitychange', again)
    }
  }, [])

  useEffect(() => {
    if (document.visibilityState === 'hidden') return undefined
    let gone = false
    let failed = false
    let retry
    const read = (call, pick, what) => call().then(r => pick(r.data))
      .catch(e => { failed = true; console.warn(`„Zu tun“: ${what} nicht geladen:`, e?.message || e); return null })
    // Kurz warten: Eine Änderung meldet sich oft doppelt (Ereignis und Status).
    const timer = setTimeout(() => Promise.all([
      read(() => rackManagerService.getAll(), d => d, 'Regal'),
      read(() => autofarmService.forecast(undefined, true), d => d, 'Vorschau'),
      read(() => systemService.getMaintenance(), d => d, 'Wartung'),
      read(() => autofarmService.getSettings(), d => d?.end_limit_mm ?? null, 'Einstellungen'),
    ]).then(([rack, forecast, maintenance, limit]) => {
      if (gone) return
      setData({ rack, forecast, maintenance, limit })
      // Nach einem Fehler verzögert noch einmal, sonst bliebe „unbekannt“ bis zur nächsten
      // Änderung stehen. Ein verstecktes Fenster holt beim Wiedersehen ohnehin neu.
      if (failed) retry = setTimeout(() => { if (document.visibilityState !== 'hidden') setStale(n => n + 1) }, RETRY_MS)
    }), 300)
    return () => { gone = true; clearTimeout(timer); clearTimeout(retry) }
  }, [signature, stale])

  const publishRack = useCallback((rack) => setData(d => ({ ...d, rack })), [])
  const taken = useTaken()
  const todo = useMemo(() => ({
    ...buildTodo({ status, ...data, emergency, takenSlots: taken.map(e => e.slot) }), rack: data.rack,
  }), [status, data, taken, emergency])
  return { todo, publishRack }
}
