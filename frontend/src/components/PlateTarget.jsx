/* Nach „Entnommen“: In welches Fach die leere Platte gehört. Eingetragen wird sie erst mit
   „Liegt drin“. Fach und Anzahl nennt das Backend (`plate_target`, `plates_open`). */
import React, { useEffect, useState } from 'react'
import HoldButton from './HoldButton'
import { useLanguage } from '../services/i18n'
import { autofarmService } from '../services/api'
import { pushToast } from '../services/toast'
import { usePageActive } from '../services/useAutoRefresh'
import { placePlate, skipPlates } from '../services/taken'

const HOLD = 'btn btn-hold btn-sm min-h-[var(--hit)]'

/** Ohne bekannten Farm-Status bleibt „Liegt drin“ zu: unbekannt ist nicht „steht“. */
export function plateBlocked(moving, target) {
  if (!target) return 'full'
  if (moving === true) return 'moving'
  return moving === false ? '' : 'unknown'
}

/* Fährt der Arm? Alle Anzeigen auf der Seite teilen sich EINE Abfrage. */
const watchers = new Set()
let armMoving = null
let timer = null

async function pollArm() {
  try { armMoving = (await autofarmService.getStatus(true)).data.arm_moving ?? null }
  catch (e) { armMoving = null; console.warn('Farm-Status nicht geladen:', e?.message || e) }
  watchers.forEach(fn => fn(armMoving))
}

export function watchArm(fn) {
  watchers.add(fn)
  if (timer) fn(armMoving)
  else {
    pollArm()
    timer = setInterval(pollArm, 2000)
    window.addEventListener('focus', pollArm)
  }
  return () => {
    watchers.delete(fn)
    if (watchers.size) return
    clearInterval(timer)
    window.removeEventListener('focus', pollArm)
    timer = null
    armMoving = null        // ein alter Stand darf nach der Pause nicht als „steht“ gelten
  }
}

function Actions({ target, tr }) {
  const [moving, setMoving] = useState(null)
  const active = usePageActive()
  useEffect(() => {
    if (!active) return undefined
    const stop = watchArm(setMoving)
    return () => { stop(); setMoving(null) }
  }, [active])
  const why = plateBlocked(moving, target)
  return (
    <>
      <div className="flex flex-wrap gap-2">
        <HoldButton short className={HOLD} targetKey={target ?? ''} disabled={!!why}
          hint={tr('Nur bestätigen, wenn die leere Platte wirklich in diesem Fach liegt. Sonst greift der Arm ins Leere.')}
          onConfirm={async () => { await placePlate(target); pushToast(tr('Fach {0}: Leerplatte liegt drin', target), 'success') }}>
          {tr('Liegt drin')}
        </HoldButton>
        <HoldButton className={HOLD} targetKey="skip" onConfirm={skipPlates}
          hint={tr('Printloom fragt nicht mehr danach. Eine Platte lässt sich weiter am Fach eintragen.')}>
          {tr('Nicht einlegen')}
        </HoldButton>
      </div>
      {why === 'moving' && <p role="status" className="text-xs text-amber-300">{tr('Der Arm fährt gerade — „Liegt drin“ geht, sobald er steht.')}</p>}
      {why === 'unknown' && <p role="status" className="text-xs text-amber-300">{tr('Farm-Status unbekannt — „Liegt drin“ bleibt gesperrt.')}</p>}
      <p className="text-xs text-surface-400">{tr('Die Taste schützt nicht vor einer Armbewegung: Vor dem Griff ins Regal die Farm pausieren.')}</p>
    </>
  )
}

export default function PlateTarget({ rackData, readOnly = false }) {
  const { tr } = useLanguage()
  const open = rackData?.plates_open || 0
  if (!open) return null
  const target = rackData.plate_target
  const [rack, slot] = (target ?? '').split('-')
  return (
    <div className="mb-3 rounded border border-emerald-800 bg-emerald-950 p-3 space-y-2" role="group"
      aria-label={tr('Leere Platten nachlegen')}>
      <div role="status">
        <p className="text-sm font-semibold text-emerald-300">
          {target ? tr('Leere Platte hier einlegen: Regal {0}, Fach {1}', rack, slot)
            : tr('Gerade ist kein Fach für eine leere Platte frei.')}
        </p>
        <p className="text-xs text-surface-400">{tr('Noch einzulegen: {0}', open)}</p>
      </div>
      {!readOnly && <Actions target={target} tr={tr} />}
    </div>
  )
}
