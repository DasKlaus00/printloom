import { describe, expect, it } from 'vitest'
import { rackMeasured } from './geometryDraft'
import { restoreNotes } from './restoreNotes'

describe('Hinweise nach dem Zurückholen', () => {
  it('ohne offene Punkte leer', () => expect([restoreNotes({}), restoreNotes(null)]).toEqual([[], []]))
  it('nennt Drucker ohne Gerät, Hinweise und verworfene Zugangsdaten', () => {
    const n = restoreNotes({ unmapped_printers: ['X1'], notes: ['a', 'b'], secrets_dropped: { X1: ['access_code'] } })
    expect(n).toHaveLength(3)
    expect(n[1]).toBe('a · b.')
    expect(n[2]).toContain('X1: access_code')
  })
})

describe('Regal gemessen', () => {
  it('nimmt nur dieses Regal aus der Sperre', () => {
    expect(rackMeasured({ remeasure: [1, 3], racks: 3 }, 3)).toEqual({ remeasure: [1], racks: 3 })
    expect(rackMeasured({}, 1).remeasure).toEqual([])
  })
})
