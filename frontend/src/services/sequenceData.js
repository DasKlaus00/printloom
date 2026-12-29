// Step factory. `extra` carries optional flags/fields: { parallel, optional, prep, nowait, z, feed }.
const s = (id, type, label, value = '', seconds = 0, extra = {}) => ({
  id, type, label,
  value: value ?? '',
  seconds: seconds ?? 0,
  parallel: extra.parallel ?? false,
  optional: extra.optional ?? false,
  prep:     extra.prep ?? false,
  ...(extra.nowait       ? { nowait: true }     : {}),
  ...(extra.z != null    ? { z: extra.z }       : {}),
  ...(extra.feed != null ? { feed: extra.feed } : {}),
})

// ── First Start: runs exactly ONCE at farm start. Homing läuft im Hintergrund
// (nowait), währenddessen holt das OTTOeject schon die Platte und wartet vor dem
// Drucker auf Z200. Der Zyklus überspringt seinen Griff dann automatisch
// („Platte schon im Greifer").
// Bewegungen als Printloom-Ops (app_op) statt Geräte-Macros: nur die nutzen die
// Drucker-Tab-Geometrie/eigenen G-code mit Platzhaltern und skalieren über die
// Regale. Nur OTTOEJECT_HOME/PARK_OTTOEJECT bleiben Geräte-Macros (Homing/Endstops). ──
export const DEFAULT_SEQ_NEW = [
  s(1, 'send_homing_file', 'Bambu Homing (G28+Z200, im Hintergrund)', '', 180, { nowait: true }),
  s(2, 'macro',            'OTTOeject homen',      'OTTOEJECT_HOME', 0, { optional: true }),
  s(3, 'app_op',           'Tür öffnen',           'open_door', 0, { optional: true }),
  s(4, 'app_op',           'Aus Magazin holen',    'grab_magazine'),
  s(5, 'app_op',           'Vor Drucker fahren',   'move_to_printer', 0, { optional: true }),
  s(6, 'wait_homing',      'Auf Z200 warten (Homing-Ende)', '', 180),
]

// ── Cycle: runs for EVERY job. ⏱-flagged steps fire ~1 min before print end. ──
export const DEFAULT_SEQ_NEXT = [
  s(1,  'app_op',     'Tür öffnen',           'open_door', 0, { optional: true }),
  s(2,  'app_op',     'Aus Magazin holen',    'grab_magazine'),
  s(3,  'app_op',     'Platte einlegen',      'place'),
  s(4,  'app_op',     'Tür schließen',        'close_door', 0, { parallel: true }),
  s(5,  'send_file',  'Druckdatei senden',    ''),
  s(6,  'macro',      'Parken',               'PARK_OTTOEJECT', 0, { parallel: true }),
  s(7,  'wait_print', 'Auf Druckende warten', ''),
  // Vorpositionierung — laufen ~1 Min vor Druckende (prep), damit nach Druckende keine Zeit verloren geht:
  s(8,  'macro',      'OTTOeject homen',      'OTTOEJECT_HOME', 0, { prep: true, optional: true }),
  s(9,  'app_op',     'Vor Drucker fahren',   'move_to_printer', 0, { prep: true, optional: true }),
  // Nach Druckende — Bett schnell auf Z200 (Roh-G-Code), OTTOeject sicher homen, auswerfen:
  s(10, 'bambu_move', 'Bambu Position Z200',  '', 0, { z: 200, feed: 3000 }),
  // Magnet-Greifer: eine warme Platte hält er nicht — erst abkühlen lassen. Beim
  // Klemm-Greifer ist der Schritt überflüssig; dann hier deaktivieren oder löschen.
  s(11, 'wait_cool',  'Auf Abkühlung warten', '30', 1800),
  s(12, 'macro',      'OTTOeject homen',      'OTTOEJECT_HOME'),  // garantiert gehomed vor Auswurf
  // Schritt 4 hat die Tür zum Drucken geschlossen. Bis v1.1.101 fehlte dieser Schritt.
  s(13, 'app_op',     'Tür öffnen',           'open_door', 0, { optional: true }),
  s(14, 'app_op',     'Auswerfen',            'eject'),
  s(15, 'app_op',     'Platte zurücklegen',   'store'),
]
