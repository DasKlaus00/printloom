import { describe, it, expect, vi } from 'vitest'
import { askChoice, registerChoice } from './choice'

const opts = { title: 'T', options: [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }] }

describe('askChoice', () => {
  it('ohne Host wird nichts gewählt', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    await expect(askChoice(opts)).resolves.toBeNull()
    expect(warn).toHaveBeenCalled()
    warn.mockRestore()
  })
  it('reicht Frage und Antwort durch und meldet sich wieder ab', async () => {
    const host = vi.fn(async o => o.options[1].id)
    const off = registerChoice(host)
    await expect(askChoice(opts)).resolves.toBe('b')
    expect(host).toHaveBeenCalledWith(opts)
    off()
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    await expect(askChoice(opts)).resolves.toBeNull()
    warn.mockRestore()
  })
})
