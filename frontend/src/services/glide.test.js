import { describe, it, expect } from 'vitest'
import { rubber, indexAt, keyIndex } from './glide'

const seg = [{ left: 0, width: 50 }, { left: 50, width: 80 }, { left: 130, width: 40 }]

describe('Gleit-Auswahl (M08, M03)', () => {
  it('gibt am Rand höchstens 9 px nach', () => {
    expect(rubber(60, 0, 130)).toBe(60)
    expect(rubber(-5000, 0, 130)).toBeGreaterThanOrEqual(-9)
    expect(rubber(-10, 0, 130)).toBeLessThan(0)
    expect(rubber(9999, 0, 130)).toBeLessThanOrEqual(139)
  })
  it('liefert auch weit außerhalb einen gültigen Index', () => {
    expect(indexAt(-500, seg)).toBe(0)
    expect(indexAt(5000, seg)).toBe(2)
    expect(indexAt(85, seg)).toBe(1)
    expect(indexAt(1, [])).toBe(-1)
  })
  it('Tasten: Pfeile, Anfang, Ende, Anschlag', () => {
    expect(keyIndex('ArrowRight', 2, 3)).toBe(2)
    expect(keyIndex('ArrowLeft', 0, 3)).toBe(0)
    expect(keyIndex('End', 0, 3)).toBe(2)
    expect(keyIndex('Home', 2, 3)).toBe(0)
    expect(keyIndex('a', 1, 3)).toBe(null)
  })
})
