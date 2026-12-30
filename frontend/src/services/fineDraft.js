/* Feinjustierung: gesammelte, noch nicht gespeicherte Tipps — ohne Oberfläche.

   Ein Eintrag ist eine Änderung, wie sie der Server annimmt: {key, axis, delta, rack, slot,
   printer}, dazu `base` (angezeigter gespeicherter Wert beim ersten Tipp) und `label` zum
   Benennen. `delta` zählt in Armrichtung. Gerechnet wird hier nur die Summe der Tipps; was
   daraus gefahren wird, rechnet der Server. */

/** Mehr nimmt der Server je Änderung nicht an (routers/calibration.py). */
export const MAX_DELTA = 10

const PATH_KEYS = ['grab_in', 'grab_lift', 'store_entry', 'store_level', 'store_push', 'store_release']
const STORE_KEY = 'printloom_calib_drafts'
const SAME_MM = 0.02        // der Server rundet auf 0,01
const round = (v) => Math.round(v * 1000) / 1000
const near = (a, b) => Math.abs(a - b) < SAME_MM

/** Die Zahl ist ein Abstand zum Fach: Sie wird kleiner, wenn der Arm weiter vorfährt. */
export const isFlipped = (c) => (c.key === 'store_entry' || c.key === 'store_push') && c.axis === 'y'

const rackOf = (data, nr) => data?.racks?.find(x => x.nr === nr)

/* Die Regalzeile zeigt das Messfach samt dessen eigener Abweichung; die gehört dem Fach. */
const refSlot = (data, c) => ({ ...c, key: 'slot', slot: rackOf(data, c.rack)?.slot })
const hasTrim = (c) => c.key === 'rack' && (c.axis === 'y' || c.axis === 'z')
const trimOf = (data, c) => (hasTrim(c) ? data?.slot_trim?.[`${c.rack}-${refSlot(data, c).slot}`]?.[c.axis] ?? 0 : 0)

/** Gespeicherter Wert, den GENAU diese Änderung verschiebt; null = gibt es nicht (mehr). Beim
 *  Regal ohne die Abweichung des Messfachs: Sonst höben sich Regal +0,5 und Fach −0,5 auf, und
 *  eine schon gespeicherte Änderung gälte als offen. */
export function storedValue(data, c) {
  if (c.key === 'rack') {
    const v = rackOf(data, c.rack)?.pos?.[c.axis]
    return v == null ? null : round(v - trimOf(data, c))
  }
  if (c.key === 'slot') return rackOf(data, c.rack) ? data.slot_trim?.[`${c.rack}-${c.slot}`]?.[c.axis] ?? 0 : null
  if (c.key === 'pitch') return rackOf(data, c.rack)?.pitch ?? null
  if (PATH_KEYS.includes(c.key)) {
    const v = data?.path?.values
    if (!v) return null
    if (c.key === 'grab_in') return v.grab_below == null ? null : -v.grab_below
    if (c.key === 'grab_lift') return v.grab_out ?? null
    if (c.key === 'store_entry') return (c.axis === 'y' ? data.path.entry : v.store_high) ?? null
    if (c.key === 'store_level') return v.store_in ?? null
    if (c.key === 'store_push') return v.store_back ?? null
    return v.store_release == null ? null : -v.store_release
  }
  return data?.printers?.find(p => p.id === c.printer)?.points?.[c.key]?.pos?.[c.axis] ?? null
}

/* Welcher gespeicherte Wert ist gemeint? Zwei Tipps mit derselben Kennung addieren sich.
   Fachabstand: je Bauart und Abstand, wie der Server gruppiert. Ablauf: für alle Regale einer. */
function idOf(data, c) {
  if (c.key === 'rack') return `rack:${c.rack}:${c.axis}`
  if (c.key === 'slot') return `slot:${c.rack}-${c.slot}:${c.axis}`
  if (c.key === 'pitch') {
    const r = rackOf(data, c.rack)
    return `pitch:${data?.mixed ? !!r?.compact : !!data?.compact}:${r?.pitch}`
  }
  if (PATH_KEYS.includes(c.key)) return `path:${c.key}:${c.axis}`
  return `printer:${c.printer}:${c.key}:${c.axis}`
}

const indexOf = (drafts, data, change) => {
  const id = idOf(data, change)
  return drafts.findIndex(d => idOf(data, d) === id)
}

export const draftFor = (drafts, data, change) => drafts[indexOf(drafts, data, change)] ?? null

/** Summe der offenen Tipps für diesen Wert, 0 = keine. */
export const draftDelta = (drafts, data, change) => draftFor(drafts, data, change)?.delta ?? 0

/** Tipp dazunehmen → {drafts, tooBig}. Heben sich Tipps auf, verschwindet der Eintrag. */
export function addTip(drafts, data, change) {
  const i = indexOf(drafts, data, change)
  const delta = round((i < 0 ? 0 : drafts[i].delta) + change.delta)
  if (Math.abs(delta) > MAX_DELTA) return { drafts, tooBig: true }
  if (i < 0) {
    const base = storedValue(data, change)
    return { drafts: delta && base != null ? [...drafts, { ...change, delta, base }] : drafts, tooBig: false }
  }
  return {
    // Fach und Regal des ersten Tipps bleiben: Daran wurde der Wert angesehen.
    drafts: delta ? drafts.map((d, n) => (n === i ? { ...d, delta } : d)) : drafts.filter((_, n) => n !== i),
    tooBig: false,
  }
}

/** Angezeigter Wert samt Entwurf. Unbekannt bleibt unbekannt. */
export const shown = (value, delta, flip = false) =>
  (value == null ? value : round(value + (flip ? -delta : delta)))

/* Was ist seit dem ersten Tipp mit dem gespeicherten Wert passiert?
   ok       unverändert, der Entwurf gilt
   saved    steht schon so da (Antwort ging verloren)
   conflict jemand hat ihn anders geändert: Der Mensch entscheidet
   dup      zwei Fachabstand-Entwürfe meinen inzwischen dieselben Regale */
export function draftState(drafts, data, d) {
  const now = storedValue(data, d)
  // Erst „schon gespeichert“: Ein so erledigter Fachabstand darf keinen anderen als doppelt sperren.
  if (now != null && !near(now, d.base) && near(now, shown(d.base, d.delta, isFlipped(d)))) return { state: 'saved', now }
  const id = idOf(data, d)
  if (drafts.some(o => o !== d && idOf(data, o) === id)) return { state: 'dup', now }
  return { state: now != null && near(now, d.base) ? 'ok' : 'conflict', now }
}

/** Werte für die Liste der offenen Änderungen, wie die Zeilen sie zeigen: beim Regal mit der
 *  Abweichung des Messfachs, im Ziel auch mit deren Entwurf. → {was, now, next} */
export function preview(drafts, data, d) {
  const trim = trimOf(data, d), now = storedValue(data, d)
  const slot = hasTrim(d) ? draftDelta(drafts, data, refSlot(data, d)) : 0
  const at = (v) => (v == null ? null : round(v + trim))
  return { was: at(d.base), now: at(now), next: shown(at(now), d.delta + slot, isFlipped(d)) }
}

/** Nach jedem Laden: schon Gespeichertes entfernen → {drafts, done: [Einträge]}. */
export function reconcile(drafts, data) {
  const done = drafts.filter(d => draftState(drafts, data, d).state === 'saved')
  return { drafts: done.length ? drafts.filter(d => !done.includes(d)) : drafts, done }
}

/** Entwurf behalten: ab jetzt gilt der neue gespeicherte Wert als Ausgangspunkt. */
export const rebase = (drafts, data, d) =>
  drafts.map(o => (o === d ? { ...o, base: storedValue(data, o) ?? o.base } : o))

/** Was an den Server geht. */
export const payload = (drafts) => drafts.map(({ label, base, ...c }) => c)

/* Entwürfe überstehen ein Neuladen der Seite (nur dieser Tab). Gesperrter oder voller
   Speicher darf die Seite nicht anhalten, soll aber zu sehen sein. */
export function loadDrafts(storage) {
  try {
    // Schon der Zugriff wirft, wenn der Browser den Speicher sperrt.
    const list = JSON.parse((storage ?? globalThis.sessionStorage)?.getItem(STORE_KEY) || '[]')
    return Array.isArray(list)
      ? list.filter(d => d && typeof d.key === 'string' && Number.isFinite(d.delta) && Number.isFinite(d.base)) : []
  } catch (e) {
    console.warn('calibration drafts not readable', e)
    return []
  }
}

export function storeDrafts(drafts, storage) {
  try {
    const store = storage ?? globalThis.sessionStorage
    if (drafts.length) store?.setItem(STORE_KEY, JSON.stringify(drafts))
    else store?.removeItem(STORE_KEY)
  } catch (e) { console.warn('calibration drafts not stored', e) }
}
