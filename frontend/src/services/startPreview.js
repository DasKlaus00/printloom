/* Zeilen der Startvorschau: Job, Vorhersage und Zeiten zusammengeführt (reine Logik). */

/** Was die Farm bei vollem Regal tut, je nach Einstellung „Kein freies Regalfach“. */
export const WHEN_FULL = {
  pause: 'Der fertige Druck wartet im Drucker, bis Platz ist.',
  defer: 'Ohne freies Fach startet der Druck nicht, andere Aufträge kommen vorher dran.',
  stop:  'Die Farm stoppt, der fertige Druck bleibt im Drucker.',
  skip:  'Der Auftrag wird übersprungen.',
}
export const whenFull = (forecast) => WHEN_FULL[forecast?.full] ?? WHEN_FULL.pause

const REASONS = {
  rack_full:      'Kein Fach frei.',
  after_full:     'Kommt erst dran, wenn im Regal wieder Platz ist.',
  too_tall:       'Zu hoch für das Regal: wird ausgelassen.',
  by_hand:        'Zu hoch für den Arm: Die Farm wartet, bis du den Druck herausnimmst.',
  height_unknown: 'Höhe unbekannt: Die Farm druckt diese Datei nicht.',
}
const NO_PLATE = 'Dafür fehlt eine leere Platte: Die Farm wartet, bis du nachlegst.'

/** Dateiname ohne Endung, bei mehreren Platten mit der Platte. */
export const jobTitle = (j) => String(j.fileName ?? '').replace(/(\.gcode)?\.[^.]+$/i, '')
  + (j.plateTotal > 1 && j.plate != null ? ` (P${j.plate}/${j.plateTotal})` : '')

export function previewRows(jobs, forecast, timeline, numbers = {}) {
  const plan = Object.fromEntries((forecast?.jobs ?? []).map(f => [f.id, f]))
  const time = Object.fromEntries((timeline?.rows ?? []).map(r => [r.id, r]))
  let stuck = false                       // ab hier hängt die Zeit an einem Menschen
  return jobs.filter(j => plan[j.id]).map(j => {
    const f = plan[j.id], t = time[j.id] ?? {}
    const issues = [REASONS[f.reason], f.reason === 'rack_full' && whenFull(forecast), f.plate === false && f.reason !== 'after_full' && NO_PLATE].filter(Boolean)
    stuck ||= f.reason === 'after_full' || f.plate === false
    const row = { id: j.id, no: numbers[j.id] ?? null, name: jobTitle(j),
      slot: f.slot, source: f.source, magazine: f.magazine, sec: t.sec ?? 0, endAt: stuck || t.unsure ? null : t.endAt ?? null, issues }
    stuck ||= f.reason === 'rack_full' || f.reason === 'by_hand'
    return row
  })
}
