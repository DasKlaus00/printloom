import { describe, it, expect } from 'vitest'
import { parseAccel } from '../components/FastArm'

describe('Beschleunigung des leeren Arms (Eingabe)', () => {
  it('leer heißt kein Wert', () => expect(parseAccel(' ')).toEqual({ value: null }))
  it('nimmt Werte in den Grenzen, auch mit Komma', () => {
    expect(parseAccel('400')).toEqual({ value: 400 })
    expect(parseAccel('62,5')).toEqual({ value: 62.5 })
  })
  it('zieht nichts auf die Grenze', () => {
    for (const t of ['49', '1001', 'abc', '-400']) expect(parseAccel(t)).toBeNull()
  })
})
