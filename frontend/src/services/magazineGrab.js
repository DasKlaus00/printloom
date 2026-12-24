/* Leere Platte aus dem Magazin holen und abbuchen — EINE Stelle für Steuerung und
   Drucker-Tab. Der Zähler bestimmt die Greifhöhe (≈ 1 mm je Platte): Stimmt er nicht,
   greift der Arm falsch. Deshalb steht jeder Zweifel in der Meldung.

   Wirft, wenn die Fahrt abgelehnt wurde — dann ist nichts gebucht. */
import { controlService, rackManagerService } from './api'
import { apiError } from './apiError'
import { tr } from './i18n'

export async function grabFromMagazine(rack, label, geometry) {
  const { data } = await controlService.runOp({ op: 'grab_magazine', rack, ...(geometry ? { geometry } : {}) })
  const out = { script: data?.script, counts: null, ok: true }
  try {
    const t = await rackManagerService.takeFromMagazine(rack)
    if (Array.isArray(t?.data?.magazine_counts)) out.counts = t.data.magazine_counts
  } catch (e) {
    return { ...out, ok: false, msg: tr('Magazin R{0}: Bestand nicht gebucht ({1}) — im Regal von Hand eintragen, sonst greift der Arm in falscher Höhe', rack, apiError(e)) }
  }
  out.msg = data?.running
    ? tr('{0} — fährt noch. Der Bestand ist schon um 1 gesenkt; bricht die Fahrt ab, bitte im Regal berichtigen.', label)
    : tr('{0} — OK', label)
  return out
}
