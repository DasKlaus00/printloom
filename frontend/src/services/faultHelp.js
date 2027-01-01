/* Fehlerkarte (farm_help im Backend): feste Kennung → Beschriftung und Ausführung.
   Unbekannte Kennungen gibt es nicht als Knopf — lieber keiner als einer, der etwas
   anderes tut als erwartet. */
import { tr } from './i18n'
import { trCompactGrip } from './apiError'

// label: tr()-Schlüssel · page: springt dorthin · hold: kritisch, wird gehalten
export const FAULT_ACTIONS = {
  resume:                { label: '▶ Fortsetzen' },
  confirm_gripper_empty: { label: 'Greifer ist leer', hold: true, hint: 'Nur bestätigen, wenn du nachgesehen hast: Im Greifer hängt nichts.' },
  confirm_bed_empty:     { label: 'Druckbett ist leer', hold: true, hint: 'Nur bestätigen, wenn du nachgesehen hast: Auf dem Druckbett liegt nichts.' },
  confirm_both_empty:    { label: 'Greifer und Bett sind leer', hold: true, hint: 'Nur bestätigen, wenn du nachgesehen hast: Greifer und Druckbett sind leer.' },
  return_plate:          { label: 'Leere Platte zurücklegen', hold: true, hint: 'Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.' },
  refill_magazine:       { label: 'Magazin auffüllen', page: 'rack' },
  open_rack:             { label: 'Regal öffnen', page: 'rack' },
  open_ams:              { label: 'AMS öffnen', page: 'steuerung' },
  open_files:            { label: 'Datei-Bibliothek öffnen', page: 'files' },
  open_drucker:          { label: 'Drucker-Tab öffnen', page: 'drucker' },
  plate_clean:           { label: 'Platte ist sauber: neu drucken', hold: true, hint: 'Nur bestätigen, wenn du nachgesehen hast: Auf der Platte liegen keine Reste.' },
  swap_plate:            { label: 'Platte tauschen: neu drucken', hold: true, hint: 'Der Fehldruck wird ausgeworfen und eingelagert, dann beginnt der Job auf einer leeren Platte. Der OTTOeject-Arm fährt sofort los.' },
  skip_job:              { label: 'Job überspringen', hold: true, hint: 'Der Job wird ausgelassen, die Farm macht mit dem nächsten weiter.' },
  stop:                  { label: '■ Stopp', hold: true, hint: 'Die Farm stoppt. Ein laufender Druck wird abgebrochen.' },
}

export const visibleActions = (help) => (help?.actions || []).filter(a => Object.hasOwn(FAULT_ACTIONS, a))

/* Hier ist Fortsetzen selbst die Bestätigung: „trotzdem drucken“ bzw. „nachgesehen,
   die Platte ist weg“ (die Farm bucht danach leer). */
const RESUME_CONFIRMS = ['crash_risk', 'gripper_unknown', 'gripper_full', 'gripper_empty', 'bed_unknown', 'move_timeout', 'eject_failed', 'too_tall', 'too_tall_end', 'bed_lost', 'door_shut']
export const needsHold = (action, cls) =>
  !!FAULT_ACTIONS[action]?.hold || (action === 'resume' && RESUME_CONFIRMS.includes(cls))

/* Muss erst die Karte beantwortet werden? Dann hielte die Farm nach „Fortsetzen“ sofort
   wieder an oder lehnte es ab. */
export const choiceFirst = (help) => !!help && !(help.actions || []).includes('resume')
  && (help.actions || []).some(a => a === 'plate_clean' || a.startsWith('confirm_'))

/* Ersetzt die Karte den älteren Abbruch-Hinweis? Nur wenn sie selbst den Zustand klären
   kann — sonst verschwände die einzige Möglichkeit zum Quittieren. */
export const replacesRecovery = (help) =>
  visibleActions(help).some(a => a.startsWith('confirm_') || a === 'return_plate')

/* Meldungen mit eingesetzten Werten: Muster → tr()-Vorlage. Ohne Treffer der Text
   selbst (feste Sätze übersetzt tr direkt). */
const STORE_ROOM = [
  [/^Fach (\S+) ist zu nah darüber, um den Druck in Fach (\S+) zu legen$/,
    'Fach {0} ist zu nah darüber, um den Druck in Fach {1} zu legen'],
  [/^Höhe des Drucks unbekannt und Fach (\S+) darüber ist belegt — nicht in Fach (\S+) gelegt$/,
    'Höhe des Drucks unbekannt und Fach {0} darüber ist belegt — nicht in Fach {1} gelegt'],
  [/^Über Fach 1 ist nicht genug frei, um den Druck in Fach (\S+) zu legen$/,
    'Über Fach 1 ist nicht genug frei, um den Druck in Fach {0} zu legen'],
  [/^Höhe des Drucks unbekannt — nicht in Fach (\S+) gelegt$/,
    'Höhe des Drucks unbekannt — nicht in Fach {0} gelegt'],
  [/^Fach (\S+): Hier passen höchstens (\S+) mm, sonst stößt der Druck über dem obersten Fach an$/,
    'Fach {0}: Hier passen höchstens {1} mm, sonst stößt der Druck über dem obersten Fach an'],
  [/^Höhe des Drucks unbekannt, und über dem obersten Fach ist nur begrenzt Platz — nicht in Fach (\S+) gelegt$/,
    'Höhe des Drucks unbekannt, und über dem obersten Fach ist nur begrenzt Platz — nicht in Fach {0} gelegt'],
  [/^So tief kann der Arm beim Lösen nicht absenken \(Fach (\S+)\)$/,
    'So tief kann der Arm beim Lösen nicht absenken (Fach {0})'],
  [/^Fach (\S+) darunter reicht zu weit herauf, der Greifer käme beim Lösen in Fach (\S+) dagegen$/,
    'Fach {0} darunter reicht zu weit herauf, der Greifer käme beim Lösen in Fach {1} dagegen'],
  [/^Was in Fach (\S+) liegt, hat keine bekannte Höhe — nicht in Fach (\S+) gelegt$/,
    'Was in Fach {0} liegt, hat keine bekannte Höhe — nicht in Fach {1} gelegt'],
  // Vor dem Auswerfen (backend routers/autofarm.py, _reservation_lost)
  [/^Fach (\S+) ist nicht mehr für diesen Druck reserviert — nicht ausgeworfen$/,
    'Fach {0} ist nicht mehr für diesen Druck reserviert — nicht ausgeworfen'],
]

export function trFarmText(text) {
  const s = String(text ?? '')
  let m
  if ((m = s.match(/^(\d+) mm ist zu hoch für das Regal — nicht gedruckt$/))) return tr('{0} mm ist zu hoch für das Regal — nicht gedruckt', m[1])
  if ((m = s.match(/^(\d+) mm ist zu hoch für das Regal$/))) return tr('{0} mm ist zu hoch für das Regal', m[1])
  if ((m = s.match(/^(\d+) mm hoch, der Arm holt höchstens (\d+) mm$/)))
    return tr('{0} mm hoch, der Arm holt höchstens {1} mm', m[1], m[2])
  if ((m = s.match(/^Auswurf nach Druckfehler misslungen \((.*)\) — Platte manuell entnehmen, dann fortsetzen$/s)))
    return tr('Auswurf nach Druckfehler misslungen ({0}) — Platte manuell entnehmen, dann fortsetzen', m[1])
  if ((m = s.match(/^kein freies Fach für (\d+) mm$/))) return tr('kein freies Fach für {0} mm', m[1])
  if ((m = s.match(/^Fach (\S+) ist belegt, der Arm braucht den Platz, um den Druck in Fach (\S+) zu legen$/)))
    return tr('Fach {0} ist belegt, der Arm braucht den Platz, um den Druck in Fach {1} zu legen', m[1], m[2])
  // Kompakt-Regal: Meldungen vor dem Auswerfen und Einlagern (backend services/store_room.py)
  const grip = trCompactGrip(s)
  if (grip) return grip
  for (const [pattern, key] of STORE_ROOM) {
    if ((m = s.match(pattern))) return tr(key, ...m.slice(1))
  }
  if ((m = s.match(/^Der Drucker ist im Leerlauf, der Druck war erst bei (\d+) %$/)))
    return tr('Der Drucker ist im Leerlauf, der Druck war erst bei {0} %', m[1])
  if ((m = s.match(/^1 Job wartet: (.*)$/s))) return tr('1 Job wartet: {0}', trReasons(m[1]))
  if ((m = s.match(/^(\d+) Jobs warten: (.*)$/s))) return tr('{0} Jobs warten: {1}', m[1], trReasons(m[2]))
  if ((m = s.match(/^Fach (\S+) gilt als belegt: Beim Neustart lief das Einlagern\./)))
    return tr('Fach {0} gilt als belegt: Beim Neustart lief das Einlagern. Fach prüfen und im Regal freigeben.', m[1])
  if ((m = s.match(/^(.*) — Fach (\S+) gilt als belegt, bitte prüfen$/s))) return tr('{0} — Fach {1} gilt als belegt, bitte prüfen', m[1], m[2])
  return tr(s)
}

// „datei (Grund); datei (Grund)“ — nur die Gründe in Klammern übersetzen.
const trReasons = (list) => list.replace(/\((\d+ mm ist zu hoch für das Regal|kein freies Fach für \d+ mm)\)/g,
  (_, grund) => `(${trFarmText(grund)})`)
