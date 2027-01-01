import { describe, it, expect } from 'vitest'
import { FAULT_ACTIONS, visibleActions, needsHold, choiceFirst, replacesRecovery, trFarmText } from './faultHelp'

describe('Fehlerkarte', () => {
  it('lässt unbekannte Kennungen weg und behält die Reihenfolge', () => {
    expect(visibleActions({ actions: ['stop', 'format_disk', 'toString', 'resume'] })).toEqual(['stop', 'resume'])
    expect(visibleActions(null)).toEqual([])
  })
  it('Bestätigungen, Fahrten, Überspringen und Stopp werden gehalten', () => {
    for (const a of ['confirm_gripper_empty', 'confirm_bed_empty', 'confirm_both_empty', 'return_plate', 'plate_clean', 'swap_plate', 'skip_job', 'stop'])
      expect(needsHold(a, 'hms'), a).toBe(true)
    expect(needsHold('resume', 'hms')).toBe(false)
    expect(needsHold('resume', 'crash_risk')).toBe(true)
    expect(needsHold('open_rack', 'no_slot')).toBe(false)
  })
  it('jede Seiten-Aktion nennt ihre Seite', () => {
    for (const [a, v] of Object.entries(FAULT_ACTIONS))
      if (a.startsWith('open_') || a === 'refill_magazine') expect(v.page, a).toBeTruthy()
  })
  it('sperrt „Fortsetzen“, solange die Karte eine Antwort braucht', () => {
    expect(choiceFirst({ actions: ['plate_clean', 'swap_plate', 'confirm_bed_empty', 'stop'] })).toBe(true)
    expect(choiceFirst({ actions: ['confirm_bed_empty', 'stop'] })).toBe(true)
    expect(choiceFirst({ actions: ['confirm_bed_empty', 'resume', 'stop'] })).toBe(false)
    expect(choiceFirst({ actions: ['stop'] })).toBe(false)
    expect(choiceFirst(null)).toBe(false)
  })
  it('ersetzt den Abbruch-Hinweis nur, wenn die Karte den Zustand klären kann', () => {
    expect(replacesRecovery({ actions: ['confirm_bed_empty'] })).toBe(true)
    expect(replacesRecovery({ actions: ['resume', 'stop'] })).toBe(false)
    expect(replacesRecovery(null)).toBe(false)
  })
  it('lässt Meldungen mit Werten lesbar (deutsch = Quelltext)', () => {
    expect(trFarmText('120 mm ist zu hoch für das Regal')).toBe('120 mm ist zu hoch für das Regal')
    expect(trFarmText('2 Jobs warten: a.3mf (kein freies Fach für 40 mm)')).toBe('2 Jobs warten: a.3mf (kein freies Fach für 40 mm)')
    expect(trFarmText('235 mm hoch, der Arm holt höchstens 200 mm')).toBe('235 mm hoch, der Arm holt höchstens 200 mm')
    expect(trFarmText('Regal voll')).toBe('Regal voll')
    expect(trFarmText('Fach 2-4 ist belegt, der Arm braucht den Platz, um den Druck in Fach 2-6 zu legen'))
      .toBe('Fach 2-4 ist belegt, der Arm braucht den Platz, um den Druck in Fach 2-6 zu legen')
  })
})

describe('Meldungen vor dem Einlagern (backend services/store_room.py)', () => {
  // Wortgleich mit room_text: Passt ein Muster nicht, bliebe der Satz in jeder Sprache deutsch.
  it.each([
    'Fach 1-2 ist zu nah darüber, um den Druck in Fach 1-5 zu legen',
    'Höhe des Drucks unbekannt und Fach 1-2 darüber ist belegt — nicht in Fach 1-5 gelegt',
    'Über Fach 1 ist nicht genug frei, um den Druck in Fach 1-5 zu legen',
    'Höhe des Drucks unbekannt — nicht in Fach 1-5 gelegt',
    'So tief kann der Arm beim Lösen nicht absenken (Fach 1-5)',
    'Fach 1-1: Hier passen höchstens 70 mm, sonst stößt der Druck über dem obersten Fach an',
    'Höhe des Drucks unbekannt, und über dem obersten Fach ist nur begrenzt Platz — nicht in Fach 1-1 gelegt',
    'Fach 1-9 darunter reicht zu weit herauf, der Greifer käme beim Lösen in Fach 1-5 dagegen',
    'Was in Fach 1-9 liegt, hat keine bekannte Höhe — nicht in Fach 1-5 gelegt',
  ])('setzt die Fächer wieder ein: %s', text => {
    expect(trFarmText(text)).toBe(text)
  })
})
