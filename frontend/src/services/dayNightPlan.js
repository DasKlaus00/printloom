/* Tag- und Nachtplan: lange Drucke in die Nacht, kurze an den Tag. Nur ein Vorschlag, reine
   Rechnung; umsortiert wird erst, wenn jemand ihn übernimmt.

   Nachts ist niemand da. Darum kommen Drucke, die jemand von Hand herausnehmen muss oder für
   die das Filament nicht reicht, an den Tag: Nachts hielten sie die Farm bis zum Morgen an. */
import { CHANGEOVER_SEC } from './useQueueEta'
import { gateStart, inWindow, nextWindowStart } from './operatingHours'

const KEY = 'printloom_night'
export const DEFAULT_NIGHT = { start: '22:00', end: '07:00' }
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/
export const validNight = (n) => HHMM.test(n?.start) && HHMM.test(n?.end) && n.start !== n.end

export function loadNight() {
  try {
    const n = JSON.parse(localStorage.getItem(KEY) || 'null')
    return validNight(n) ? { start: n.start, end: n.end } : DEFAULT_NIGHT
  } catch { return DEFAULT_NIGHT }
}
export function saveNight(n) {
  try { localStorage.setItem(KEY, JSON.stringify(n)) } catch (e) { console.warn('Nachtzeit nicht gemerkt:', e?.message || e) }
}

const week = (n) => Array(7).fill({ enabled: true, ...n })
export const isNight = (ms, night) => inWindow(new Date(ms), week(night))
const nightfall = (ms, night) => nextWindowStart(new Date(ms), week(night)).getTime()

/** Vorgeschlagene Reihenfolge der wartenden Drucke.
    items: [{ id, sec, hand }], `hand` = braucht einen Menschen. startAt: wann der laufende
    Druck fertig ist. Ohne Druckzeit lässt sich nichts planen: Die bleiben am Ende. */
export function suggestOrder(items, { startAt, night, settings }) {
  const gate = (t) => gateStart(t, settings?.operating_schedule, !!settings?.operating_hours_enabled)
  const next = (t) => t + CHANGEOVER_SEC * 1000
  const left = items.filter(i => i.sec > 0)
  const out = []
  let clock = startAt
  const shortest = (list) => list.reduce((a, b) => (b.sec < a.sec ? b : a))
  const longest = (list) => list.reduce((a, b) => (b.sec > a.sec ? b : a))
  const alone = (list) => (list.some(i => !i.hand) ? list.filter(i => !i.hand) : list)

  while (left.length) {
    const t = gate(next(clock))
    let pick
    if (isNight(t, night)) {
      pick = longest(alone(left))
    } else {
      const dusk = nightfall(t, night)
      // Vor der Nacht fertig, und danach kann es gleich weitergehen: Schließen vorher die
      // Betriebszeiten, ist das hier der letzte Start, und der soll lange drucken.
      const fits = left.filter(i => {
        const end = t + i.sec * 1000
        return end <= dusk && (left.length === 1 || gate(next(end)) === next(end))
      })
      const hand = fits.filter(i => i.hand)
      pick = fits.length ? shortest(hand.length ? hand : fits) : longest(alone(left))
    }
    out.push(pick)
    left.splice(left.indexOf(pick), 1)
    clock = t + pick.sec * 1000
  }
  return [...out, ...items.filter(i => !(i.sec > 0))].map(i => i.id)
}

const NEEDS_SPOOL = new Set(['short', 'no_material'])
/* Die Farm lässt diese Dateien aus: Sie kosten keine Zeit und brauchen niemanden. */
export const SKIPPED = new Set(['too_tall', 'height_unknown'])

/** Drucke, die selbst einen Menschen brauchen. Fehlende Platten und ein volles Regal zählen
    nicht: Die treffen in jeder Reihenfolge jemanden. */
export const needsHands = (forecast) => new Set((forecast?.jobs ?? [])
  .filter(f => f.reason === 'by_hand' || (!SKIPPED.has(f.reason) && NEEDS_SPOOL.has(forecast.spools?.[f.id]?.state)))
  .map(f => f.id))

/** Was braucht einen Menschen, und wann? 'before' = vor dem Start, 'after' = nach dem Druck,
    'during' = irgendwann mittendrin: Ob die Spule reicht, prüft vor dem Start niemand. */
export function needsPerson(plan, spool, full) {
  if (!plan || SKIPPED.has(plan.reason) || plan.reason === 'after_full') return null
  if (spool?.state === 'no_material') return 'before'
  // Vor der fehlenden Platte: Die legt man vorher ein, die knappe Spule hält trotzdem im Druck.
  if (spool?.state === 'short') return 'during'
  if (plan.plate === false) return 'before'
  if (plan.reason === 'by_hand' || (plan.reason === 'rack_full' && full !== 'defer' && full !== 'skip')) return 'after'
  return null
}

/** Eine Reihenfolge bewerten: Plattenwechsel in der Nacht, Halte in der Nacht, Ende.
    rows: Zeilen aus queueTimeline (nur wartende), forecast: Antwort von /autofarm/forecast.
    `open`: Drucke, deren Uhrzeit nicht feststeht. Sie zählen nirgends mit, Halte und Wechsel
    sind dann Mindestwerte, und ein Ende gibt es nicht. */
export function rate(rows, forecast, night) {
  const plan = Object.fromEntries((forecast?.jobs ?? []).map(f => [f.id, f]))
  let swaps = 0, stops = 0, open = 0, finishAt = null
  const out = rows.map(r => {
    const f = plan[r.id], when = needsPerson(f, forecast?.spools?.[r.id], forecast?.full)
    const skipped = SKIPPED.has(f?.reason)
    if (r.unsure && !skipped) {
      open++
      return { ...r, night: false, stop: false, person: when, skipped }
    }
    const dark = !skipped && isNight(r.startAt, night)
    // Fehlt auch die Platte, steht vor dem Start jemand da und nach dem Druck noch einmal.
    const last = when === 'before' && needsPerson({ ...f, plate: true }, null, forecast?.full) === 'after'
    const stop = !!when && (when === 'before' ? dark || (last && isNight(r.endAt, night)) : when === 'after' ? isNight(r.endAt, night)
      : dark || nightfall(r.startAt, night) < r.endAt)
    if (dark) swaps++
    if (stop) stops++
    if (!skipped) finishAt = r.endAt
    return { ...r, night: dark, stop, person: when, skipped }
  })
  return { rows: out, swaps, stops, open, finishAt: open ? null : finishAt }
}

/** Ist b besser als a? Mit verschieden vielen offenen Zeiten lässt sich das nicht sagen. Sonst erst weniger Halte in der Nacht, dann weniger Wechsel, dann früher fertig. */
export function better(b, a) {
  if ((a.open ?? 0) !== (b.open ?? 0)) return false
  if (b.stops !== a.stops) return b.stops < a.stops
  if (b.swaps !== a.swaps) return b.swaps < a.swaps
  return (a.finishAt ?? 0) - (b.finishAt ?? 0) > 5 * 60000
}
