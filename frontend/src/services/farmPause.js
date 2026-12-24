/* Leertaste auf „Auto Farm": darf nur PAUSIEREN, nie fortsetzen (seit v1.1.94).
   Bis dahin schaltete sie um und übernahm auch Tastendrücke, die einem Knopf galten:
   Wer in die angehaltene Anlage griff und die Leertaste traf, ließ den Arm weiterfahren.
   Fortgesetzt wird nur über den Knopf, der so heißt. */

// Elemente, die die Leertaste selbst brauchen.
const OWN_KEY = 'input, textarea, select, button, a, summary, [role="button"], [contenteditable="true"]'
// Offene Dialoge: Die Taste gilt dann dem Dialog. `.z-dialog` ist die Ebene aller Overlays.
export const DIALOG_SELECTOR = '.z-dialog, [role="dialog"], [role="alertdialog"], [aria-modal="true"]'

export function spaceShouldPause(e, { running, paused, dialogOpen }) {
  if (e.code !== 'Space' || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return false
  if (!running || paused || dialogOpen) return false
  const t = e.target
  return !(t?.isContentEditable || t?.closest?.(OWN_KEY))
}
