/* „Greifen testen“ am Fach: Ein ✓ gibt es erst, wenn der Server das Ende der Fahrt bestätigt. */
import { describe, it, expect, vi } from 'vitest'
import { confirmWhenStill, testBlocked } from '../components/RackTest'

const still = async () => ({ data: { moving: false } })
const now = { pause: async () => {}, now: () => 0 }

describe('confirmWhenStill', () => {
  it('fragt erst nach dem Stillstand und wartet weiter, solange der Server „fährt noch“ sagt', async () => {
    const positions = [true, false, false]
    const read = vi.fn(async () => ({ data: { moving: positions.shift() } }))
    const answers = [{ moving: true }, { confirmed: true, op: 'store' }]
    const confirm = vi.fn(async () => { expect(read.mock.calls.length).toBeGreaterThan(1); return { data: answers.shift() } })
    expect(await confirmWhenStill(confirm, read, () => true, now)).toEqual({ confirmed: true, op: 'store' })
    expect(confirm).toHaveBeenCalledTimes(2)
  })

  it('reicht „unbekannt“ durch, ohne es als Erfolg zu werten', async () => {
    const data = await confirmWhenStill(async () => ({ data: { confirmed: false, unknown: true } }), still, () => true, now)
    expect(data.confirmed).toBe(false)
  })

  it('bucht nichts, wenn die Seite inzwischen verlassen ist', async () => {
    const confirm = vi.fn()
    expect(await confirmWhenStill(confirm, still, () => false, now)).toBeNull()
    expect(confirm).not.toHaveBeenCalled()
  })
})

describe('testBlocked', () => {
  const tr = (s) => s
  const frei = { grab: null, store: null }

  it('steuert ein anderes Printloom den Arm, bietet das Fach keine Fahrt an', () => {
    expect(testBlocked(frei, { foreign: true, state: 'foreign' }, tr)).toMatch(/Ein anderes Printloom steuert den Arm/)
    expect(testBlocked(frei, { foreign: true, state: 'unreadable' }, tr)).toMatch(/nicht lesbar/)
  })

  it('sonst gilt der Grund des Servers, ohne Stand bleibt gesperrt', () => {
    expect(testBlocked(frei, { foreign: false, state: 'own' }, tr)).toBe('')
    expect(testBlocked(frei, null, tr)).toBe('')
    expect(testBlocked(null, null, tr)).toBe('Wird geprüft …')
    expect(testBlocked({ grab: 'Notaus' }, null, tr)).toBe('Notaus')
  })
})
