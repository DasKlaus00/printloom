// Globaler Toast. pushToast(msg) feuert ein window-Event, das der <Toaster>
// (in App.jsx gemountet) anzeigt — so funktioniert die Meldung von überall.
export const TOAST_EVENT = 'printloom:toast'

// Fehler bleiben länger stehen: Sie sagen meist, was zu tun ist (seit v1.1.71).
const DURATION_MS = { error: 12000, warn: 12000, success: 5000, info: 5000 }
export const toastDuration = (kind) => DURATION_MS[kind] ?? DURATION_MS.info

// icon nur, wenn mitgegeben: Bis v1.1.70 trug JEDER Toast das Faden-Symbol, auch
// „Notaus ausgelöst" oder „Zurückgesetzt".
export function pushToast(message, kind = 'info', { icon } = {}) {
  if (!message) return
  window.dispatchEvent(new CustomEvent(TOAST_EVENT, {
    detail: { message, kind, icon: icon || null, id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}` },
  }))
}

/** Nach „Greifer und Drucker sind leer“ wird das reservierte Fach frei. Wer den Druck von Hand
    genau dort abgelegt hat, muss das eintragen: Sonst legt der Arm darauf ab. */
export function toastFreedSlots(res, tr) {
  const freed = res?.data?.freed_slots
  if (freed?.length) pushToast(tr('Fach {0} ist wieder frei. Liegt dort doch eine Platte, bitte im Regal eintragen.', freed.join(', ')), 'warn')
}
