/* Rechnet den Tag- und Nachtplan aus: jetzige Reihenfolge, Vorschlag und ob er sich lohnt.
   Fächer, Platten und Spulen sagt das Backend für die gedachte Reihenfolge voraus; das liest nur. */
import { autofarmService } from './api'
import { better, needsHands, rate, SKIPPED, suggestOrder } from './dayNightPlan'
import { previewRows } from './startPreview'
import { ensureMeta, getCachedMeta, jobPrintSec, queueTimeline } from './useQueueEta'

const ROUNDS = 3        // Andere Reihenfolge, andere Spulenlage: so oft nachrechnen

export async function computePlan(jobs, night, now = Date.now()) {
  const [hist, settings] = (await Promise.all([autofarmService.getHistory(), autofarmService.getSettings()])).map(r => r.data)
  await Promise.all([...new Set(jobs.map(j => j.fileId))].map(ensureMeta))
  const active = jobs.filter(j => j.status !== 'pending'), waiting = jobs.filter(j => j.status === 'pending')
  const byId = Object.fromEntries(waiting.map(j => [j.id, j]))
  const running = queueTimeline(active, getCachedMeta, hist, settings, now)
  const startAt = running.finishAt?.getTime() ?? now
  // Ohne Ende des laufenden Drucks steht für keinen wartenden fest, ob er nachts beginnt.
  const runningUnknown = running.rows.some(r => r.unsure)

  const judge = async (ids) => {
    const forecast = (await autofarmService.forecast(ids, true)).data
    const skipped = new Set(forecast.jobs.filter(f => SKIPPED.has(f.reason)).map(f => f.id))
    const line = queueTimeline([...active, ...ids.map(i => byId[i]).filter(j => !skipped.has(j.id))], getCachedMeta, hist, settings, now)
    const times = Object.fromEntries(line.rows.map(r => [r.id, r]))
    const issues = Object.fromEntries(previewRows(ids.map(i => byId[i]), forecast, line).map(r => [r.id, r.issues]))
    const rated = rate(ids.map(id => times[id] ?? { id, sec: 0, startAt: null, endAt: null }), forecast, night)
    return { ids, forecast, skipped, ...rated,
      rows: rated.rows.map(r => ({ ...r, job: byId[r.id], issues: issues[r.id] ?? [], spool: forecast.spools?.[r.id] })) }
  }

  const current = await judge(waiting.map(j => j.id))
  const unknown = current.rows.filter(r => !r.skipped && !(r.sec > 0)).length
  if (runningUnknown) return { current, plan: current, helps: false, runningUnknown, unknown }

  const hands = needsHands(current.forecast)
  let plan = current
  for (let n = 0; n < ROUNDS; n++) {
    const items = waiting.map(j => ({ id: j.id, hand: hands.has(j.id),
      sec: current.skipped.has(j.id) ? 0 : jobPrintSec(j, getCachedMeta(j.fileId), hist).sec }))
    plan = await judge(suggestOrder(items, { startAt, night, settings }))
    const more = [...needsHands(plan.forecast)].filter(id => !hands.has(id))
    if (!more.length) break
    more.forEach(id => hands.add(id))
  }
  return { current, plan, helps: better(plan, current), runningUnknown, unknown }
}
