import { describe, it, expect } from 'vitest'
import { prepAllowed } from './sequenceRules'
import { bedHomedUnderPrint, doorClosedAtEject } from './sequenceRules'
import { DEFAULT_SEQ_NEXT } from './sequenceData'

describe('Vorziehen (⏱)', () => {
  it('nur für Schritte, die den Drucker nicht berühren', () => {
    expect(prepAllowed({ type: 'delay', seconds: 5 })).toBe(true)
    expect(prepAllowed({ type: 'app_op', value: 'move_to_printer' })).toBe(true)
    expect(prepAllowed({ type: 'macro', value: 'OTTOEJECT_HOME' })).toBe(true)
    expect(prepAllowed({ type: 'macro', value: 'MOVE_TO_PRINTER_X1C' })).toBe(true)
    for (const s of [{ type: 'app_op', value: 'eject' }, { type: 'app_op', value: 'place' },
                     { type: 'bambu_move' }, { type: 'gcode', value: 'G28' },
                     { type: 'macro', value: 'EJECT_FROM_BAMBULAB_X_ONE_C' }, { type: 'wait_print' }]) {
      expect(prepAllowed(s)).toBe(false)
    }
  })
  it('der Standard-Zyklus zieht nur Erlaubtes vor', () => {
    const vor = DEFAULT_SEQ_NEXT.filter(s => s.prep)
    expect(vor.length).toBeGreaterThan(0)
    expect(vor.every(prepAllowed)).toBe(true)
  })
})

describe('Tür beim Auswerfen', () => {
  const op = (value, extra) => ({ type: 'app_op', value, ...extra })
  it('der mitgelieferte Ablauf öffnet sie vorher', () => {
    expect(doorClosedAtEject(DEFAULT_SEQ_NEXT)).toBe(false)
  })
  it('fehlt der Schritt oder ist er abgeschaltet, fällt es auf', () => {
    expect(doorClosedAtEject([op('open_door'), op('place'), op('close_door'), op('eject')])).toBe(true)
    expect(doorClosedAtEject([op('close_door'), op('open_door', { disabled: true }), op('eject')])).toBe(true)
    expect(doorClosedAtEject([op('eject'), op('close_door')])).toBe(true)
    expect(doorClosedAtEject([op('place'), op('eject')])).toBe(false)
  })
})

describe('Bett referenzieren mit Druck darauf', () => {
  const g28 = { type: 'gcode', value: 'G28' }, eject = { type: 'app_op', value: 'eject' }, print = { type: 'wait_print' }
  it('der mitgelieferte Ablauf tut das nicht', () => {
    expect(bedHomedUnderPrint(DEFAULT_SEQ_NEXT)).toBe(0)
  })
  it('nennt den Schritt zwischen Druckende und Auswerfen', () => {
    expect(bedHomedUnderPrint([print, g28, eject])).toBe(2)
    expect(bedHomedUnderPrint([print, { type: 'delay', disabled: true }, { type: 'send_homing_file' }, eject])).toBe(3)
    expect(bedHomedUnderPrint([print, { type: 'macro', value: 'PARK_OTTOEJECT' }, g28])).toBe(3)
  })
  it('sonst nicht', () => {
    expect(bedHomedUnderPrint([g28, print, eject, g28])).toBe(0)
    expect(bedHomedUnderPrint([print, { ...g28, disabled: true }, eject])).toBe(0)
    expect(bedHomedUnderPrint([print, { type: 'gcode', value: 'G28 X Y' }, eject])).toBe(0)
    expect(bedHomedUnderPrint([print, { type: 'macro', value: 'EJECT_FROM_X' }, g28])).toBe(0)
    expect(bedHomedUnderPrint([print, { type: 'macro', value: 'MEIN_AUSWURF' }, g28])).toBe(0)
  })
})
