// Shared rack slot utilities — used by AutoFarm and Projekt pages.
import { tr } from './i18n'
import { COMPACT_DEFAULT_SLOTS, SLOT_Z_EXTRA } from './hardware'

export function parseSlotKey(key) {
  const parts = String(key ?? '1-1').split('-')
  return parts.length === 2 ? [+parts[0], +parts[1]] : [1, +parts[0]]
}

// Spielraum nach oben: ein Objekt darf so viele mm über die Oberkante seines
// obersten Fachs ragen, bevor ein weiteres Fach reserviert wird (Toleranz für
// den kleinen Überstand zum nächsten Tray). Beispiel @50mm/Fach + 20mm:
//   170mm → ceil((170-20)/50) = 3 Fächer · ≤70mm → 1 Fach.
// Default; pro Regal via rackData.slot_tolerance_mm überschreibbar (Backend:
// app/services/rack_logic.py DEFAULT_SLOT_TOLERANCE_MM).
export const SLOT_TOLERANCE_MM = 20

// Toleranz aus der Regal-Konfiguration (oder Default).
export function slotTolerance(rackData) {
  const t = rackData?.slot_tolerance_mm
  return (typeof t === 'number' && t >= 0) ? t : SLOT_TOLERANCE_MM
}

// Liegt im Fach DARÜBER schon eine Platte, gilt nur noch dieser Anteil der
// Fachhöhe (%). Grund: die Platte fährt nicht waagerecht auf ihre Endhöhe ein,
// sondern kommt ~25 mm höher herein und wird abgesenkt (ottoeject_motion.
// store_to_rack) — beim Holen wird sie genauso angehoben. Solange von unten nach
// oben gefüllt wird, ist das Fach darüber in dem Moment leer und der Hub hat
// Platz; über dem Magazin (nie leer) und unter einem belegten Fach nicht.
// Backend: app/services/rack_logic.py DEFAULT_STACKED_PCT.
export const SLOT_STACKED_PCT = 50

export function stackedPct(rackData) {
  const v = rackData?.slot_stacked_pct
  return (typeof v === 'number' && v >= 0 && v <= 100) ? v : SLOT_STACKED_PCT
}

export function slotsNeeded(h, slotH, tol = SLOT_TOLERANCE_MM) {
  if (!h || h <= 0) return 1
  const sh = slotH || 50
  return Math.max(1, Math.ceil((h - tol) / sh))
}

// Höchstes Objekt, das in `needed` Fächer passt — je nachdem, was oben liegt.
export function heightLimit(needed, slotH, tol = SLOT_TOLERANCE_MM,
                            plateAbove = false, pct = SLOT_STACKED_PCT) {
  const sh = slotH || 50
  return plateAbove
    ? (needed - 1) * sh + sh * Math.max(0, Math.min(100, pct)) / 100
    : needed * sh + tol
}

// Liegt in diesem Fach physisch eine Platte? Das Magazin zählt IMMER als belegt —
// es wird von Hand nachgefüllt, jederzeit.
export function slotHasPlate(rackNum, slotNum, rSlots, magazineSlot = 0, taken = null) {
  if (magazineSlot && +slotNum === +magazineSlot) return true
  const k = `${rackNum}-${slotNum}`
  if (taken?.has(k)) return true
  const s = rSlots?.[k]
  if (!s) return false                     // kein solches Fach → offene Luft
  if (s.empty_plate) return true
  const st = s.status ?? 'free'
  return st !== 'free' && st !== 'ready'
}

// Returns true if a stored object in a slot below extends into the given slot.
function isBlockedFromBelow(rackNum, slotNum, rSlots, slotH, tol = SLOT_TOLERANCE_MM,
                            pct = SLOT_STACKED_PCT) {
  const sh = slotH || 50
  for (let s = slotNum - 1; s >= 1; s--) {
    const k    = `${rackNum}-${s}`
    const objH = rSlots[k]?.object_height_mm ?? 0
    if (objH <= 0) continue
    const gap = slotNum - s
    const needed = slotsNeeded(objH, sh, tol)
    if (needed > gap) return true
    // Endet genau darunter und ist zu hoch, als dass hier noch eine Platte
    // einfahren könnte (sie kommt erhöht herein).
    if (needed === gap && objH > heightLimit(needed, sh, tol, true, pct)) return true
  }
  return false
}

/**
 * Find the best available slot for a new job.
 * Respects: existing slot statuses, job-assigned slots, clearance from tall objects below.
 */
export function autoSlot(jobs, rackData, heightMm, slotH) {
  if (isCompact(rackData)) {
    const taken = new Set(jobs.filter(j => !['done', 'error'].includes(j.status) && j.slot && j.slot !== '1-0')
      .map(j => j.slot))
    return compactStoreSlot(rackData, heightMm, taken) ?? '1-0'
  }
  const nr     = rackData?.num_racks      ?? 3
  const spr    = rackData?.slots_per_rack  ?? 6
  const rSlots = rackData?.slots          ?? {}
  const sh     = slotH || 50
  const tol    = slotTolerance(rackData)
  const pct    = stackedPct(rackData)
  const mag    = +(rackData?.magazine_slot ?? 0) || 0
  const needed = slotsNeeded(heightMm, sh, tol)

  // Expand each queued job's base slot to ALL slots it will physically occupy.
  const taken = new Set()
  jobs
    .filter(j => !['done', 'error'].includes(j.status) && j.slot)
    .forEach(j => {
      const [rn, sn] = parseSlotKey(j.slot)
      const h = j.computedHeight ?? j.objectHeight ?? j.object_height_mm ?? 0
      const n = slotsNeeded(h, sh, tol)
      for (let i = 0; i < n; i++) taken.add(`${rn}-${sn + i}`)
    })

  // 'free' und 'ready' (Bereit) gelten als belegbar — identisch zum Backend
  // (_find_slot_for_height), damit Vorschau und realer Lauf dasselbe Fach wählen.
  const available = (st) => st === 'free' || st === 'ready'

  const isFree = (r, s) => {
    const k = `${r}-${s}`
    if (!(k in rSlots)) return false
    if (!available(rSlots[k].status)) return false
    if (taken.has(k)) return false
    if (isBlockedFromBelow(r, s, rSlots, sh, tol, pct)) return false
    return true
  }

  for (let r = 1; r <= nr; r++) {
    for (let s = 1; s <= spr - needed + 1; s++) {
      // Liegt über dem obersten belegten Fach schon eine Platte, passt nur noch
      // der Stapel-Anteil der Fachhöhe (identisch zum Backend, sonst zeigt die
      // Vorschau ein anderes Fach als die Farm nimmt).
      // Nie ins Magazin-Fach (identisch zum Backend): ältere Anlagen können es
      // innerhalb der Fächer gespeichert haben.
      if (mag && s <= mag && mag <= s + needed - 1) continue
      if (heightMm > heightLimit(needed, sh, tol,
                                 slotHasPlate(r, s + needed, rSlots, mag, taken), pct)) continue
      if (Array.from({ length: needed }, (_, i) => isFree(r, s + i)).every(Boolean))
        return `${r}-${s}`
    }
  }
  // Fallback: first free slot anywhere (ignores clearance from below).
  // Die Platte darüber wird auch hier beachtet — dort ist es keine Frage der
  // Reihenfolge, sondern schlicht unmöglich (die Platte fährt erhöht ein).
  for (let r = 1; r <= nr; r++) {
    for (let s = 1; s <= spr; s++) {
      const k = `${r}-${s}`
      if (!(k in rSlots) || !available(rSlots[k].status) || taken.has(k)) continue
      if (mag && s === mag) continue   // auch im Rückfall nie das Magazin-Fach
      if (heightMm > heightLimit(needed, sh, tol,
                                 slotHasPlate(r, s + needed, rSlots, mag, taken), pct)) continue
      return k
    }
  }
  return '1-0'  // sentinel: rack full, no slot available
}

export function checkClearance(slotKey, heightMm, rackData, slotH) {
  const sh     = slotH || 50
  const tol    = slotTolerance(rackData)
  const pct    = stackedPct(rackData)
  const mag    = +(rackData?.magazine_slot ?? 0) || 0
  const needed = slotsNeeded(heightMm, sh, tol)
  const spr    = rackData?.slots_per_rack ?? 6
  const rSlots = rackData?.slots ?? {}
  const [rackNum, slotNum] = parseSlotKey(slotKey)
  const blocked = []

  // Check if this slot is blocked by a tall object in a lower slot
  if (isBlockedFromBelow(rackNum, slotNum, rSlots, sh, tol, pct)) {
    blocked.push(tr('Fach {0}-{1} (Objekt zu hoch)', rackNum, slotNum - 1))
  }

  // Liegt oben schon eine Platte, gilt nur der Stapel-Anteil — das ist der Fall,
  // der sonst erst beim Einfahren auffällt (Platte kommt erhöht herein).
  const above = slotNum + needed
  if (slotHasPlate(rackNum, above, rSlots, mag) &&
      heightMm > heightLimit(needed, sh, tol, true, pct)) {
    blocked.push(above === mag
      ? tr('Magazin darüber — hier passen nur {0} mm', Math.round(heightLimit(needed, sh, tol, true, pct)))
      : tr('Platte in Fach {0}-{1} darüber — hier passen nur {2} mm',
           rackNum, above, Math.round(heightLimit(needed, sh, tol, true, pct))))
  }

  // Check clearance slots above
  for (let i = 1; i < needed; i++) {
    const next = slotNum + i
    if (next > spr) { blocked.push(tr('Regal {0} hat nur {1} Fächer', rackNum, spr)); break }
    const k      = `${rackNum}-${next}`
    const status = rSlots[k]?.status ?? 'free'
    if (status !== 'free' && status !== 'ready') blocked.push(`Fach ${k} (${status})`)
  }
  return { ok: blocked.length === 0, needed, blocked }
}

/* ── Kompakt-Regal (seit v1.1.80) ──────────────────────────────────────────
   Gegenstück zu backend/app/services/rack_logic.py „Kompakt-Regal" — MUSS dasselbe
   Fach wählen, sonst zeigt die Vorschau ein anderes Fach, als die Farm nimmt.
   FACH 1 IST OBEN (seit v1.1.81). Gerechnet wird mit der Höhe (1 = unten).
   Leere Platten im letzten Regal ab Fach 1 (oberste zuerst gegriffen), Drucke ab
   Regal 1 Fach 1, nur angehängt; zwischen Druck und leerer Platte bleibt ein Fach frei. */
export const isCompact = (rackData) => String(rackData?.rack_type ?? '').toLowerCase() === 'compact'

/** Welche Fachnummer steht in Zeile `row` (0 = oberste Zeile) der Regal-Ansicht?
 *  Original-Regal: oben das höchste Fach (Magazin), Kompakt-Regal: oben Fach 1. */
export const slotForRow = (rackData, row, spr) => (isCompact(rackData) ? row + 1 : spr - row)

export function compactSpan(heightMm, rackData) {
  const pitch = +rackData?.slot_height_mm > 0 ? +rackData.slot_height_mm : 16
  const c = rackData?.compact_clearance_mm
  const clear = (typeof c === 'number' && c >= 0) ? c : 8
  const h = +heightMm || 0
  if (h <= 0) return 1
  // wie im Backend: erst runden, dann aufrunden (24 + 8) / 16 → 2, nicht 3
  return Math.max(1, Math.ceil(Math.round(((h + clear) / pitch) * 1e6) / 1e6))
}

function compactState(rackData, r, fach, taken) {
  const k = `${r}-${fach}`
  if (taken?.has(k)) return 'stored'
  const slot = rackData?.slots?.[k]
  if (!slot) return 'free'
  if (slot.empty_plate) return 'empty'
  const st = slot.status ?? 'free'
  return (st === 'free' || st === 'ready') ? 'free' : 'stored'
}

export function compactStoreSlot(rackData, heightMm, taken = new Set()) {
  const span = compactSpan(heightMm, rackData)
  const nr = +rackData?.num_racks || 3
  const spr = +rackData?.slots_per_rack || COMPACT_DEFAULT_SLOTS
  const fach = (h) => spr - h + 1          // Höhe (1 = unten) ↔ Fach (1 = oben)
  for (let r = 1; r <= nr; r++) {
    const st = {}                          // nach Höhe
    for (let h = 1; h <= spr; h++) st[h] = compactState(rackData, r, fach(h), taken)
    const stored = Object.keys(st).map(Number).filter(h => st[h] === 'stored')
    let s
    if (stored.length) s = Math.min(...stored) - span
    else if (rackData?.compact_top_open) s = spr
    else s = spr - span + 1
    if (s < 1) continue
    let ok = true
    for (let t = s; t <= Math.min(spr, s + span - 1); t++) if (st[t] !== 'free') ok = false
    const below = Object.keys(st).map(Number).filter(t => t < s && st[t] !== 'free')
    if (below.length && s - Math.max(...below) < 2) ok = false
    if (ok) return `${r}-${fach(s)}`
  }
  return null
}

/** Woher die nächste leere Platte kommt: oberste (kleinste Nummer) des höchsten Regals. */
export function compactPlateSource(rackData) {
  const marks = (rackData?.empty_plates ?? []).map(parseSlotKey)
  if (!marks.length) return null
  marks.sort((a, b) => (b[0] - a[0]) || (a[1] - b[1]))
  return marks[0]
}

/** Wo `count` neu eingelegte leere Platten liegen — wie im Backend
 *  (rack_logic.compact_fill_order): letztes Regal ab Fach 1 (oben), dann das davor. */
export function compactPlannedPlates(nr, spr, count) {
  const out = []
  for (let r = nr; r >= 1; r--) for (let f = 1; f <= spr && out.length < count; f++) out.push(`${r}-${f}`)
  return out
}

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
  nr: 3, spr: COMPACT_DEFAULT_SLOTS, pitch: 16, topOpen: true, clearance: 8, plates: 18,
}
export function compactPlanFrom(rack) {
  const d = { ...COMPACT_PLAN_DEFAULTS }
  if (!isCompact(rack)) return d
  if (rack.num_racks) d.nr = rack.num_racks
  if (rack.slots_per_rack) d.spr = rack.slots_per_rack
  if (rack.slot_height_mm) d.pitch = rack.slot_height_mm
  if (rack.compact_clearance_mm != null) d.clearance = rack.compact_clearance_mm
  const marked = (rack.empty_plates ?? []).length
  if (rack.compact_configured) d.topOpen = !!rack.compact_top_open
  if (rack.compact_configured || marked) d.plates = marked
  return d
}

/** Sollen die leeren Platten neu ab Fach 1 markiert werden? Nur, wenn sich ihre Zahl oder
 *  die Regalzahl geändert hat. Sonst liegen sie, wo sie gespeichert sind: Nach fünf
 *  geholten Platten sind Fach 1–5 leer, und dorthin griffe der Arm. `baseNr` = Regalzahl
 *  beim Öffnen: Nach einem halben Speichern steht im Regal schon die neue. */
export function compactNeedsRemark(rack, nr, plates, baseNr = rack?.num_racks) {
  if (!isCompact(rack)) return true
  return +nr !== +baseNr || +plates !== (rack.empty_plates ?? []).length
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

/** Fächer, in die ein eingelagerter Druck hineinragt — nach OBEN, also zu kleineren
 *  Nummern (nur Anzeige). */
export function compactCoveredSlots(rackData) {
  const out = new Set()
  if (!isCompact(rackData)) return out
  for (const [k, slot] of Object.entries(rackData?.slots ?? {})) {
    const h = slot?.object_height_mm
    if (!(h > 0)) continue
    const [r, f] = parseSlotKey(k)
    for (let i = 1; i < compactSpan(h, rackData) && f - i >= 1; i++) out.add(`${r}-${f - i}`)
  }
  return out
}

/** Höhe des untersten Fachs, wenn Fach 1 (oben) auf `firstZ` liegt. */
export const compactBottomZ = (firstZ, spr, pitch) => firstZ - (Math.max(1, +spr || 1) - 1) * pitch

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
