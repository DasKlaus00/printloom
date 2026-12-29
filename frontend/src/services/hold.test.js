import { describe, it, expect, vi } from 'vitest'
import { createHold, HOLD_MS, HOLD_SHORT_MS } from './hold'

function setup(fire = vi.fn()) {
  let t = 1000
  const phases = []
  const h = createHold({ now: () => t, onPhase: p => phases.push(p), onFire: fire })
  return { h, fire, phases, wait: ms => { t += ms; h.tick() } }
}
const settle = () => new Promise(r => setTimeout(r, 0))

describe('Halten zum Ausführen (M07)', () => {
  it('kurzer Tipp und 1.099 ms: keine Ausführung', async () => {
    for (const ms of [0, 40, HOLD_MS - 1]) {
      const { h, fire, wait } = setup()
      h.press('p1'); wait(ms)
      expect(h.release('p1')).toBe(false)
      await settle()
      expect(fire).not.toHaveBeenCalled()
      expect(h.phase).toBe('idle')
    }
  })
  it('an der Grenze bereit, aber erst beim Loslassen genau einmal', async () => {
    const { h, fire, wait } = setup()
    h.press('p1'); wait(HOLD_MS)
    expect(h.phase).toBe('ready')
    await settle()
    expect(fire).not.toHaveBeenCalled()
    expect(h.release('p1')).toBe(true)
    expect(h.release('p1')).toBe(false)      // synthetisches zweites Ereignis
    await settle()
    expect(fire).toHaveBeenCalledTimes(1)
    expect(h.phase).toBe('idle')
  })
  it('kurzes Halten: ein Tipp reicht nicht, eine knappe halbe Sekunde schon', async () => {
    let t = 0
    const fire = vi.fn()
    const h = createHold({ now: () => t, onFire: fire, ms: HOLD_SHORT_MS })
    h.press('p1'); t = HOLD_SHORT_MS - 1
    expect(h.release('p1')).toBe(false)
    h.press('p1'); t += HOLD_SHORT_MS
    expect(h.release('p1')).toBe(true)
    await settle()
    expect(fire).toHaveBeenCalledTimes(1)
    expect(HOLD_SHORT_MS).toBeLessThan(HOLD_MS / 2)
  })
  it('außerhalb losgelassen: Abbruch', async () => {
    const { h, fire, wait } = setup()
    h.press('p1'); wait(2000)
    expect(h.release('p1', false)).toBe(false)
    await settle()
    expect(fire).not.toHaveBeenCalled()
  })
  it('Abbruch im Halten und in Bereit setzt nicht von selbst fort', async () => {
    for (const ms of [500, 2000]) {
      const { h, fire, wait } = setup()
      h.press('p1'); wait(ms); h.cancel(); wait(2000)
      expect(h.phase).toBe('idle')
      expect(h.release('p1')).toBe(false)
      await settle()
      expect(fire).not.toHaveBeenCalled()
    }
  })
  it('zweiter Finger bricht ab; fremde Eingabe löst nicht aus', async () => {
    const { h, fire, wait } = setup()
    h.press('p1'); wait(600); h.press('p2'); wait(2000)
    expect(h.phase).toBe('idle')
    h.press('p1'); wait(2000)
    expect(h.release('p2')).toBe(false)
    await settle()
    expect(fire).not.toHaveBeenCalled()
  })
  it('Tastenwiederholung startet nicht neu', () => {
    const { h, wait } = setup()
    h.press('k'); wait(800); h.press('k'); wait(300)
    expect(h.phase).toBe('ready')
  })
  it('während der Ausführung kein zweiter Start; nach Fehler neuer Versuch möglich', async () => {
    let scheitern
    const fire = vi.fn(() => new Promise((_, rej) => { scheitern = rej }))
    const { h, wait } = setup(fire)
    h.press('p'); wait(HOLD_MS); h.release('p')
    await settle()
    h.press('p'); h.cancel(); h.activate()
    expect(h.phase).toBe('running')
    scheitern(new Error('x'))
    await settle()
    expect(h.phase).toBe('idle')
    expect(fire).toHaveBeenCalledTimes(1)
  })
  it('Alternative: erste Aktivierung merkt nur vor, ohne Zeitlimit; Abbruch entwaffnet', async () => {
    const { h, fire, wait } = setup()
    expect(h.activate()).toBe(false)
    expect(h.phase).toBe('armed')
    wait(600000)
    expect(h.phase).toBe('armed')
    h.cancel()
    expect(h.activate()).toBe(false)
    expect(h.activate()).toBe(true)
    await settle()
    expect(fire).toHaveBeenCalledTimes(1)
  })
})
