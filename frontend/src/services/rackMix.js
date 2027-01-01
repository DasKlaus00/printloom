/* Verschieden gebaute Regale im Setup: aus dem gespeicherten Stand werden Formularzeilen und
   zurück. Ohne Oberfläche, damit es sich prüfen lässt. Speichern: PUT /rack-manager/racks. */
import { tr } from './i18n'
import { rackOf, isCompact } from './rackUtils'
import { parseNumber, topLimitBody } from './rackForm'
import { COMPACT_DEFAULT_SLOTS } from './hardware'

/** Startwerte einer Bauart, wenn ein Regal sie neu bekommt. */
export const KIND_DEFAULTS = {
  standard: { slots: 6, height: 50, magazine: true, clearance: 8, topOpen: true, topLimit: null },
  compact:  { slots: COMPACT_DEFAULT_SLOTS, height: 16, magazine: false, clearance: 8, topOpen: true, topLimit: null },
}

export const newRow = (nr, kind = 'standard') => ({ nr, kind, content: 'both', ...KIND_DEFAULTS[kind] })

/** Gespeichertes Regal → eine Zeile je Regal. */
export function mixRows(rackData) {
  return Array.from({ length: rackData?.num_racks ?? 0 }, (_, i) => {
    const r = rackOf(rackData, i + 1)
    const kind = isCompact(r) ? 'compact' : 'standard'
    return { ...newRow(i + 1, kind),
             content: (rackData.mixed && r.content) || 'both',
             slots: r.slots_per_rack, height: r.slot_height_mm,
             magazine: (r.magazine_slot ?? 0) > 0, magazineSlot: r.magazine_slot || 0,
             ...(kind === 'compact' ? { clearance: r.compact_clearance_mm ?? 8,
               // „zu“ ist nur dann eine Angabe, wenn das Kompakt-Regal schon eingerichtet wurde.
               topOpen: rackData.mixed || rackData.compact_configured ? !!r.compact_top_open : true,
               topLimit: r.compact_top_limit_mm ?? null } : {}) }
  })
}

/** Zeilen auf `n` Regale bringen; vorhandene bleiben. Ein gespeichertes Regal kommt so zurück, wie
    es gespeichert ist: Mit Startwerten ginge seine Höhengrenze still verloren. */
export function resizeRows(rows, n, rackData) {
  const saved = mixRows(rackData)
  return Array.from({ length: Math.max(1, Math.min(10, n)) }, (_, i) => rows[i] ?? saved[i] ?? newRow(i + 1))
}

/* Was für Regal `nr` über dem obersten Fach schon bekannt ist: das Gemerkte und der gemeinsame Wert,
   je Angabe das strengere. Nichts bekannt → undefined (Startwerte). */
function knownTop(nr, d) {
  const kept = d?.compact_tops_kept?.[nr]
  const shared = d?.compact_configured || d?.compact_top_limit_mm != null
  if (!kept && !shared) return undefined
  const limits = [kept?.compact_top_limit_mm, shared ? d.compact_top_limit_mm : null].filter(v => v != null)
  return { topOpen: kept?.compact_top_open !== false && !(d.compact_configured && !d.compact_top_open),
    topLimit: limits.length ? Math.min(...limits) : null }
}

/** Andere Bauart: deren Startwerte, der Inhalt bleibt. Was über dem obersten Fach eingetragen ist,
    kommt mit der Bauart „Kompakt“ wieder: erst das im Formular, sonst das beim Server Bekannte. */
export function withKind(row, kind, rackData) {
  if (row.kind === kind) return row
  const top = row.kind === 'compact' ? { topOpen: row.topOpen, topLimit: row.topLimit }
    : row.top ?? knownTop(row.nr, rackData)
  const next = { ...newRow(row.nr, kind), content: row.content }
  if (!top) return next
  return kind === 'compact' ? { ...next, ...top } : { ...next, top }
}

/** Zeilen → {body, errors}. errors: Regalnummer → Text, leer = alles gültig. */
export function mixBody(rows, limits = {}) {
  const racks = {}, errors = {}
  for (const r of rows) {
    const compact = r.kind === 'compact'
    const read = { slots_per_rack: r.slots, slot_height_mm: r.height, ...(compact ? { compact_clearance_mm: r.clearance } : {}) }
    const out = { rack_type: r.kind, content: r.content }
    for (const [key, raw] of Object.entries(read)) {
      const { value, error } = parseNumber(raw, key, limits)
      if (error) errors[r.nr] ??= `${tr(FIELD[key])}: ${error}`
      else out[key] = value
    }
    if (compact) {
      const top = topLimitBody(r, limits)
      if (top.error) errors[r.nr] ??= `${tr('Höchster Druck im obersten Fach (mm)')}: ${top.error}`
      else Object.assign(out, top.body)
    }
    // Ein Magazin, das höher als direkt über den Fächern liegt, behält seine Nummer.
    else out.magazine_slot = !r.magazine ? 0 : Math.max(r.magazineSlot || 0, (out.slots_per_rack ?? 0) + 1)
    racks[r.nr] = out
  }
  return { body: { num_racks: rows.length, racks }, errors }
}
const FIELD = { slots_per_rack: 'Fächer', slot_height_mm: 'Fachhöhe (mm)', compact_clearance_mm: 'Zugabe über dem Druck (mm)' }

/** Passt der Aufbau zum Betrieb? Ohne Ablage oder ohne Nachschub hält die Farm sofort an. */
export function mixProblems(rows) {
  const has = (...c) => rows.some(r => c.includes(r.content))
  return [
    !has('both', 'prints') && 'Kein Regal nimmt fertige Drucke auf.',
    !has('both', 'empty') && 'In keinem Regal liegen leere Platten.',
  ].filter(Boolean)
}

const holdsPlates = (r) => r.kind === 'compact' && (r.content === 'both' || r.content === 'empty')

/** Leere Platten im Kompakt-Regal: {ask, known, fresh}.
 *  ask: Der Schritt fragt nach der Zahl. known: so viele sind dort schon eingetragen, gezählt nur
 *  in Regalen, die vorher und nachher einzelne Platten halten. fresh: Mindestens ein Regal ist
 *  dafür neu; dann muss die Zahl eingetippt und immer gespeichert werden, sonst hielte die Farm
 *  belegte Fächer für frei. */
export function platePlan(rows, rackData) {
  const before = new Set(mixRows(rackData).filter(holdsPlates).map(r => r.nr))
  const now = rows.filter(holdsPlates).map(r => r.nr)
  return {
    ask: now.length > 0,
    known: (rackData?.empty_plates ?? []).filter(k => now.includes(parseInt(k)) && before.has(parseInt(k))).length,
    fresh: now.some(nr => !before.has(nr)),
    // Nur diese Marken setzt das Eintragen neu (rack_store.place_empty_plates); Platten in einem
    // Original-Regal ohne Magazin bleiben, wo sie sind.
    marks: (rackData?.empty_plates ?? []).filter(k => now.includes(parseInt(k))),
  }
}
