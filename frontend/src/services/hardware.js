/* ── Verbaute Hardware-Komponenten → Standard-Konfiguration ────────────────────
   Der Setup-Assistent fragt zuerst ab, WAS gebaut ist; daraus wird die
   Grundkonfiguration abgeleitet (Fächer je Regal, Z-Schritt, Magazin).
   Alle abgeleiteten Werte bleiben danach editierbar — das hier sind Startwerte.

   Z-SCHRITT vs. slot_gap: Gemessen wird der Abstand von Fach zu Fach (pitch).
   Die OTTOeject-Mathematik rechnet mit `slot_gap`, wobei der effektive Schritt
   `slot_gap + 30` ist (30 mm = Halter, SLOT_Z_EXTRA im Backend). Deshalb wird in
   der UI der PITCH abgefragt und intern in slot_gap umgerechnet — sonst müsste
   der Nutzer bei der Kompakt-Halterung „−5" eintragen. */

export const SLOT_Z_EXTRA = 30

export const pitchToGap = (pitch) => Number(pitch) - SLOT_Z_EXTRA
export const gapToPitch = (gap) => Number(gap) + SLOT_Z_EXTRA

/* Herkunft einer Option. „ottomat3d" = Original-OTTOeject-Aufbau (so ausgeliefert
   und mit der Original-Kalibrierdatei vermessen), „printloom" = von Printloom
   ergänzte Bauform. Der Tag steht im Assistenten an der Option — ohne ihn ist
   nicht erkennbar, was Originalteil ist und was eine Printloom-Erweiterung. */
export const VENDOR_LABEL = { ottomat3d: 'OTTOmat3D', printloom: 'Printloom' }

/* Vorgabe für das Kompakt-Regal. 23 statt 24 (bis v1.1.93): Mit 365 mm Z-Weg und 16 mm
   Abstand erreicht der Arm das 24. Fach nicht (rackUtils.compactReach). Nur die Vorgabe —
   ein eingerichtetes Regal behält seine Fachzahl. Gegenstück im Backend:
   rack_logic.DEFAULT_COMPACT_SLOTS. */
export const COMPACT_DEFAULT_SLOTS = 23

/* Halterung bestimmt die REGALSTRUKTUR: wie viele Positionen ein Regal hat und wie
   hoch der Z-Schritt ist. positions = physische Fachpositionen je Regal-Turm.

   `soon: true` = gebaut, aber noch nicht freigegeben — im Assistenten sichtbar
   und ausgegraut. Freigeben heißt: Flag entfernen, sobald die Maße am realen
   Aufbau nachgemessen sind. */
export const HOLDERS = [
  {
    id: 'standard',
    name: 'Standard-Halterung',
    vendor: 'ottomat3d',
    badge: 'Standard',
    desc: '25 mm Spalt zwischen den Haltern → 55 mm von Fach zu Fach. 7 Positionen je Regal. Passt zur Original-Kalibrierdatei des OTTOeject.',
    positions: 7,
    pitch: 55,
    slot_height_mm: 50,
  },
  {
    id: 'compact',
    name: 'Kompakt-Regal',
    vendor: 'printloom',
    badge: 'Neu',
    desc: 'Alle 16 mm ein Fach, 23 Fächer je Regal, kein Magazin. Fach 1 ist oben. Die leeren Platten liegen im letzten Regal, von oben oder von unten, fertige Drucke füllen Regal 1 ab Fach 1 nach unten — jeder bekommt genau so viel Platz, wie er hoch ist. Abgelegt wird waagerecht: Platte an den Regaleingang, auf Fachhöhe hineinschieben. Nur mit dem Magnet-Greifer.',
    positions: COMPACT_DEFAULT_SLOTS,
    pitch: 16,
    // Beim Kompakt-Regal ist die „Fachhöhe" der Fachabstand: Ein Druck belegt so viele
    // Fächer, wie er samt Zugabe hoch ist (backend rack_logic „Kompakt-Regal").
    slot_height_mm: 16,
    rackType: 'compact',
    // Was diese Bauart festlegt: kein Magazin, Magnet-Greifer (siehe lockedBy).
    implies: { topSlot: 'storage', gripper: 'magnet' },
  },
]

/** Kompakt-Regal gewählt? */
export const isCompactSelection = (sel) => optionOf('holder', sel?.holder)?.rackType === 'compact'

/** Ist diese Option durch eine andere Wahl ausgeschlossen? → Grund oder null.
 *  Das Kompakt-Regal hat kein Magazin und ist nur für den Magnet-Greifer gebaut. */
export function lockedBy(groupId, optId, sel) {
  const holder = optionOf('holder', sel?.holder)
  const want = holder?.implies?.[groupId]
  if (want && want !== optId) {
    return groupId === 'gripper'
      ? 'Das Kompakt-Regal ist für den Magnet-Greifer gebaut.'
      : 'Das Kompakt-Regal hat kein Magazin.'
  }
  return null
}

/** Auswahl übernehmen und, was die Bauart festlegt, gleich mitsetzen. */
export function selectComponent(sel, groupId, optId) {
  const next = { ...sel, [groupId]: optId }
  const holder = optionOf('holder', next.holder)
  return holder?.implies ? { ...next, ...holder.implies } : next
}

/* GREIFER — Greifarm und Greifmechanismus. Betrifft nicht das Regal, sondern WIE
   der Arm eine Platte aufnimmt und wieder loslässt:
     'clamp'  — Original: der Arm fährt in X über den Greifpunkt hinaus und
                klemmt/löst die Platte seitlich (clamp_push_mm).
     'magnet' — magnetischer Greifer: kein Zug nach links/rechts, der Arm senkt
                sich nur ab (Z), nimmt die Platte auf und hebt wieder.
   `motion` landet in der Geometrie und steuert dort die erzeugte Bewegung
   (ottoeject_motion.gripper_motion). */
export const GRIPPERS = [
  {
    id: 'standard',
    name: 'Standard-Greifer',
    vendor: 'ottomat3d',
    badge: 'Standard',
    motion: 'clamp',
    desc: 'Der ausgelieferte Greifarm. Er fährt seitlich über den Greifpunkt hinaus und klemmt die Platte in ihrer Halterung fest bzw. schiebt sie beim Ablegen wieder heraus.',
  },
  {
    id: 'magnet',
    name: 'Magnet-Greifer',
    vendor: 'printloom',
    motion: 'magnet',
    badge: 'Test',
    desc: 'Umgebauter Greifarm mit magnetischem Greifmechanismus. Beim Greifen fährt der Arm auf Fachhöhe unter die Platte und hebt sie an; beim Ablegen kommt er höher herein und senkt sich unter die Fachhöhe, sodass die Platte liegen bleibt. Kein Weg mehr nach links/rechts, und Magazin und Lagerfach werden zur selben Bewegung. Die Z-Wege stellst du im Drucker-Tab ein.',
  },
]

/* Oberstes Fach: Lagerfach (Original-Aufbau) oder Magazin (Printloom-Erweiterung).
   Reihenfolge = Anzeige-Reihenfolge im Assistenten, links das Original. Die
   VORAUSWAHL steckt in DEFAULT_COMPONENTS und bleibt bewusst das Magazin: nur damit
   holt sich die Farm selbst Nachschub. Reihenfolge und Vorauswahl sind hier also
   absichtlich zwei verschiedene Dinge. */
export const TOP_SLOT_OPTIONS = [
  {
    id: 'storage',
    name: 'Alle Fächer = Lagerfächer',
    vendor: 'ottomat3d',
    desc: 'Kein Magazin: die leeren Platten liegen BEREITS in den Fächern. In der Farm-Ansicht markierst du je Fach mit ▭, wo eine leere Platte liegt — die Farm greift von oben nach unten daraus und legt den fertigen Druck in ein Fach OHNE Platte. Ein Lagerfach mehr, aber Nachschub legst du selbst ein.',
  },
  {
    id: 'magazine',
    name: 'Oberstes Fach = Magazin',
    vendor: 'printloom',
    badge: 'Standard',
    desc: 'Das oberste Fach hält einen Stapel LEERER Druckplatten. Die Farm holt sich daraus selbst Nachschub — echter unbeaufsichtigter Dauerbetrieb. Die Fächer darunter lagern die fertigen Drucke.',
  },
]

export const COMPONENT_GROUPS = [
  { id: 'holder',  title: 'Regal-Halterung', hint: 'Welche Fachhalter sind verbaut?',      options: HOLDERS },
  { id: 'topSlot', title: 'Oberstes Fach',   hint: 'Wofür nutzt du die oberste Position?', options: TOP_SLOT_OPTIONS },
  { id: 'gripper', title: 'Greifer',         hint: 'Welcher Greifarm ist am OTTOeject?',   options: GRIPPERS },
]

export const DEFAULT_COMPONENTS = { holder: 'standard', topSlot: 'magazine', gripper: 'standard' }

/** Gewählte Option eines Bereichs (fällt auf die erste/Standard-Option zurück). */
export function optionOf(groupId, selectedId) {
  const g = COMPONENT_GROUPS.find(x => x.id === groupId)
  if (!g) return null
  // Fallback ist bewusst die erste FREIGEGEBENE Option: eine gesperrte („soon")
  // darf auch über einen alten gespeicherten Wert nicht wirksam werden.
  return g.options.find(o => o.id === selectedId)
      || g.options.find(o => !o.soon) || g.options[0]
}

/** Eingestellter Fachabstand einer Geometrie: der Wert von Regal 1 (Drucker-Tab), sonst der
 *  gemeinsame. null = unbekannt. */
export function savedSlotGap(geometry) {
  const gap = geometry?.rack_geo?.['1']?.slot_gap ?? geometry?.storage?.slot_gap
  return gap != null && Number.isFinite(+gap) ? +gap : null
}

/**
 * Komponenten-Auswahl → konkrete Konfiguration.
 *   slots_per_rack / magazine_slot / slot_height_mm → Rack-Konfiguration
 *   slot_gap                                       → Geometrie (storage.slot_gap)
 *   plates_per_rack                                → magazine_defaults je Regal
 * Mit Magazin: oberste Position ist das Magazin, darunter wird gelagert.
 * Ohne Magazin: alle Positionen lagern UND sind mit leeren Platten vorbelegt.
 *
 * savedRack = gespeichertes Regal (GET /api/rack-manager/), savedGeometry = gespeicherte
 * Geometrie. Dieselbe Bauart ist schon eingerichtet → Positionen, Fachhöhe und der
 * gemessene Fachabstand bleiben (keep_gap): Sonst setzte ein zweiter Durchlauf des
 * Assistenten eine eingemessene Anlage still auf die Vorgabe zurück.
 */
export function derivedConfig(selection, savedRack = null, savedGeometry = null) {
  const sel = { ...DEFAULT_COMPONENTS, ...(selection || {}) }
  const holder = optionOf('holder', sel.holder)
  const gripper = optionOf('gripper', holder.implies?.gripper || sel.gripper)
  const compact = holder.rackType === 'compact'
  const withMag = !compact && optionOf('topSlot', sel.topSlot)?.id !== 'storage'
  const same = !!savedRack && (savedRack.rack_type === 'compact') === compact
  const savedSlots = same ? +savedRack.slots_per_rack : 0
  const savedMag = same ? +savedRack.magazine_slot || 0 : 0
  // Positionen = Lagerfächer plus Magazin-Fach, falls es eins gibt.
  const positions = savedSlots > 0 ? savedSlots + (savedMag > 0 ? 1 : 0) : holder.positions
  const slotHeight = same && +savedRack.slot_height_mm > 0 ? +savedRack.slot_height_mm : holder.slot_height_mm
  const savedGap = savedSlotGap(savedGeometry)
  const keepGap = same && (savedGeometry?.holder || 'standard') === holder.id && savedGap != null
  // Kompakt: Die Fachhöhe IST der Fachabstand (CompactRackPlan speichert beide gleich).
  const pitch = keepGap ? gapToPitch(savedGap) : compact ? slotHeight : holder.pitch
  // Magazin gab es schon: Fach und Sollzahlen bleiben (das Fach darf auch höher liegen).
  const keepMagazine = withMag && savedMag > 0
  const savedDefaults = keepMagazine && Array.isArray(savedRack.magazine_defaults) ? savedRack.magazine_defaults : []
  return {
    rack_type: compact ? 'compact' : 'standard',
    holder_id: holder.id,
    gripper_id: gripper.id,
    gripper_motion: gripper.motion || 'clamp',
    positions,
    pitch,
    slot_gap: pitchToGap(pitch),
    keep_gap: keepGap,
    slot_height_mm: slotHeight,
    with_magazine: withMag,
    slots_per_rack: withMag ? positions - 1 : positions,
    magazine_slot: keepMagazine ? savedMag : withMag ? positions : 0,
    keep_magazine: keepMagazine,
    // Mit Magazin = Stapelhöhe im Magazin; ohne Magazin = wie viele Fächer
    // beim Start mit einer leeren Platte belegt sind (von unten gezählt). Beim
    // Kompakt-Regal trägt man die Zahl der leeren Platten selbst ein (ein Regal voll).
    // Verschiedene Sollzahlen je Regal → „4/6" (nur Anzeige).
    plates_per_rack: savedDefaults.length ? [...new Set(savedDefaults)].join('/') : withMag ? 4 : positions,
  }
}

export const COMPONENTS_KEY = 'printloom_components'

export function loadComponents() {
  try {
    return { ...DEFAULT_COMPONENTS, ...JSON.parse(localStorage.getItem(COMPONENTS_KEY) || '{}') }
  } catch {
    return { ...DEFAULT_COMPONENTS }
  }
}

export function saveComponents(sel) {
  try { localStorage.setItem(COMPONENTS_KEY, JSON.stringify(sel)) } catch {}
}
