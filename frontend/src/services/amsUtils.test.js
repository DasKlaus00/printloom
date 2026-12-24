import { describe, it, expect } from 'vitest'
import { amsMissing } from './amsUtils'
import { amsClimate } from './amsUtils'
import { amsAutoMap, autoMatchMapping, materialBase } from './amsUtils'

const slots = [
  { gid: 0, type: 'PLA', color: 'FF0000' },   // red PLA
  { gid: 1, type: 'PETG', color: '000000' },  // black PETG
]

describe('amsMissing', () => {
  it('no missing when material + colour match', () => {
    expect(amsMissing([{ type: 'PLA', color: '#FF0000' }], slots)).toEqual([])
  })

  it('tolerates a near-identical colour', () => {
    expect(amsMissing([{ type: 'PLA', color: '#FE0202' }], slots)).toEqual([])
  })

  it('flags a wrong colour (right material)', () => {
    const m = amsMissing([{ type: 'PLA', color: '#00FF00' }], slots)
    expect(m).toHaveLength(1)
    expect(m[0].reason).toBe('Farbe weicht ab')
  })

  it('flags a missing material', () => {
    const m = amsMissing([{ type: 'TPU', color: '#FFFFFF' }], slots)
    expect(m).toHaveLength(1)
    expect(m[0].reason).toBe('kein passendes Material')
  })

  it('flags everything when AMS is unreadable', () => {
    expect(amsMissing([{ type: 'PLA', color: '#FF0000' }], [])).toHaveLength(1)
  })

  it('matches material sub-brand names containing the base type', () => {
    expect(amsMissing([{ type: 'PLA Matte', color: '#FF0000' }], slots)).toEqual([])
  })
})


// Dieselbe Tabelle wie backend/tests/test_audit_printer.py
describe('Grundmaterial', () => {
  it('Zusätze mit Bindestrich sind eigene Materialien', () => {
    const paare = [['PLA', 'PLA-CF'], ['PLA', 'PLA-S'], ['PA', 'PPA-CF'], ['PP', 'PPS-CF'],
      ['PA-CF', 'PA'], ['PLA', 'Support For PLA']]
    for (const [a, b] of paare) {
      for (const [datei, fach] of [[a, b], [b, a]]) {
        const slot = [{ gid: 0, type: fach, color: '000000' }]
        expect(amsMissing([{ type: datei, color: '#000000' }], slot)).toHaveLength(1)
        expect(amsAutoMap([{ type: datei, color: '#000000' }], slot)[0].quality).toBe('missing')
      }
    }
  })

  it('Handelsnamen gelten als Grundmaterial', () => {
    for (const name of ['PLA Basic', 'PLA Matte', 'Generic PLA', 'Bambu PLA Basic', 'PLA+']) {
      expect(materialBase(name)).toBe('PLA')
    }
    expect(materialBase('PETG HF')).toBe('PETG')
    expect(materialBase('')).toBe('')
  })
})


describe('AMS-Klima', () => {
  // Echte Form aus dem Drucker (Strings), über printer._status_from_raw
  it('Feuchte in % rF, wenn der Drucker sie meldet', () => {
    expect(amsClimate({ temp: '24.1', humidity: '4', humidity_raw: '37' })).toBe('24.1 °C · 37 % rF')
  })
  it('sonst die Stufe, nie als Prozent', () => {
    expect(amsClimate({ temp: '24.1', humidity: '4' })).toBe('24.1 °C · Feuchte-Stufe 4/5')
  })
  it('fehlend ist „—", nicht 0', () => {
    expect(amsClimate({ temp: null, humidity: null })).toBe('— · —')
  })
})

describe('Auto-Match im Formular', () => {
  const fach = [{ gid: 0, type: 'PLA-CF', color: '000000' }, { gid: 1, type: 'PLA', color: 'FF0000' }]
  it('PLA nimmt kein PLA-CF, auch wenn dessen Farbe besser passt', () => {
    expect(autoMatchMapping([{ type: 'PLA', color: '#000000' }], fach, [0])).toEqual([1])
  })
  it('ohne passendes Material bleibt die bisherige Wahl', () => {
    expect(autoMatchMapping([{ type: 'PETG', color: '#000000' }], fach, [1])).toEqual([1])
  })
})
