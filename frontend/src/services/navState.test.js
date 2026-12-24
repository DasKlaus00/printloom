import { describe, it, expect } from 'vitest'
import { navCompact } from './navState'

describe('Seitenleiste', () => {
  it('ohne Wahl: unter 1280 px schmal, darüber breit', () => {
    expect(navCompact(null, 1100)).toBe(true)
    expect(navCompact(null, 1600)).toBe(false)
  })
  it('die eigene Wahl gilt nur, wo Platz für beides ist', () => {
    expect(navCompact('0', 1100)).toBe(true)
    expect(navCompact('0', 1280)).toBe(false)
    expect(navCompact('1', 1920)).toBe(true)
  })
})
