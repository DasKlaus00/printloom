/* „Greifen testen“ direkt am Fach: antippen, kurz halten, der Arm holt die leere Platte aus genau
   diesem Fach. Ob das geht, entscheidet allein der Server (GET/POST /control/ottoeject/rack-test);
   hier steht nur sein Grund. Zurückgelegt wird mit der vorhandenen Bewegung „Ablegen“. */
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { controlService } from '../services/api'
import { apiError, trReason } from '../services/apiError'
import { untilStill } from '../services/armStill'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { useLanguage } from '../services/i18n'
import HoldButton from './HoldButton'
import EmergencyStop from './EmergencyStop'

export default function RackTest({ rack, slot }) {
  const { tr } = useLanguage()
  const [state, setState] = useState(null)      // null = noch nicht gelesen: Taste bleibt gesperrt
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)          // { text, err }
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])

  const load = useCallback(() => controlService.rackTestState(rack, slot)
    .then(r => { if (alive.current) setState(r.data) })
    .catch(e => { if (alive.current) { setState(null); console.warn('Greifen testen nicht geprüft:', e?.message || e) } }),
  [rack, slot])
  useAutoRefresh(load, 4000)

  const run = async (op) => {
    setBusy(true); setMsg(null)
    try {
      const r = await controlService.rackTest({ op, rack, slot })
      if (r?.data?.running) await untilStill(controlService.getKlipperPosition, () => alive.current)
      if (alive.current) setMsg({ text: op === 'grab'
        ? tr('✓ Platte aus Regal {0} Fach {1} geholt — sie hängt jetzt am Greifer.', rack, slot)
        : tr('✓ Die Platte ist wieder in Regal {0} Fach {1}.', rack, slot) })
    } catch (e) {
      if (alive.current) setMsg({ text: apiError(e, tr('Bewegung abgelehnt')), err: true })
    } finally {
      if (alive.current) { await load(); setBusy(false) }
    }
  }

  const reason = !state ? tr('Wird geprüft …') : state.grab ? trReason(state.grab) : ''
  const hint = tr('Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.')
  return (
    <div className="border-t border-surface-700 pt-2 space-y-2">
      <div className="flex flex-wrap gap-2">
        <HoldButton short disabled={busy || !!reason} targetKey={`grab:${rack}-${slot}`} onConfirm={() => run('grab')}
          className="btn btn-hold btn-sm min-h-[var(--hit)]" hint={hint}>{tr('▶ Greifen testen')}</HoldButton>
        {state?.held && (
          <HoldButton short disabled={busy || !!state.store} targetKey={`store:${rack}-${slot}`} onConfirm={() => run('store')}
            className="btn btn-hold btn-sm min-h-[var(--hit)]" hint={hint}>{tr('Platte zurücklegen')}</HoldButton>
        )}
      </div>
      {busy && (
        <div role="status" className="flex flex-wrap items-center gap-3 rounded border border-amber-700 bg-amber-950 px-3 py-2">
          <p className="flex-1 text-sm font-semibold text-amber-300">{tr('Der Arm fährt')}</p>
          <EmergencyStop compact />
        </div>
      )}
      {!busy && reason && <p className="text-xs text-surface-400">{reason}</p>}
      {!busy && state?.held && state.store && <p className="text-xs text-amber-300">{trReason(state.store)}</p>}
      {msg && <p role={msg.err ? 'alert' : 'status'} className={`text-xs ${msg.err ? 'text-red-400' : 'text-emerald-400'}`}>{msg.text}</p>}
    </div>
  )
}
