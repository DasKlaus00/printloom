/* Halten zum Ausführen (Design 06, Muster M07) — die Logik ohne Oberfläche.

   Ruhe → drücken → Halten → ab HOLD_MS (oder `ms`) Bereit → loslassen → genau eine Ausführung.
   Vorher losgelassen, hinausgezogen, Escape, zweiter Finger, Fokusverlust: Abbruch,
   nichts passiert. Die Uhr kommt von außen, damit die Grenze prüfbar ist.

   Alternative ohne Halten (Einstellung „Zweimal aktivieren“, dazu Vorlese- und
   Schalterbedienung): Die erste Aktivierung merkt nur vor, die zweite führt aus.
   Es gibt dabei kein Zeitlimit. */
export const HOLD_MS = 1100
/* Beim Einmessen und Testen steht man daneben und drückt dieselbe Taste oft: lang genug
   gegen einen Streifschuss, kurz genug zum Arbeiten. Ebenso für „Entnommen“ am Regal: Es lässt
   sich 10 s lang zurücknehmen. Nicht für Löschen, Stoppen oder Verwerfen. */
export const HOLD_SHORT_MS = 450

export function createHold({ now = () => performance.now(), onPhase, onFire, ms = HOLD_MS } = {}) {
  let phase = 'idle'      // idle | holding | ready | armed | running
  let channel = null      // 'pointer:3', 'key:Enter' … — nur dieselbe Eingabe darf auslösen
  let start = 0

  const set = (p) => { if (p !== phase) { phase = p; onPhase?.(p) } }
  const fire = () => {
    channel = null
    set('running')
    Promise.resolve().then(() => onFire?.()).catch(() => {}).finally(() => set('idle'))
  }
  const due = () => now() - start >= ms

  return {
    get phase() { return phase },
    progress: () => (phase === 'holding' ? Math.min(1, (now() - start) / ms) : phase === 'ready' ? 1 : 0),

    press(ch) {
      if (phase === 'running') return
      // Zweite Eingabe während des Haltens: Abbruch, nicht Übernahme.
      if (phase === 'holding' || phase === 'ready') { if (ch !== channel) this.cancel(); return }
      channel = ch; start = now(); set('holding')
    },
    /** Regelmäßig aufrufen, solange gehalten wird: meldet „bereit“, führt nichts aus. */
    tick() { if (phase === 'holding' && due()) set('ready') },
    /** true = ausgeführt */
    release(ch, inside = true) {
      if ((phase !== 'holding' && phase !== 'ready') || ch !== channel) return false
      if (inside && due()) { fire(); return true }
      this.cancel()
      return false
    },
    cancel() { if (phase !== 'running') { channel = null; set('idle') } },
    /** Alternative: erste Aktivierung merkt vor, zweite führt aus. true = ausgeführt */
    activate() {
      if (phase === 'armed') { fire(); return true }
      if (phase === 'idle') set('armed')
      return false
    },
  }
}

/* ── Einstellung je Gerät ─────────────────────────────────────── */
const KEY = 'printloom_hold_mode'
export const HOLD_MODE_EVENT = 'printloom:holdMode'

/** 'hold' (Vorgabe) oder 'twice' = zweimal aktivieren statt halten. */
export function getHoldMode() {
  try { return localStorage.getItem(KEY) === 'twice' ? 'twice' : 'hold' } catch { return 'hold' }
}
export function setHoldMode(mode) {
  try { localStorage.setItem(KEY, mode === 'twice' ? 'twice' : 'hold') } catch { /* Privatmodus */ }
  window.dispatchEvent(new CustomEvent(HOLD_MODE_EVENT))
}
