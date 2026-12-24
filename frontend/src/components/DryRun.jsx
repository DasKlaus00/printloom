import React, { useCallback, useState } from 'react'
import { autofarmService, rackManagerService } from '../services/api'
import { useLanguage, trProblem } from '../services/i18n'
import { apiError, apiDetail } from '../services/apiError'
import { useAutoRefresh } from '../services/useAutoRefresh'
import HoldButton from './HoldButton'
import FaultCard from './FaultCard'
import BusyButton from './BusyButton'

/* Trockenlauf fürs Kompakt-Regal: Der Arm fährt Schritt für Schritt, jede Bewegung
   braucht eine eigene Freigabe. Der Zustand liegt im Server — Neuladen und ein zweiter
   Tab sehen denselben Stand. */
export default function DryRun({ setCurrentPage }) {
  const { tr } = useLanguage()
  const [state, setState] = useState(null)
  const [farm, setFarm] = useState(null)         // für return_plate nach einem Abbruch
  const [refused, setRefused] = useState(null)   // { title, reasons }
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState(false)
  const [taken, setTaken] = useState('')         // Fach, dessen Platte entnommen wurde

  const load = useCallback(async () => {
    try {
      const r = await autofarmService.dryRunStatus()
      setState(r.data)
      setLoadError('')
      setFarm(r.data.active ? null : (await autofarmService.getStatus()).data)
    } catch (e) {
      setLoadError(apiError(e))   // eigener Platz: darf den Ablehnungsgrund nicht verdrängen
    }
  }, [])
  useAutoRefresh(load, 2000)   // nur auf sichtbarer Seite

  const refuse = (e) => {
    const d = apiDetail(e)
    // detail ist meist {detail, reasons, status}, bei einer Startsperre nur Text.
    if (d && typeof d === 'object' && !Array.isArray(d)) {
      setRefused({ title: tr(d.detail), reasons: d.reasons || [] })
      if (d.status) setState(d.status)
    } else setRefused({ title: apiError(e), reasons: [] })
  }

  const start = async () => {
    setBusy(true); setRefused(null); setTaken('')
    try { setState((await autofarmService.dryRunStart()).data) } catch (e) { refuse(e) }
    finally { setBusy(false) }
  }
  const next = async (step) => {
    setRefused(null)
    try { setState((await autofarmService.dryRunNext(step)).data) } catch (e) { refuse(e) }
    finally { load() }
  }
  const stop = async () => {
    try { setState((await autofarmService.dryRunStop()).data) } catch (e) { refuse(e) }
    finally { load() }
  }
  const plateTaken = async (slot) => {
    try {
      await rackManagerService.updateSlot(slot, { empty_plate: false })
      setTaken(slot)
    } catch (e) { setRefused({ title: apiError(e), reasons: [] }) }
  }

  const steps = state?.steps || []
  const current = steps.find(s => s.step === state?.step)
  const cleanup = state?.cleanup_slot && state.cleanup_slot !== taken ? state.cleanup_slot : null
  // Hinweis des Servers nach dem Lauf; ist die Platte entnommen, hat er sich erledigt.
  const hint = state?.cleanup_slot && state.cleanup_slot === taken ? null : state?.hint

  return (
    <div className="space-y-3">
      <p className="text-[12px] text-surface-400">
        {tr('Leere Platte holen, vor den Drucker fahren, ins Regal 1 legen — mit halbem Tempo. Jede Bewegung braucht eine eigene Freigabe; ohne Freigabe endet der Lauf nach einer Frist von selbst.')}
      </p>

      {loadError && <p role="status" className="text-[12px] text-red-300">{loadError}</p>}
      {refused && (
        <div role="alert" className="rounded-lg border border-red-800 bg-red-950/40 px-3 py-2 text-[12px] text-red-300 space-y-1">
          <p className="font-medium">{refused.title}</p>
          {refused.reasons.length > 0 && (
            <ul className="list-disc list-inside">
              {refused.reasons.map((r, i) => <li key={i}>{trProblem(r)}</li>)}
            </ul>
          )}
        </div>
      )}

      {state?.active && current && (
        <div className="rounded-xl border border-blue-800/60 bg-blue-950/20 p-3 space-y-1">
          <p className="text-[12px] text-surface-400">{tr('Schritt {0} von {1}', state.step, state.total)}</p>
          <p className="text-lg font-semibold text-surface-100 break-words">{trProblem(current.text)}</p>
          {state.busy && <p role="status" className="text-[12px] text-blue-300">{tr('Der Arm fährt…')}</p>}
          {state.stop_requested && <p role="status" className="text-[12px] text-amber-300">{tr('Beenden angefordert — nach dieser Bewegung fährt nichts mehr.')}</p>}
          {state.expires_in_s != null && (
            <p className="text-[12px] text-surface-500">{tr('Freigabe noch {0} min möglich', Math.ceil(state.expires_in_s / 60))}</p>
          )}
        </div>
      )}

      {state?.end_reason && !state.active && (
        <p role="status" className="text-[13px] text-amber-300">{trProblem(state.end_reason)}</p>
      )}
      {state?.state === 'done' && <p role="status" className="text-[13px] text-emerald-300">{tr('✓ Trockenlauf abgeschlossen')}</p>}
      {hint && (
        <div className="rounded-lg border border-amber-700/70 bg-amber-950/30 px-3 py-2 flex flex-wrap items-center gap-3">
          <p className="text-[13px] text-amber-200 flex-1 min-w-0">{trProblem(hint)}</p>
          {/* Bucht das Fach frei: erst nach dem Herausnehmen, darum halten. */}
          {cleanup && (
            <HoldButton onConfirm={() => plateTaken(cleanup)} targetKey={cleanup}
              hint={tr('Nur bestätigen, wenn die Platte wirklich heraus ist. Das Fach gilt danach als frei.')}>
              {tr('Platte entnommen')}
            </HoldButton>
          )}
        </div>
      )}

      {steps.length > 0 && (
        <ol className="text-[12px] space-y-0.5">
          {steps.map(s => (
            <li key={s.step} className={s.done ? 'text-emerald-400' : s.step === state.step ? 'text-surface-100' : 'text-surface-500'}>
              {s.done ? '✓' : `${s.step}.`} {trProblem(s.text)}
            </li>
          ))}
        </ol>
      )}

      <div className="flex flex-wrap gap-2">
        {state?.active ? (<>
          <HoldButton onConfirm={() => next(state.step)} disabled={state.busy} targetKey={`dry:${state.step}`}
            className="btn btn-hold"
            hint={tr('Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.')}>
            {tr('Schritt {0} fahren', state.step)}
          </HoldButton>
          {/* Beenden wirkt sofort und bewegt nichts: nie halten. */}
          <button type="button" className="btn btn-danger" onClick={stop}>{tr('Beenden')}</button>
        </>) : (
          <BusyButton busy={busy} busyLabel={tr('Prüfe…')} className="btn btn-primary" onClick={start} disabled={busy || !state}>{tr('Trockenlauf prüfen und starten')}</BusyButton>
        )}
      </div>

      {!state?.active && <FaultCard status={farm} onReload={load} setCurrentPage={setCurrentPage} />}
    </div>
  )
}
