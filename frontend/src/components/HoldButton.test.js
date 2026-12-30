import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, it, expect } from 'vitest'
import { isLocked } from './HoldButton'

// Ohne DOM im Testlauf: die Prüfung selbst, und dass Zeiger wie Tastatur sie benutzen.
const source = fs.readFileSync(fileURLToPath(new URL('./HoldButton.jsx', import.meta.url)), 'utf8').replace(/\r\n/g, '\n')
const PLACES = {
  Zeiger: 'onPointerDown: (e) => {',
  Tastatur: 'if (!isKey(e) || disabled',
  Loslassen: 'const release = (',
  'zweimal aktivieren': 'const activate = () => {',
}

describe('HoldButton in einem gesperrten fieldset', () => {
  it('gilt als gesperrt, wenn :disabled zutrifft', () => {
    expect(isLocked({ matches: s => s === ':disabled' })).toBe(true)
    expect(isLocked({ matches: () => false })).toBe(false)
    expect(isLocked(null)).toBe(false)
  })
  it.each(Object.entries(PLACES))('%s prüft die Sperre', (_name, start) => {
    const at = source.indexOf(start)
    expect(at).toBeGreaterThan(-1)
    expect(source.slice(at, at + 200)).toContain('isLocked(')
  })
})
