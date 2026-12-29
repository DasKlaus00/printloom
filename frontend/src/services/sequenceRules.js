/* Welche Sequenz-Schritte dürfen vorgezogen werden (⏱, ~1 min vor Druckende)?
   ─────────────────────────────────────────────────────────────────────────────
   Dieselbe Regel wie im Backend (backend/app/services/sequence_steps.py,
   prep_allowed); ein Backend-Test hält die Listen gleich. Nur was den Drucker nicht
   berührt: warten, homen, parken, vor den Drucker fahren. Bis v1.1.45 bot der Editor
   ⏱ fast überall an: Ein ⏱ an „Auswerfen" fuhr in den laufenden Druck. */
export const PREP_APP_OPS = ['move_to_printer']
export const PREP_MACROS = ['OTTOEJECT_HOME', 'PARK_OTTOEJECT']
export const PREP_MACRO_PREFIXES = ['MOVE_TO_PRINTER']

export function prepAllowed(step) {
  const t = step?.type
  const v = String(step?.value ?? '').trim()
  if (t === 'delay') return true
  if (t === 'app_op') return PREP_APP_OPS.includes(v.toLowerCase())
  if (t === 'macro') {
    const first = (v.split(/\s+/)[0] || '').toUpperCase()
    return PREP_MACROS.includes(first) || PREP_MACRO_PREFIXES.some(p => first.startsWith(p))
  }
  return false
}

/* Wird ausgeworfen, während die Tür noch zu ist? Der Zyklus wiederholt sich, also zählt
   auch der letzte Tür-Schritt des vorigen Auftrags. Dieselbe Frage stellt das Backend
   beim Farmstart (services/start_checks.py). */
const doorOp = (s) => {
  const v = String(s?.value || '')
  if (s?.type === 'app_op') return v
  if (s?.type !== 'macro') return ''
  return /OPEN_DOOR/i.test(v) ? 'open_door' : /CLOSE_DOOR/i.test(v) ? 'close_door' : /EJECT_FROM/i.test(v) ? 'eject' : ''
}
export function doorClosedAtEject(steps) {
  const ops = (steps || []).filter(s => !s.disabled).map(doorOp)
  let closed = false
  for (const op of [...ops, ...ops]) {
    if (op === 'close_door') closed = true
    else if (op === 'open_door') closed = false
    else if (op === 'eject' && closed) return true
  }
  return false
}
