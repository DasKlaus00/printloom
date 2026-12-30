import React, { useEffect, useState } from 'react'
import { rackManagerService } from '../services/api'
import { rackSaveError } from '../services/rackForm'
import { plateRanges } from '../services/rackUtils'
import { useLanguage } from '../services/i18n'
import GlideTabs from './GlideTabs'

/* Kompakt-Regal: Wo beginnen die leeren Platten? Gegriffen wird in beiden Fällen von unten. */

/** Wohin kämen die Platten? Das Backend antwortet, denn es kennt gesperrte und belegte Fächer.
 *  `body` null = keine Frage. → { marks, error, busy } */
export function usePlatePreview(body) {
  const key = body ? JSON.stringify(body) : ''
  const [state, setState] = useState({ key: '', marks: [], error: '' })
  useEffect(() => {
    if (!key) return undefined
    let alive = true
    const t = setTimeout(() => {
      rackManagerService.compactPlatesPreview(JSON.parse(key))
        .then(r => alive && setState({ key, marks: r.data?.empty_plates ?? [], error: '' }))
        .catch(e => alive && setState({ key, marks: [], error: rackSaveError(e) }))
    }, 250)
    return () => { alive = false; clearTimeout(t) }
  }, [key])
  const fresh = state.key === key
  return { marks: fresh ? state.marks : [], error: fresh ? state.error : '', busy: !!key && !fresh }
}

export function usePlateText() {
  const { tr } = useLanguage()
  return (marks) => plateRanges(marks).map(p => (p.from === p.to
    ? tr('Regal {0}: Fach {1}', p.rack, p.from)
    : tr('Regal {0}: Fächer {1}–{2}', p.rack, p.from, p.to))).join(' · ')
}

/** `ask`: Es sind schon Platten eingetragen und nur die Reihenfolge wechselt. Dann bleiben die
 *  Marken stehen, bis jemand sagt, dass die Platten umgelegt sind (`moved`). */
export default function PlateStart({ value, onChange, ask, moved, onMoved }) {
  const { tr } = useLanguage()
  return (
    <div className="space-y-2">
      <p className="text-sm text-surface-300">{tr('Wo beginnst du mit den leeren Platten?')}</p>
      <GlideTabs label={tr('Wo beginnst du mit den leeren Platten?')} value={value} onChange={onChange}
        options={[{ id: 'top', label: tr('Oben, ab Fach 1') }, { id: 'bottom', label: tr('Unten, ab dem letzten Fach') }]} />
      <p className="text-xs text-surface-400">
        {value === 'bottom'
          ? tr('Leg die Platten im letzten Regal von unten nach oben ein, ohne Lücke. Die Farm holt immer die unterste. Zwischen einem fertigen Druck und einer leeren Platte lässt sie ein Fach frei.')
          : tr('Leg die Platten im letzten Regal von oben nach unten ein, ohne Lücke. Die Farm holt immer die unterste. Zwischen einem fertigen Druck und einer leeren Platte lässt sie ein Fach frei.')}
      </p>
      {ask && (
        <div className="rounded border border-amber-800 bg-amber-950 px-3 py-2 space-y-1.5">
          <p className="text-xs text-amber-300">{tr('Die eingetragenen Platten bleiben, wo sie sind. Die neue Reihenfolge gilt, sobald du neu einlegst.')}</p>
          <label className="flex items-center gap-2 min-h-[var(--hit)]">
            <input type="checkbox" checked={moved} onChange={e => onMoved(e.target.checked)} />
            <span className="text-sm text-surface-200">{tr('Ich habe die Platten umgelegt, neu eintragen')}</span>
          </label>
        </div>
      )}
    </div>
  )
}
