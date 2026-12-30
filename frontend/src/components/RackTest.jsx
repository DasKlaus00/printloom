/* „Greifen testen“ direkt am Fach: antippen, kurz halten, der Arm holt die leere Platte aus genau
   diesem Fach. Ob das geht, entscheidet allein der Server (GET/POST /control/ottoeject/rack-test);
   hier steht nur sein Grund. Zurückgelegt wird mit der vorhandenen Bewegung „Ablegen“.
   Dauert die Fahrt länger als die Antwort, gilt ein ✓ erst, wenn der Server nach dem Stillstand
   das Ende bestätigt hat; sonst muss jemand nachsehen. */
import React, { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { calibrationService, controlService } from '../services/api'
import { apiError, trReason } from '../services/apiError'
import { armOwner, subscribeArmOwner } from '../services/armOwner'
import { untilStill } from '../services/armStill'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { useLanguage } from '../services/i18n'
import HoldButton from './HoldButton'
import EmergencyStop from './EmergencyStop'

// Warten, bis der Arm steht, dann den Server buchen lassen. Meldet Klipper noch eine Fahrt,
// wird weiter gewartet. → Antwort des Servers, null = Seite inzwischen verlassen.
export async function confirmWhenStill(book, read, alive, options) {
  while (alive()) {
    await untilStill(read, alive, options)
    if (!alive()) break
    const { data } = await book()
    if (!data.moving) return data
  }
  return null
}

// Warum „Greifen testen“ zu ist, '' = frei. Den fremden Besitzer kennt der Hinweisbalken; der
// Server prüft ihn beim Senden, seine Abfrage je Fach fragt nicht beim Arm nach.
export function testBlocked(state, owner, tr) {
  if (owner?.foreign) {
    return owner.state === 'unreadable'
      ? tr('Wer den Arm steuert, ist nicht lesbar. Es fährt nichts — erst den Arm übernehmen.')
      : tr('Ein anderes Printloom steuert den Arm. Hier ist nur Zusehen möglich — erst den Arm übernehmen.')
  }
  if (!state) return tr('Wird geprüft …')
  return state.grab ? trReason(state.grab) : ''
}

export default function RackTest({ rack, slot }) {
  const { tr } = useLanguage()
  const [state, setState] = useState(null)      // null = noch nicht gelesen: Taste bleibt gesperrt
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)          // { text, err }
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  const resumed = useRef('')                    // je Fach nur einmal von selbst nachfragen

  const load = useCallback(() => controlService.rackTestState(rack, slot)
    .then(r => { if (alive.current) setState(r.data) })
    .catch(e => { if (alive.current) { setState(null); console.warn('Greifen testen nicht geprüft:', e?.message || e) } }),
  [rack, slot])
  useAutoRefresh(load, 4000)

  const booked = useCallback((op) => setMsg({ text: op === 'grab'
    ? tr('✓ Platte aus Regal {0} Fach {1} geholt — sie hängt jetzt am Greifer.', rack, slot)
    : tr('✓ Die Platte ist wieder in Regal {0} Fach {1}.', rack, slot) }), [tr, rack, slot])

  // Nach dem Stillstand bucht der Server. Ohne Bestätigung gibt es keine Meldung von hier:
  // Dann zeigt der gelesene Stand „nachsehen“ (unsure).
  const settle = useCallback(async () => {
    const data = await confirmWhenStill(() => controlService.rackTest({ op: 'confirm', rack, slot }),
      controlService.getKlipperPosition, () => alive.current)
    if (alive.current && data?.confirmed) booked(data.op)
  }, [booked, rack, slot])

  const guarded = useCallback(async (action) => {
    setBusy(true); setMsg(null)
    try {
      await action()
    } catch (e) {
      if (alive.current) setMsg({ text: apiError(e, tr('Bewegung abgelehnt')), err: true })
    } finally {
      if (alive.current) { await load(); setBusy(false) }
    }
  }, [load, tr])

  const run = (op) => guarded(async () => {
    resumed.current = `${rack}-${slot}`
    const r = await controlService.rackTest({ op, rack, slot })
    if (r?.data?.running) await settle()
    else if (alive.current) booked(op)
  })

  // Seite während der Fahrt verlassen oder neu geladen: die Bestätigung nachholen.
  useEffect(() => {
    if (!state?.pending || busy || resumed.current === `${rack}-${slot}`) return
    resumed.current = `${rack}-${slot}`
    guarded(settle)
  }, [state?.pending, busy, rack, slot, guarded, settle])

  const gripperEmpty = () => guarded(async () => {
    await calibrationService.gripperEmpty()
    if (alive.current) setMsg({ text: tr('✓ Gespeichert') })
  })

  const owner = useSyncExternalStore(subscribeArmOwner, armOwner, armOwner)
  const reason = testBlocked(state, owner, tr)
  const hint = tr('Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.')
  return (
    <div className="border-t border-surface-700 pt-2 space-y-2">
      <div className="flex flex-wrap gap-2">
        <HoldButton short disabled={busy || !!reason} targetKey={`grab:${rack}-${slot}`} onConfirm={() => run('grab')}
          className="btn btn-hold btn-sm min-h-[var(--hit)]" hint={hint}>{tr('▶ Greifen testen')}</HoldButton>
        {state?.held && (
          <HoldButton short disabled={busy || !!state.store || !!owner?.foreign} targetKey={`store:${rack}-${slot}`} onConfirm={() => run('store')}
            className="btn btn-hold btn-sm min-h-[var(--hit)]" hint={hint}>{tr('Platte zurücklegen')}</HoldButton>
        )}
      </div>
      {busy && (
        <div role="status" className="flex flex-wrap items-center gap-3 rounded border border-amber-700 bg-amber-950 px-3 py-2">
          <p className="flex-1 text-sm font-semibold text-amber-300">{tr('Der Arm fährt')}</p>
          <EmergencyStop compact />
        </div>
      )}
      {!busy && state?.unsure && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded border border-amber-700 bg-amber-950 px-3 py-2">
          <p className="flex-1 min-w-[14rem] text-[13px] text-amber-300">{tr('Unbekannt, ob die Fahrt richtig zu Ende ging. Bitte nachsehen, wo die Platte ist. Ist der Greifer leer, hier bestätigen.')}</p>
          <HoldButton short className="btn btn-hold btn-sm min-h-[var(--hit)]" hint={tr('Nur bestätigen, wenn du nachgesehen hast: Im Greifer hängt nichts.')}
            targetKey={`empty:${rack}-${slot}`} onConfirm={gripperEmpty}>{tr('Greifer ist leer')}</HoldButton>
        </div>
      )}
      {!busy && reason && <p className="text-xs text-surface-400">{reason}</p>}
      {!busy && state?.held && state.store && <p className="text-xs text-amber-300">{trReason(state.store)}</p>}
      {msg && <p role={msg.err ? 'alert' : 'status'} className={`text-xs ${msg.err ? 'text-red-400' : 'text-emerald-400'}`}>{msg.text}</p>}
    </div>
  )
}
