/* „Entnommen“ mit Rückgängig. Der Stand liegt hier und nicht in der Taste: Nach der Entnahme ist
   das Fach frei, der Block mit der Taste verschwindet, das Rückgängig muss trotzdem bleiben.
   Ob es noch geht, prüft der Server; die 10 Sekunden hier sind nur die Anzeige. */
import { rackManagerService } from './api'

export const RACK_CHANGED_EVENT = 'printloom:rackChanged'

let open = []                    // [{slot, token, until, timer}]
let released = 0
const listeners = new Set()

export const takenList = () => open
// Wie oft der Server eine Entnahme gebucht hat. Das Regal zeigt das Fach schon während der Frist
// frei, an den Daten ändert sich beim Buchen also nichts: Wer vorhersagt, braucht diesen Zähler.
export const releasedCount = () => released
export function subscribeTaken(fn) {
  listeners.add(fn)
  return () => { listeners.delete(fn) }
}

// Der Server hält das Fach 3 s länger zurück als die Anzeige (Netzweg). Erst danach nennt er
// Zielfach und nächste Platte ohne die Frist, deshalb wird dann noch einmal geladen.
const RELEASE_LAG_MS = 3500

/** type: taken | undone | refused (Rückgängig abgelehnt) | final (nicht mehr zurücknehmbar) |
    released (der Server hat gebucht) | placed | skipped (leere Platten).
    Die Seiten laden darauf ihr Regal neu. */
function emit(type, slot) {
  if (type === 'released') released += 1
  listeners.forEach(fn => fn())
  window.dispatchEvent(new CustomEvent(RACK_CHANGED_EVENT, { detail: { type, slot } }))
  window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))      // Zähler in der Kopfzeile
}

function drop(entry) {
  clearTimeout(entry.timer)
  open = open.filter(e => e !== entry)
}

function arm(entry) {
  entry.timer = setTimeout(() => {
    drop(entry)
    emit('final', entry.slot)
    setTimeout(() => emit('released', entry.slot), RELEASE_LAG_MS)
  }, Math.max(0, entry.until - Date.now()))
}

export async function takeSlot(slot) {
  const { data } = await rackManagerService.slotTaken(slot)
  const entry = { slot, token: data.undo.token, until: Date.now() + data.undo.seconds * 1000 }
  open.filter(e => e.slot === slot).forEach(drop)
  open = [...open, entry]
  arm(entry)
  emit('taken', slot)
}

/** „Liegt drin“: die leere Platte im Zielfach eintragen. */
export async function placePlate(slot) {
  try { await rackManagerService.platePlaced(slot) }
  finally { emit('placed', slot) }        // auch nach einer Ablehnung: Das Ziel kann ein anderes sein
}

/** „Nicht einlegen“: Printloom erbittet die offenen Platten nicht mehr. */
export async function skipPlates() {
  await rackManagerService.platesSkip()
  emit('skipped', null)
}

export async function undoTaken(slot) {
  const entry = open.find(e => e.slot === slot)
  if (!entry) return
  clearTimeout(entry.timer)
  try {
    await rackManagerService.slotTakenUndo(slot, entry.token)
  } catch (e) {
    // Abgelehnt ist endgültig. Sonst (Netz weg) darf man es in der Restzeit noch einmal versuchen.
    if (e.response?.status === 409) { drop(entry); emit('refused', slot) } else arm(entry)
    throw e
  }
  drop(entry)
  emit('undone', slot)
}
