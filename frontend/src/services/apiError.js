/* Fehler einer API-Anfrage als ein verständlicher Satz (seit v1.1.65).
   ──────────────────────────────────────────────────────────────────────────────────
   FastAPI liefert `detail` als Text, als Liste (Pydantic-Prüfung, 422) oder als Objekt
   ({error, message, problems}). Bis v1.1.64 stand an ~70 Stellen
   `e.response?.data?.detail ?? e.message`: Ein Objekt landete als React-Kind auf der
   Seite (Absturz „Minified React error #31") oder als rohes JSON, ein Netzfehler als
   englisches „Network Error".

   apiError(e, fallback) → Text für die Anzeige (durch tr()).
   apiDetail(e)          → das rohe `detail`, nur für Entscheidungen (z. B. === 'CODE').
   Ein Quelltext-Test hält `response?.data?.detail` aus allen anderen Dateien heraus. */
import { tr, trProblem } from './i18n'

export function apiDetail(e) {
  return e?.response?.data?.detail
}

function _pydanticItem(x) {
  if (!x || typeof x !== 'object') return String(x ?? '')
  const where = Array.isArray(x.loc) ? x.loc.filter(p => p !== 'body').join('.') : ''
  return where ? `${where}: ${tr(x.msg || '')}` : tr(x.msg || '')
}

// Griff und Ablegen im Kompakt-Regal: dieselben Sätze als Ablehnung und als Halt der Farm.
const COMPACT_GRIP = [
  [/^Fach (\S+): Was in Fach (\S+) liegt, reicht zu weit herauf, der Greifer passt nicht unter die leere Platte$/,
    'Fach {0}: Was in Fach {1} liegt, reicht zu weit herauf, der Greifer passt nicht unter die leere Platte'],
  [/^Über Fach 1 ist nicht genug frei, um die Platte aus Fach (\S+) anzuheben$/,
    'Über Fach 1 ist nicht genug frei, um die Platte aus Fach {0} anzuheben'],
  [/^Regal (\d+): Der Arm hebt beim Ablegen zu hoch an, die Platte stieße an die darüber \(Kalibrierung, Ablegen\)$/,
    'Regal {0}: Der Arm hebt beim Ablegen zu hoch an, die Platte stieße an die darüber (Kalibrierung, Ablegen)'],
  [/^Fach (\S+): Hier passen höchstens (\S+) mm, sonst stößt der Druck über dem obersten Fach an$/,
    'Fach {0}: Hier passen höchstens {1} mm, sonst stößt der Druck über dem obersten Fach an'],
  [/^Höhe des Drucks unbekannt, und über dem obersten Fach ist nur begrenzt Platz — nicht in Fach (\S+) gelegt$/,
    'Höhe des Drucks unbekannt, und über dem obersten Fach ist nur begrenzt Platz — nicht in Fach {0} gelegt'],
]

/* → übersetzter Satz oder null. */
export function trCompactGrip(text) {
  for (const [pattern, key] of COMPACT_GRIP) {
    const m = text.match(pattern)
    if (m) return tr(key, ...m.slice(1))
  }
  return null
}

// Feste Ablehnungen mit eingesetzten Zahlen: erst zerlegen, dann die Vorlage übersetzen.
function _trDetail(d) {
  let m
  const grip = trCompactGrip(d)
  if (grip) return grip
  if ((m = d.match(/^Fach (\S+): Bis dicht darunter reicht der Druck aus Fach (\S+), der Greifer passt nicht dazwischen — ein höheres Fach nehmen$/)))
    return tr('Fach {0}: Bis dicht darunter reicht der Druck aus Fach {1}, der Greifer passt nicht dazwischen — ein höheres Fach nehmen', m[1], m[2])
  if ((m = d.match(/^Fach (\S+): Das Fach darunter ist belegt, der Greifer passt nicht dazwischen — ein höheres Fach nehmen$/)))
    return tr('Fach {0}: Das Fach darunter ist belegt, der Greifer passt nicht dazwischen — ein höheres Fach nehmen', m[1])
  if ((m = d.match(/^Regal (\d+): Der Arm hebt beim Holen zu hoch an, die Platte stieße an die darüber \(Kalibrierung, „Platte aufnehmen“\)$/)))
    return tr('Regal {0}: Der Arm hebt beim Holen zu hoch an, die Platte stieße an die darüber (Kalibrierung, „Platte aufnehmen“)', m[1])
  if ((m = d.match(/^Fach (\S+): Dort liegt eine leere Platte — erst herausnehmen, dann sperren$/)))
    return tr('Fach {0}: Dort liegt eine leere Platte — erst herausnehmen, dann sperren', m[1])
  if ((m = d.match(/^Fach (\S+) ist belegt oder für einen Druck reserviert — sperren geht nur bei einem leeren Fach$/)))
    return tr('Fach {0} ist belegt oder für einen Druck reserviert — sperren geht nur bei einem leeren Fach', m[1])
  if ((m = d.match(/^Fach (\S+) ist für den Arm nicht erreichbar — erst die Farm stoppen und das Regal neu einmessen$/)))
    return tr('Fach {0} ist für den Arm nicht erreichbar — erst die Farm stoppen und das Regal neu einmessen', m[1])
  if ((m = d.match(/^Fach (\S+): Dort liegt kein fertiger Druck — nichts zu entnehmen$/)))
    return tr('Fach {0}: Dort liegt kein fertiger Druck — nichts zu entnehmen', m[1])
  if ((m = d.match(/^Der Arm lagert gerade in Fach (\S+) ein — erst danach entnehmen$/)))
    return tr('Der Arm lagert gerade in Fach {0} ein — erst danach entnehmen', m[1])
  return tr(d)
}

/** Ein Ablehnungsgrund, den der Server als Feld statt als Fehler schickt. */
export const trReason = (text) => _trDetail(text)

export function apiError(e, fallback) {
  if (!e) return fallback ?? tr('Unbekannter Fehler')
  const res = e.response
  if (!res) {
    if (e.code === 'ECONNABORTED' || /timeout/i.test(e.message || '')) {
      return tr('Zeitüberschreitung — der Server hat nicht rechtzeitig geantwortet')
    }
    if (e.code === 'ERR_NETWORK' || e.message === 'Network Error') return tr('Server nicht erreichbar')
    return e.message ? tr(e.message) : (fallback ?? tr('Unbekannter Fehler'))
  }
  const d = res.data?.detail
  if (typeof d === 'string' && d) {
    if (d === 'FREMDE_HERKUNFT') return tr('Anfrage abgelehnt: Sie kam nicht von der Printloom-Oberfläche')
    if (d === 'DATEI_UNLESBAR') return tr('Eine Datendatei ist unlesbar — System → Datenspeicher')
    return _trDetail(d)
  }
  if (Array.isArray(d) && d.length) return d.map(_pydanticItem).join(' · ')
  if (d && typeof d === 'object') {
    if (Array.isArray(d.problems) && d.problems.length) return d.problems.map(trProblem).join(' · ')
    if (d.message) return tr(d.message)
    if (d.error) return tr(d.error)
  }
  if ([502, 503, 504].includes(res.status)) return tr('Server antwortet nicht (HTTP {0})', res.status)
  return fallback ?? tr('Fehler {0}', res.status)
}
