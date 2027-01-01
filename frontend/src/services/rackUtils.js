// Shared rack slot utilities — used by AutoFarm and Projekt pages.
import { tr } from './i18n'
import { COMPACT_DEFAULT_SLOTS, SLOT_Z_EXTRA } from './hardware'

export function parseSlotKey(key) {
  const parts = String(key ?? '1-1').split('-')
  return parts.length === 2 ? [+parts[0], +parts[1]] : [1, +parts[0]]
}

/** Was an EINEM Regal gilt. Sind die Regale verschieden gebaut, liefert das Backend je Regal
 *  einen Eintrag in `racks` (nr, rack_type, slots, slot_height_mm, magazine_slot, content);
 *  die Felder daneben sind nur die gemeinsamen Vorgaben. `rackData.slots` bleibt die Fachliste. */
export function rackOf(rackData, nr) {
  const own = rackData?.mixed ? (rackData.racks ?? []).find(r => r.nr === +nr) : null
  if (!own) return rackData
  const { slots, ...rest } = own
  return { ...rackData, ...rest, slots_per_rack: slots }
}

/** Alle Regale, die wirklich dastehen, für die Anzeige.
 *  marks: Hier liegen leere Platten einzeln in den Fächern, je Fach markiert. */
export function racksOf(rackData) {
  const n = rackData?.num_racks ?? 0
  return Array.from({ length: n }, (_, i) => {
    const r = rackOf(rackData, i + 1)
    const content = (rackData.mixed && r.content) || 'both'
    const supply = content === 'both' || content === 'empty'
    const mag = +(r.magazine_slot ?? 7) || 0
    return { nr: i + 1, rack_type: r.rack_type, compact: isCompact(r), content, slots: +r.slots_per_rack || 0,
             slotMm: +r.slot_height_mm || 50, magazineSlot: mag,
             magazine: supply && mag > 0 ? +(rackData.magazine_counts?.[i] ?? 0) : null,
             marks: supply && mag <= 0 }
  }).filter(r => r.content !== 'none')
}

/* ── Kompakt-Regal (seit v1.1.80) ──────────────────────────────────────────
   Welches Fach ein Druck bekommt, sagt das Backend (/autofarm/forecast).
   FACH 1 IST OBEN (seit v1.1.81). Gerechnet wird mit der Höhe (1 = unten).
   Leere Platten im letzten Regal, von oben oder von unten (compact_plates_start), Drucke ab
   Regal 1 Fach 1, nur angehängt; zwischen Druck und leerer Platte bleibt ein Fach frei. */
export const isCompact = (rackData) => String(rackData?.rack_type ?? '').toLowerCase() === 'compact'

/** Welche Fachnummer steht in Zeile `row` (0 = oberste Zeile) der Regal-Ansicht?
 *  Original-Regal: oben das höchste Fach (Magazin), Kompakt-Regal: oben Fach 1. */
export const slotForRow = (rackData, row, spr) => (isCompact(rackData) ? row + 1 : spr - row)

/** Woher der Arm die nächste leere Platte holt, [Regal, Fach] oder null. Das Backend entscheidet
 *  (rack_logic.compact_plate_source: die unterste des höchsten Regals). */
export const compactPlateSource = (rackData) => rackData?.next_plate ?? null

/** Sind leere Platten eingetragen, an die der Arm gerade nicht kommt (rack_logic.compact_tight)? */
export const compactPlatesOutOfReach = (rackData) =>
  !compactPlateSource(rackData) && (rackData?.empty_plates ?? []).length > 0

/** Fachliste ["3-6", "3-7", …] → zusammenhängende Bereiche, letztes Regal zuerst. */
export function plateRanges(keys) {
  const list = (keys ?? []).map(parseSlotKey).sort((a, b) => (b[0] - a[0]) || (a[1] - b[1]))
  const out = []
  for (const [rack, f] of list) {
    const last = out[out.length - 1]
    if (last && last.rack === rack && last.to === f - 1) last.to = f
    else out.push({ rack, from: f, to: f })
  }
  return out
}

/** Startwerte für den Setup-Schritt „Regal" (Kompakt). Solange der Schritt noch nie
 *  gespeichert wurde (compact_configured), sind „oben offen" und die Plattenzahl aus der
 *  API nur Rückfälle (zu, 0) — dann gelten die Vorgaben. */
export const COMPACT_PLAN_DEFAULTS = {
  nr: 3, spr: COMPACT_DEFAULT_SLOTS, pitch: 16, topOpen: true, topLimit: null, clearance: 8, plates: 18, start: 'top',
}
export function compactPlanFrom(rack) {
  const d = { ...COMPACT_PLAN_DEFAULTS }
  if (!isCompact(rack)) return d
  if (rack.num_racks) d.nr = rack.num_racks
  if (rack.slots_per_rack) d.spr = rack.slots_per_rack
  if (rack.slot_height_mm) d.pitch = rack.slot_height_mm
  if (rack.compact_clearance_mm != null) d.clearance = rack.compact_clearance_mm
  if (rack.compact_plates_start) d.start = rack.compact_plates_start
  const marked = (rack.empty_plates ?? []).length
  if (rack.compact_configured) d.topOpen = !!rack.compact_top_open
  // Fehlt der Wert (älterer Stand), gilt wie bisher: keine Grenze.
  d.topLimit = rack.compact_top_limit_mm ?? null
  if (rack.compact_configured || marked) d.plates = marked
  return d
}

/** Sollen die leeren Platten neu markiert werden? Nur, wenn sich ihre Zahl oder
 *  die Regalzahl geändert hat. Sonst liegen sie, wo sie gespeichert sind: Nach fünf
 *  geholten Platten sind die untersten Fächer leer, und dorthin griffe der Arm. `baseNr` = Regalzahl
 *  beim Öffnen: Nach einem halben Speichern steht im Regal schon die neue. */
export function compactNeedsRemark(rack, nr, plates, baseNr = rack?.num_racks) {
  if (!isCompact(rack)) return true
  return +nr !== +baseNr || +plates !== (rack.empty_plates ?? []).length
}

/** Was geschieht mit den eingetragenen Platten (`old`), wenn `next` (Vorschau des Backends) gilt?
 *  `counted` = Zahl oder Regalzahl geändert, `movedFor` = Fächer, für die jemand bestätigt hat, dass die
 *  Platten dort liegen. Würde ein eingetragenes Fach leer, geht das nur mit dieser Bestätigung: Liegt dort
 *  noch eine Platte, legte der Arm einen Druck darauf ab. Verglichen werden Fächer, nie die gespeicherte
 *  Reihenfolge, denn die steht nach einem halben Speichern schon im Regal.
 *  Passt eine Bestätigung nicht mehr (`stale`), geht es erst nach einer neuen Entscheidung weiter.
 *  → { gone, ask, moved, stale, remark, blocked } */
export function plateChange({ old = [], next = [], counted, movedFor = '' }) {
  const gone = old.filter(k => !next.includes(k))
  const ask = next.length > 0 && gone.length > 0
  const moved = ask && movedFor === next.join()
  const stale = ask && !!movedFor && !moved
  return { gone, ask, moved, stale, remark: counted ? !ask || moved : moved, blocked: stale || (!!counted && ask && !moved) }
}

/** Fährt der Arm in jedem Regal schon mit diesem Fachabstand? Verglichen wird mit der
 *  Geometrie, nicht mit dem Regal: Weichen beide ab, plant die Farm anders, als er fährt. */
export function armPitchMatches(geometry, nr, pitch) {
  for (let r = 1; r <= nr; r++) {
    const gap = geometry?.rack_geo?.[String(r)]?.slot_gap ?? geometry?.storage?.slot_gap
    if (gap == null || !(Math.abs(+gap + SLOT_Z_EXTRA - pitch) < 0.01)) return false
  }
  return true
}

/** Höhe des untersten Fachs, wenn Fach 1 (oben) auf `firstZ` liegt. */
export const compactBottomZ = (firstZ, spr, pitch) => firstZ - (Math.max(1, +spr || 1) - 1) * pitch

/** Tiefster Punkt, den der Arm anfährt: unterstes Fach samt Absenken zum Lösen. Ohne
 *  bekannte Z-Grenze (compactReach = null) zählt nur die Fachhöhe. */
export const compactLowestZ = (geo, firstZ, spr, pitch) =>
  compactBottomZ(firstZ, spr, pitch) - (compactReach(geo, pitch, spr)?.release ?? 0)

/** Wie viele Fächer erreicht der Arm in Z? Über Fach 1 braucht er den Hub beim Holen
 *  und Einlegen (compact_lift_mm), unter dem untersten Fach das Absenken zum Lösen
 *  (magnet_release_mm) — wie ottoeject_motion._grab_compact/_store_compact. Nur eine
 *  Vorschau fürs Einrichten: Was wirklich gesendet wird, prüft das Backend gegen die
 *  Achsgrenzen. null = Z-Grenze unbekannt (Setup-Schritt „OTTOeject“ liest sie aus
 *  Klipper), dann wird nichts behauptet. */
export function compactReach(geo, pitch, spr) {
  const zmax = +geo?.machine_limits?.z
  const p = +pitch
  if (!(zmax > 0) || !(p > 0)) return null
  // Eingelernter Ablauf (seit v1.1.102) oder der feste („Klassisch“)
  const path = geo?.compact_path && geo.compact_path.on !== false ? geo.compact_path : null
  const lift = path ? Math.max(+path.store_high || 0, +path.store_in || 0, +path.grab_out || 0)
    : Math.max(0.5, +geo?.compact_lift_mm || 0)              // Untergrenze wie im Backend
  const release = Math.max(0, path ? Math.max(+path.store_release || 0, +path.grab_below || 0)
    : +geo?.magnet_release_mm || 0)
  const n = Math.max(1, +spr || 1)
  const need = Math.round(((n - 1) * p + lift + release) * 10) / 10
  const maxSlots = Math.max(0, Math.floor((zmax - lift - release) / p + 1e-6) + 1)
  return { zmax, lift, release, need, maxSlots, ok: n <= maxSlots }
}
