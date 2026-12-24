import { describe, it, expect } from 'vitest'
import { printerState, finishStep } from './printerState'

describe('Druckerzustand', () => {
  it('Vorbereiten ist nicht offline', () => {
    expect(printerState('PREPARE').label).toBe('Bereitet vor…')
    expect(printerState('SLICING').label).toBe('Bereitet vor…')
  })
  it('unbekannt wird genannt', () => {
    expect(printerState('INIT').label).toBe('Unbekannt (INIT)')
  })
  it('Offline nur ohne Status', () => {
    expect(printerState(undefined).label).toBe('Offline')
    expect(printerState('').label).toBe('Offline')
  })
  it('bekannte Zustände', () => {
    expect(printerState('RUNNING').label).toBe('Druckt')
  })
})

describe('finishStep', () => {
  it('meldet den Wechsel nach FINISH genau einmal, auch über einen Aussetzer', () => {
    let prev = null
    const meldungen = ['RUNNING', 'FINISH', 'OFFLINE', 'FINISH'].map(z => {
      const r = finishStep(prev, z); prev = r.prev; return r.finished
    })
    expect(meldungen).toEqual([false, true, false, false])
  })
})
