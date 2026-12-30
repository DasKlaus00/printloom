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
  // Der erste endgültige Halt zuerst: Ein ausgelassener Druck davor darf ihn nicht verdecken.
  const halt = plan.halt ?? (stop && !stop.continues ? stop : null)
  const unsureText = () => unsure.reason === 'height'
    ? tr('Ab „{0}“ ist die Vorschau unsicher: Die Druckhöhe ist unbekannt.', name(unsure.id))
    : unsure.reason === 'hours'
      ? tr('Ab „{0}“ ist die Vorschau unsicher: Die Betriebszeiten lassen keinen Start zu.', name(unsure.id))
      : tr('Ab „{0}“ ist die Vorschau unsicher: Die Druckdauer ist unbekannt.', name(unsure.id))
  if (!stop) return unsure ? unsureText() : plan.end ? tr('Läuft bis {0} durch.', clock(plan.end)) : ''
  const sentence = (s) => {
    const job = name(s.id)
    const trays = (s.trays ?? []).join(', ')
    const what = s.continues
      ? (s.kind === 'too_tall' ? tr('„{0}“ passt in kein Regal und wird ausgelassen.', job)
        : tr('Für „{0}“ fehlt ein Fach, die Farm macht mit dem nächsten Auftrag weiter.', job))
      : {
        no_slot: tr('fehlt ein Fach (bei „{0}“).', job),
        no_plate: tr('fehlt eine leere Platte (für „{0}“).', job),
        no_material: tr('fehlt das passende Filament (für „{0}“).', job),
        spool_short: tr('reicht das Filament nicht (AMS-Fach {0}, bei „{1}“).', trays, job),
        by_hand: tr('muss „{0}“ von Hand heraus.', job),
      }[s.kind]
    const lead = s.at
      ? (s.continues ? tr('Gegen {0}:', clock(s.at)) : tr('Läuft bis {0}, danach', clock(s.at)))
      : unsure ? tr('Zeitpunkt unbekannt:')
        : s.continues ? tr('Gleich zu Beginn:') : tr('Schon beim ersten Druck')
    return `${lead} ${what}`
  }
  const first = halt ?? stop
  const earlier = stop.id !== first.id || stop.kind !== first.kind ? stop : null
  return [sentence(first), earlier && sentence(earlier), unsure && unsureText()].filter(Boolean).join(' ')
}

const STOPS = ['paused', 'halted', 'waiting', 'estop']

/** Was über der Zeitleiste steht: { tone: 'good' | 'warn' | 'plain', text, detail }. Die Uhrzeiten
    gelten nur, wenn jetzt gearbeitet wird: Steht die Farm, sagt die erste Zeile das samt Grund.
    Grün nur bei laufender Farm, ohne Halt, Unsicherheit oder unbekannte Spule. */
export function previewLine(plan, ctx) {
  const { tr, trFarm } = ctx
  const what = headline(plan, ctx)
  const { farm } = plan
  const trouble = !!(plan.stop || plan.unsure || plan.spool_unknown != null)
  if (STOPS.includes(farm?.state)) {
    const reason = farm.state === 'estop' ? tr('Notaus ausgelöst.')
      : farm.title ? tr(farm.title)
        : farm.error ? trFarm(farm.error)
          : farm.state === 'paused' ? tr('Pausiert.') : tr('Grund unbekannt.')
    return { tone: 'warn', text: tr('Die Farm steht: {0}', reason),
      detail: what ? tr('Wenn sie weiterläuft: {0}', what) : '' }
  }
  if (farm?.state === 'off') {
    return { tone: trouble ? 'warn' : 'plain', text: what ? tr('Wenn du jetzt startest: {0}', what) : '', detail: '' }
  }
  return { tone: trouble ? 'warn' : farm?.state === 'running' ? 'good' : 'plain', text: what, detail: '' }
}

const SEEN = 'printloom.nightReport'

/* Je Gerät gemerkt. Zurückgestellte und fehlgeschlagene Aufträge bleiben stehen, auch nach dem
   Schließen; die Karte kommt erst wieder, wenn sich daran etwas ändert. */
const byEstop = (farm) => farm?.state === 'off' && farm.stop_reason === 'Notaus'
// Der Notaus zählt eigens: „von Hand gestoppt“ und „Notaus“ sähen sonst gleich aus.
export const signature = (r) => JSON.stringify([(r.open ?? []).map(o => [o.id, o.status]), r.farm?.state,
  r.farm?.error ?? null, ...(byEstop(r.farm) ? ['Notaus'] : [])])

// Der Server lehnt einen unlesbaren Zeitpunkt ab, die Karte käme dann nie wieder.
const validSince = (s) => typeof s === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(s) && !Number.isNaN(Date.parse(s))

export function loadSeen(storage = localStorage) {
  try {
    const { since, ...rest } = { ...JSON.parse(storage.getItem(SEEN)) }
    return validSince(since) ? { since, ...rest } : rest
  } catch { return {} }
}
export function saveSeen(report, storage = localStorage) {
  const seen = { since: report.now, signature: signature(report) }
  try { storage.setItem(SEEN, JSON.stringify(seen)) } catch { /* privater Modus: Karte kommt wieder */ }
  return seen
}

export function hasNews(report, seen) {
  if (report.done.length || report.failed.length) return true
  const { farm } = report
  const trouble = report.open.length > 0 || ['paused', 'waiting'].includes(farm.state)
    || byEstop(farm) || (farm.state === 'off' && !!farm.error)
  return trouble && seen.signature !== signature(report)
}
