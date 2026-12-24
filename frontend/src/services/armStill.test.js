import { describe, it, expect, vi } from 'vitest'
import { untilStill } from './armStill'

const lauf = (antworten) => {
  let t = 0
  const read = vi.fn(async () => {
    const a = antworten.length > 1 ? antworten.shift() : antworten[0]
    if (a instanceof Error) throw a
    return { data: a }
  })
  return { read, opt: { pause: async (ms) => { t += ms }, now: () => t } }
}

describe('Warten, bis der Arm steht (Einmessen)', () => {
  it('wartet, solange Klipper fährt — auch bei gleicher Position', async () => {
    const { read, opt } = lauf([{ x: 5, moving: true }, { x: 5, moving: true }, { x: 5, moving: false }])
    await untilStill(read, () => true, opt)
    expect(read).toHaveBeenCalledTimes(3)
  })
  it('Aussetzer und „unbekannt“ gelten nicht als Stillstand', async () => {
    const { read, opt } = lauf([new Error('weg'), { moving: null }, { moving: false }])
    await untilStill(read, () => true, opt)
    expect(read).toHaveBeenCalledTimes(3)
  })
  it('gibt nach drei Minuten mit Fehler auf statt freizugeben', async () => {
    const { read, opt } = lauf([{ moving: true }])
    await expect(untilStill(read, () => true, opt)).rejects.toThrow()
  })
  it('hört auf, wenn die Anzeige geschlossen ist', async () => {
    const { read, opt } = lauf([{ moving: true }])
    await untilStill(read, () => read.mock.calls.length < 2, opt)
    expect(read).toHaveBeenCalledTimes(2)
  })
})
