/* Feinjustierung: gesammelte, noch nicht gespeicherte Tipps — ohne Oberfläche.

   Ein Eintrag ist eine Änderung, wie sie der Server annimmt: {key, axis, delta, rack, slot,
   printer} plus `label` zum Benennen bei einer Ablehnung. `delta` zählt in Armrichtung.
   Gerechnet wird hier nur die Summe der Tipps; was daraus gefahren wird, rechnet der Server. */

/** Mehr nimmt der Server je Änderung nicht an (routers/calibration.py). */
export const MAX_DELTA = 10

const PATH_KEYS = ['grab_in', 'grab_lift', 'store_entry', 'store_level', 'store_push', 'store_release']
const round = (v) => Math.round(v * 1000) / 1000

/* Welcher gespeicherte Wert ist gemeint? Zwei Tipps mit derselben Kennung addieren sich.
   Regal- und Drucker-X/Y/Z, Fach, Abstand (je Bauart und Abstand, wie der Server gruppiert),
   Ablauf (für alle Regale einer). */
function idOf(data, c) {
  if (c.key === 'rack') return `rack:${c.rack}:${c.axis}`
  if (c.key === 'slot') return `slot:${c.rack}-${c.slot}:${c.axis}`
  if (c.key === 'pitch') {
    const r = data?.racks?.find(x => x.nr === c.rack)
    return `pitch:${data?.mixed ? !!r?.compact : !!data?.compact}:${r?.pitch}`
  }
  if (PATH_KEYS.includes(c.key)) return `path:${c.key}:${c.axis}`
  return `printer:${c.printer}:${c.key}:${c.axis}`
}

const indexOf = (drafts, data, change) => {
  const id = idOf(data, change)
  return drafts.findIndex(d => idOf(data, d) === id)
}

/** Summe der offenen Tipps für diesen Wert, 0 = keine. */
export const draftDelta = (drafts, data, change) => drafts[indexOf(drafts, data, change)]?.delta ?? 0

/** Tipp dazunehmen → {drafts, tooBig}. Heben sich Tipps auf, verschwindet der Eintrag. */
export function addTip(drafts, data, change) {
  const i = indexOf(drafts, data, change)
  const delta = round((i < 0 ? 0 : drafts[i].delta) + change.delta)
  if (Math.abs(delta) > MAX_DELTA) return { drafts, tooBig: true }
  if (i < 0) return { drafts: delta ? [...drafts, { ...change, delta }] : drafts, tooBig: false }
  return {
    // Fach und Regal des ersten Tipps bleiben: Daran wurde der Wert angesehen.
    drafts: delta ? drafts.map((d, n) => (n === i ? { ...d, delta } : d)) : drafts.filter((_, n) => n !== i),
    tooBig: false,
  }
}

/** Was an den Server geht (ohne die Beschriftung). */
export const payload = (drafts) => drafts.map(({ label, ...c }) => c)

/** Angezeigter Wert samt Entwurf. `flip`: Die Zahl ist ein Abstand zum Fach und wird
 *  kleiner, wenn der Arm weiter vorfährt. Unbekannt bleibt unbekannt. */
export const shown = (value, delta, flip = false) =>
  (value == null ? value : round(value + (flip ? -delta : delta)))
