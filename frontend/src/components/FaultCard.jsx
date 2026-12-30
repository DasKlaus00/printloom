import React, { useEffect, useState } from 'react'
import { autofarmService } from '../services/api'
import { useLanguage } from '../services/i18n'
import { toastFreedSlots } from '../services/toast'
import { apiError } from '../services/apiError'
import { recoveryHint } from '../services/recovery'
import { FAULT_ACTIONS, visibleActions, needsHold, trFarmText } from '../services/faultHelp'
import HoldButton from './HoldButton'
import HmsErrorText from './HmsErrorText'
import FullHelp from './FullHelp'
import Icon from './Icon'
import Snapshot from './Snapshot'

/* EINE Fehlerkarte für Auto Farm, Dashboard und Drucker-Tab: was los ist, der Handgriff
   und die Knöpfe, die der Server gerade anbietet. */
export default function FaultCard({ status, onReload, setCurrentPage }) {
  const { tr } = useLanguage()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const help = status?.error_help
  useEffect(() => { setMsg('') }, [help?.class])   // neue Störung: alte Meldung weg
  if (!help) return null

  const run = async (action) => {
    const def = FAULT_ACTIONS[action]
    setBusy(true); setMsg('')
    try {
      toastFreedSlots(await autofarmService.recoveryAction(action, help.class), tr)
      if (def.page) setCurrentPage?.(def.page)
    } catch (e) {
      const text = trFarmText(apiError(e))
      // 409: Die Karte zeigte einen alten Stand — neu laden (finally) und das sagen.
      setMsg(e.response?.status === 409 ? `${text} · ${tr('Anzeige neu geladen.')}` : text)
    } finally {
      // Server weg: Neuladen scheitert auch — die Knöpfe müssen trotzdem wieder frei werden.
      try { await onReload?.() } catch (e) { console.warn('Farm-Status nicht geladen:', e?.message || e) }
      setBusy(false)
    }
  }

  const holding = status.arm?.holding ?? 'none'
  const bed = status.bed ?? 'empty'
  const h = holding !== 'none' || bed !== 'empty' ? recoveryHint({ arm: status.arm, bed: status.bed }) : null

  return (
    <div role="alert" className="rounded-xl border border-amber-700/70 bg-amber-950/30 p-4 space-y-2">
      <p className="text-sm font-semibold text-amber-200">⚠ {tr(help.title)}</p>
      <p className="text-[13px] text-amber-100">{tr(help.fix)}</p>
      {help.note && <p className="text-[12px] text-amber-100/80">{tr(help.note)}</p>}
      {status.error && help.class !== 'confirmed' && (
        <p className="text-[12px] text-surface-400 break-words"><HmsErrorText text={trFarmText(status.error)} /></p>
      )}
      {help.class === 'no_slot' && <FullHelp help={status.full_help} onDone={onReload} />}
      {h && (
        <p className="text-[12px] text-amber-300">
          <Icon name="hand" /> {[h.armFull && tr(h.arm.key, ...h.arm.args), h.bedFull && tr(h.bed.key, ...h.bed.args)].filter(Boolean).join(' · ')}
        </p>
      )}
      <Snapshot name={status.error_photo} alt={tr('Foto beim Auftreten des Fehlers')} className="h-32" />
      <div className="no-drag flex flex-wrap gap-2 pt-1">
        {visibleActions(help).map(a => {
          const def = FAULT_ACTIONS[a]
          return needsHold(a, help.class) ? (
            <HoldButton key={a} onConfirm={() => run(a)} disabled={busy} targetKey={`${help.class}:${a}`}
              hint={def.hint ? tr(def.hint) : tr(help.fix)}>{tr(def.label)}</HoldButton>
          ) : (
            <button key={a} type="button" onClick={() => run(a)} disabled={busy}
              className={`btn btn-sm ${a === 'resume' ? 'btn-primary' : 'btn-secondary'}`}>{tr(def.label)}</button>
          )
        })}
      </div>
      {msg && <p role="status" className="text-[12px] text-red-300">{msg}</p>}
    </div>
  )
}
