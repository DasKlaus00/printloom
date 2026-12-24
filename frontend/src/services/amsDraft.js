/* Manuelle AMS-Zuordnung eines Jobs: erst vollständig wählen, dann „Übernehmen“
   (seit v1.1.94). Vorher ging schon die erste Auswahl samt Positions-Vorgaben für die
   übrigen Filamente an den Server, und die Auswahl verschwand. */

/** "1,3,0" → [1,3,0]; null, wenn nicht für jedes Filament ein Eintrag da ist. */
export function parseMapping(value, count) {
  const parts = String(value ?? '').trim().split(',').map(s => parseInt(s.trim(), 10))
  return parts.length === count && parts.every(n => !isNaN(n)) ? parts : null
}

/** Anzeige vor der ersten Auswahl. Fehlt ein Fach, bleibt es offen (null), nie 0. */
export function initialMapping(value, filaments, amsSlots) {
  return parseMapping(value, filaments.length)
    ?? filaments.map((_, i) => amsSlots[i]?.gid ?? null)
}

/** Darf übernommen werden? Jedes Fach muss es im AMS geben, und es muss neu sein. */
export function canApplyMapping(draft, value, filaments, amsSlots) {
  if (!filaments.length || draft.length !== filaments.length) return false
  if (!draft.every(gid => amsSlots.some(s => s.gid === gid))) return false
  return draft.join(',') !== String(value ?? '').trim()
}
