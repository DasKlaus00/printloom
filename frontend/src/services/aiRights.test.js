import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import { AREA_TEXT, LEVELS, effective } from './aiRights'

describe('Rechte der KI', () => {
  it('jeder Bereich des Servers hat einen Text, und keiner ist zu viel', () => {
    const file = new URL('../../../backend/app/services/mcp_access.py', import.meta.url)
    if (!fs.existsSync(file)) return                     // Frontend allein ausgecheckt
    const src = fs.readFileSync(file, 'utf8')
    const block = src.slice(src.indexOf('AREAS = {'), src.indexOf('}', src.indexOf('AREAS = {')))
    expect([...block.matchAll(/^\s+"(\w+)":/gm)].map(m => m[1])).toEqual(Object.keys(AREA_TEXT))
    expect(src).toContain(`LEVELS = (${LEVELS.map(l => `"${l.id}"`).join(', ')})`)
  })
  it('„Nur lesen“ begrenzt „Ändern“', () => {
    const files = { level: 'write', levels: ['none', 'read', 'write'] }
    const start = { level: 'write', levels: ['none', 'write'] }
    expect(effective(files, 'control')).toBe('write')
    expect(effective(files, 'read')).toBe('read')
    expect(effective(start, 'read')).toBe('none')
    expect(effective(files, 'off')).toBe('none')
    expect(effective({ level: 'none', levels: ['none', 'read'] }, 'control')).toBe('none')
  })
})
