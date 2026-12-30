import React, { useEffect, useState } from 'react'
import { rackManagerService } from '../services/api'
import { rackSaveError } from '../services/rackForm'
import { plateChange, plateRanges } from '../services/rackUtils'
import { useLanguage } from '../services/i18n'
import GlideTabs from './GlideTabs'

/* Kompakt-Regal: Wo beginnen die leeren Platten? Gegriffen wird in beiden Fällen von unten. */

/** Wohin kämen die Platten? Das Backend antwortet, denn es kennt gesperrte und belegte Fächer.
 *  `body` null = keine Frage. → { marks, error, busy, retry } */
function usePlatePreview(body) {
  const key = body ? JSON.stringify(body) : ''
  const [tries, setTries] = useState(0)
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
  }, [key, tries])
  const fresh = state.key === key
  return { marks: fresh ? state.marks : [], error: fresh ? state.error : '', busy: !!key && !fresh,
           retry: () => { setState({ key: '', marks: [], error: '' }); setTries(n => n + 1) } }
}

/** Neu eintragen oder stehen lassen? Eine Stelle für beide Regal-Formulare.
 *  `old` = eingetragene Fächer, `body` = Anfrage an die Vorschau (null = Eingaben unvollständig).
 *  → { marks, remark, blocked, error, retry, busy, hint }; `hint` geht an PlateStart. */
export function usePlatePlan({ old, body, counted, turned }) {
  const [movedFor, setMovedFor] = useState('')
  const preview = usePlatePreview(body && (counted || old.length) ? body : null)
  const change = plateChange({ old, next: preview.marks, counted, movedFor })
  const wanted = counted || !!movedFor
  const shown = wanted || turned          // nur umgestellt: Fehler zeigen, aber nicht sperren
  return {
    remark: change.remark,
    marks: counted || change.remark ? preview.marks : old,
    busy: shown && preview.busy,
    error: shown ? preview.error : '',
    retry: preview.retry,
    blocked: preview.busy || change.blocked || (wanted && !!preview.error),
    hint: { ...change, counted, turned, onMoved: on => setMovedFor(on ? preview.marks.join() : '') },
  }
}

export function usePlateText() {
  const { tr } = useLanguage()
  return (marks) => plateRanges(marks).map(p => (p.from === p.to
    ? tr('Regal {0}: Fach {1}', p.rack, p.from)
    : tr('Regal {0}: Fächer {1}–{2}', p.rack, p.from, p.to))).join(' · ')
}

/** Zeile unter der Plattenzahl: wohin die Platten kommen, oder warum es nicht geht. */
export function PlateWhere({ plan, error }) {
  const { tr } = useLanguage()
  const text = usePlateText()(plan.marks)
  const bad = error || plan.error
  return (
    <span className="block" aria-live="polite">
      <span className={`block text-xs ${bad ? 'text-red-400' : 'text-surface-400'}`}>{bad || (plan.busy ? '…' : text || tr('keine'))}</span>
      {!error && plan.error && <button type="button" onClick={plan.retry} className="btn-secondary text-xs mt-1">{tr('Erneut versuchen')}</button>}
    </span>
  )
}

/** `hint` (usePlatePlan): Sind schon Platten eingetragen, bleiben die Marken stehen, bis jemand
 *  sagt, dass die Platten umgelegt sind. */
export default function PlateStart({ value, onChange, hint }) {
  const { tr } = useLanguage()
  const text = usePlateText()
  const { ask, counted, turned, gone, moved, stale, onMoved } = hint
  const warn = counted || turned || stale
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
        <div className={`rounded border px-3 py-2 space-y-1.5 ${warn ? 'border-amber-800 bg-amber-950' : 'border-surface-700'}`}>
          {warn && <p className="text-xs text-amber-300">
            {counted
              ? tr('Danach gelten als leer: {0}. Nimm dort liegende Platten vorher heraus und leg alle genau in die angezeigten Fächer.', text(gone))
              : tr('Die eingetragenen Platten bleiben, wo sie sind. Die neue Reihenfolge gilt, sobald du neu einlegst.')}
          </p>}
          <label className="flex items-center gap-2 min-h-[var(--hit)]">
            <input type="checkbox" checked={moved} onChange={e => onMoved(e.target.checked)} />
            <span className="text-sm text-surface-200">{tr('Ich habe die Platten umgelegt, neu eintragen')}</span>
          </label>
          {stale && <p className="text-xs text-amber-300" role="alert">{tr('Die Fächer haben sich seit deiner Bestätigung geändert. Bitte neu entscheiden.')}</p>}
          {stale && !counted && (
            <button type="button" className="btn-secondary text-xs" onClick={() => onMoved(false)}>{tr('Nicht umgelegt, Platten bleiben eingetragen')}</button>
          )}
        </div>
      )}
    </div>
  )
}
