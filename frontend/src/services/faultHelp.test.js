import { describe, it, expect } from 'vitest'
import { FAULT_ACTIONS, visibleActions, needsHold, replacesRecovery, trFarmText } from './faultHelp'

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
  })
})
