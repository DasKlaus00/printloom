/* Wer den Arm steuert, wie ihn der Hinweisbalken zuletzt gelesen hat (GET /control/arm-owner).
   Nur EINE Abfrage für alle: Andere Anzeigen lesen hier mit, statt selbst nachzufragen. */
let owner = null                 // null = noch nicht gelesen
const listeners = new Set()

export const armOwner = () => owner
export function setArmOwner(next) {
  owner = next
  listeners.forEach(fn => fn())
}
export function subscribeArmOwner(fn) {
  listeners.add(fn)
  return () => { listeners.delete(fn) }
}
