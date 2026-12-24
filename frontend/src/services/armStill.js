/* Wartet, bis der Arm steht. /control/klipper/position meldet `moving` aus Klippers
   idle_timeout; die Sollposition allein taugt nicht, sie steht während einer langen
   Einzelfahrt still. Einzelne Aussetzer der Abfrage werden überbrückt. */
import { tr } from './i18n'

const LIMIT_MS = 180000
const wait = (ms) => new Promise(r => setTimeout(r, ms))

export async function untilStill(read, alive = () => true, { pause = wait, now = Date.now } = {}) {
  const end = now() + LIMIT_MS
  while (alive()) {
    await pause(700)
    let data = null
    try { data = (await read())?.data } catch (e) { console.warn('Armposition nicht lesbar:', e?.message || e) }
    if (data?.moving === false) return
    if (now() > end) throw new Error(tr('Arm steht nach 3 Minuten noch nicht — nachsehen'))
  }
}
