import { describe, it, expect } from 'vitest'
import { digits } from './odometer'

const rolls = (a, b) => digits(a, b).map(d => d.ch + (d.roll ? (d.roll === 'up' ? '^' : 'v') : '')).join('')

describe('Zähler (M05)', () => {
  it('9 → 10 → 0 und 84 → 13', () => {
    expect(rolls(9, 10)).toBe('1^0^')
    expect(rolls(10, 0)).toBe('0')
    expect(rolls(84, 13)).toBe('1v3v')
  })
  it('gleiche Stellen bleiben stehen', () => {
    expect(rolls(120, 121)).toBe('121^')
    expect(rolls(5, 5)).toBe('5')
  })
})
