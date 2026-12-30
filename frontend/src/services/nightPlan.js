/* Texte für die Vorschau und den Bericht (Rechnung: backend services/night_plan.py). */

/** „04:20 Uhr“, an einem anderen Tag mit Wochentag. Der Server liefert Zeitpunkte mit Zone. */
export function clockText(iso, loc, tr, now = new Date()) {
  const d = new Date(iso)
  const time = d.toLocaleTimeString(loc, { hour: '2-digit', minute: '2-digit' })
  const text = d.toDateString() === now.toDateString() ? time : `${d.toLocaleDateString(loc, { weekday: 'short' })} ${time}`
  return tr('{0} Uhr', text)
}

/** Der eine Satz über der Zeitleiste. `name(id)`: Titel des Jobs. */
export function headline(plan, { tr, clock, name }) {
  const { stop, unsure } = plan
  const unsureText = () => unsure.reason === 'height'
    ? tr('Ab „{0}“ ist die Vorschau unsicher: Die Druckhöhe ist unbekannt.', name(unsure.id))
    : unsure.reason === 'hours'
      ? tr('Ab „{0}“ ist die Vorschau unsicher: Die Betriebszeiten lassen keinen Start zu.', name(unsure.id))
      : tr('Ab „{0}“ ist die Vorschau unsicher: Die Druckdauer ist unbekannt.', name(unsure.id))
  if (!stop) return unsure ? unsureText() : plan.end ? tr('Läuft bis {0} durch.', clock(plan.end)) : ''
  const job = name(stop.id)
  const trays = (stop.trays ?? []).join(', ')
  const what = stop.continues
    ? (stop.kind === 'too_tall' ? tr('„{0}“ passt in kein Regal und wird ausgelassen.', job)
      : tr('Für „{0}“ fehlt ein Fach, die Farm macht mit dem nächsten Auftrag weiter.', job))
    : {
      no_slot: tr('fehlt ein Fach (bei „{0}“).', job),
      no_plate: tr('fehlt eine leere Platte (für „{0}“).', job),
      no_material: tr('fehlt das passende Filament (für „{0}“).', job),
      spool_short: tr('reicht das Filament nicht (AMS-Fach {0}, bei „{1}“).', trays, job),
      by_hand: tr('muss „{0}“ von Hand heraus.', job),
    }[stop.kind]
  const lead = stop.at
    ? (stop.continues ? tr('Gegen {0}:', clock(stop.at)) : tr('Läuft bis {0}, danach', clock(stop.at)))
    : unsure ? tr('Zeitpunkt unbekannt:')
      : stop.continues ? tr('Gleich zu Beginn:') : tr('Schon beim ersten Druck')
  return unsure ? `${lead} ${what} ${unsureText()}` : `${lead} ${what}`
}

const SEEN = 'printloom.nightReport'

/* Je Gerät gemerkt. Zurückgestellte und fehlgeschlagene Aufträge bleiben stehen, auch nach dem
   Schließen; die Karte kommt erst wieder, wenn sich daran etwas ändert. */
export const signature = (r) => JSON.stringify([(r.open ?? []).map(o => [o.id, o.status]), r.farm?.state, r.farm?.error ?? null])

export function loadSeen(storage = localStorage) {
  try { return JSON.parse(storage.getItem(SEEN)) ?? {} } catch { return {} }
}
export function saveSeen(report, storage = localStorage) {
  const seen = { since: report.now, signature: signature(report) }
  try { storage.setItem(SEEN, JSON.stringify(seen)) } catch { /* privater Modus: Karte kommt wieder */ }
  return seen
}

export function hasNews(report, seen) {
  if (report.done.length || report.failed.length) return true
  const trouble = report.open.length > 0 || ['paused', 'waiting'].includes(report.farm.state)
  return trouble && seen.signature !== signature(report)
}
