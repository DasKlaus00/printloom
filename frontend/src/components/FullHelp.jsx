import React, { useState } from 'react'
import { rackManagerService } from '../services/api'
import { useLanguage } from '../services/i18n'
import { apiError } from '../services/apiError'
import HoldButton from './HoldButton'

/* Warum kein Fach frei ist (je Regal ein Satz vom Backend) und was hilft: ein fertiger Druck,
   dessen Entnahme Platz schafft, oder ein wartender, der jetzt passt. `onSwap(jobId)` gibt es
   nur in der Warteschlange; `name` ist der Dateiname des Jobs, der jetzt passt. */
export default function FullHelp({ help, onDone, onSwap, name }) {
  const { tr } = useLanguage()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  if (!help) return null

  const taken = async () => {
    setBusy(true); setErr('')
    try {
      await rackManagerService.updateSlot(help.take.slot, { status: 'free', empty_plate: false })
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
      await onDone?.()
    } catch (e) { setErr(apiError(e)) } finally { setBusy(false) }
  }

  return (
    <div className="space-y-1.5">
      {help.racks.map(r => (
        <p key={`${r.code}-${r.params[0]}`} className="text-xs text-amber-200">{tr(r.template, ...r.params)}</p>
      ))}
      <div className="no-drag flex flex-wrap items-center gap-2">
        {help.take && (
          <HoldButton onConfirm={taken} disabled={busy} targetKey={help.take.slot}
            hint={tr('Erst den Druck „{0}“ aus Fach {1} herausnehmen. Das Fach gilt danach als leer.',
              help.take.file_name, help.take.slot)}>
            {tr('Fach {0} entnommen', help.take.slot)}
          </HoldButton>
        )}
        {help.swap != null && onSwap && (
          <button type="button" className="btn btn-sm btn-secondary" onClick={() => onSwap(help.swap)}>
            {tr('Reihenfolge tauschen: „{0}“ zuerst', name ?? help.swap)}
          </button>
        )}
      </div>
      {err && <p role="alert" className="text-xs text-red-300">{err}</p>}
    </div>
  )
}
