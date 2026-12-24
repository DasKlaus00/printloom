import { describe, it, expect, vi, beforeEach } from 'vitest'
vi.mock('./api', () => ({ controlService: { runOp: vi.fn() }, rackManagerService: { takeFromMagazine: vi.fn() } }))
import { controlService, rackManagerService } from './api'
import { grabFromMagazine } from './magazineGrab'

beforeEach(() => {
  vi.clearAllMocks()
  controlService.runOp.mockResolvedValue({ data: { success: true, running: false, script: 'G90' } })
  rackManagerService.takeFromMagazine.mockResolvedValue({ data: { magazine_counts: [4, 0, 0] } })
})

describe('Platte aus dem Magazin holen und abbuchen', () => {
  it('fertige Fahrt: gebucht, Bestand kommt zurück', async () => {
    const r = await grabFromMagazine(2, 'Holen')
    expect(rackManagerService.takeFromMagazine).toHaveBeenCalledWith(2)
    expect(r).toMatchObject({ ok: true, counts: [4, 0, 0], script: 'G90' })
  })
  it('abgelehnte Fahrt: wirft und bucht nichts', async () => {
    controlService.runOp.mockRejectedValue(new Error('Move out of range'))
    await expect(grabFromMagazine(1, 'Holen')).rejects.toThrow('Move out of range')
    expect(rackManagerService.takeFromMagazine).not.toHaveBeenCalled()
  })
  it('fährt noch: kein OK, sondern Hinweis auf den gesenkten Bestand', async () => {
    controlService.runOp.mockResolvedValue({ data: { running: true } })
    const r = await grabFromMagazine(1, 'Holen')
    expect(r.msg).toContain('fährt noch')
    expect(r.msg).not.toContain('OK')
  })
  it('Buchung scheitert: Fehlermeldung statt stiller Konsole', async () => {
    rackManagerService.takeFromMagazine.mockRejectedValue(new Error('weg'))
    const r = await grabFromMagazine(1, 'Holen')
    expect(r.ok).toBe(false)
    expect(r.msg).toContain('Bestand nicht gebucht')
  })
})
