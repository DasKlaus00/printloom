import { describe, it, expect, vi } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { spaceShouldPause } from './farmPause'
import { createSerialQueue } from './serialQueue'
import { createRollbackSaver } from './rollbackSaver'
import { initialMapping, canApplyMapping } from './amsDraft'
import { slotsFromStatus } from './amsSlots'
import { amsMissing } from './amsUtils'
import { magazineGap, runApply } from './teachApply'
import { updateFailed } from './updateOutcome'
import { mergeOntoLoaded } from './geometryDraft'
import { setPrinterOverride } from './printerBlocks'
import { rackManagerService, autofarmService } from './api'

const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const read = (rel) => fs.readFileSync(path.join(SRC, rel), 'utf8')

describe('Leertaste pausiert nur', () => {
  const body = { closest: () => null }
  const state = { running: true, paused: false, dialogOpen: false }
  const space = (extra = {}) => ({ code: 'Space', target: body, ...extra })

  it('pausiert einen laufenden Lauf', () => expect(spaceShouldPause(space(), state)).toBe(true))
  it('setzt nie fort', () => expect(spaceShouldPause(space(), { ...state, paused: true })).toBe(false))
  it('nicht auf Knopf, gehalten oder bei offenem Dialog', () => {
    expect(spaceShouldPause(space({ target: { closest: () => ({}) } }), state)).toBe(false)
    expect(spaceShouldPause(space({ repeat: true }), state)).toBe(false)
    expect(spaceShouldPause(space(), { ...state, dialogOpen: true })).toBe(false)
  })
})

describe('Schnittstellen', () => {
  it('Pause schickt den Zielzustand, Magazin nur ein Regal', async () => {
    const api = (await import('./api')).default
    const post = vi.spyOn(api, 'post').mockResolvedValue({})
    const put = vi.spyOn(api, 'put').mockResolvedValue({})
    await autofarmService.pause(true)
    await rackManagerService.setMagazine(2, 4)
    expect(post).toHaveBeenCalledWith('/autofarm/pause', { paused: true })
    expect(put).toHaveBeenCalledWith('/rack-manager/magazine/2', { count: 4 })
    post.mockRestore(); put.mockRestore()
  })
  it('Auto Farm schreibt beim Zähler nicht alle Regale', () => {
    expect(read('pages/AutoFarm.jsx')).not.toMatch(/magazine_counts:\s*counts/)
  })
})

describe('AMS-Zuordnung eines Jobs', () => {
  const fil = [{ type: 'PLA' }, { type: 'PLA' }, { type: 'PETG' }]
  const slots = [{ gid: 0 }, { gid: 1 }]
  it('ein fehlendes Fach bleibt offen und sperrt „Übernehmen“', () => {
    const m = initialMapping('', fil, slots)
    expect(m).toEqual([0, 1, null])
    expect(canApplyMapping(m, '', fil, slots)).toBe(false)
  })
  it('vollständig und geändert darf übernommen werden', () => {
    expect(canApplyMapping([0, 1, 1], '', fil, slots)).toBe(true)
    expect(canApplyMapping([0, 1, 1], '0,1,1', fil, slots)).toBe(false)
  })
  it('die Auswahl allein speichert nicht', () => {
    const src = read('components/farm/Ams.jsx')
    expect(src.match(/onChange\(/g)).toHaveLength(1)            // nur „Übernehmen“
    expect(src).toMatch(/<button onClick=\{\(\) => onChange\(mapArr\.join/)
  })
  it('neuer AMS-Stand hebt die Sperre auf', () => {
    const status = (type) => ({ ams: { ams: [{ id: '0', tray: [{ id: '0', tray_type: type, tray_color: 'FF0000FF' }] }] } })
    const want = [{ type: 'PETG', color: '#FF0000' }]
    expect(amsMissing(want, slotsFromStatus(status('PLA')))).toHaveLength(1)
    expect(amsMissing(want, slotsFromStatus(status('PETG')))).toHaveLength(0)
  })
})

describe('Speichern nacheinander', () => {
  it('die zweite Änderung trägt die neue Revision', async () => {
    let server = 1, rev = 1
    const saved = []
    const put = async (value, sent) => {
      await new Promise(r => setTimeout(r, 5))
      if (sent !== server) throw new Error('409')
      saved.push(value)
      return ++server
    }
    const q = createSerialQueue()
    const save = (v) => q.run(async () => { rev = await put(v, rev) })
    await Promise.all([save('a'), save('b')])
    expect(saved).toEqual(['a', 'b'])
  })
  it('clear() verwirft Wartende', async () => {
    const q = createSerialQueue()
    const ran = []
    const first = q.run(async () => { q.clear(); ran.push(1) })
    const second = q.run(async () => { ran.push(2) })
    await Promise.all([first, second])
    expect(ran).toEqual([1])
  })
})

describe('Datei-AMS-Zuordnung', () => {
  it('abgelehntes Speichern zeigt wieder den alten Wert samt Fehler', async () => {
    const shown = [], failed = []
    const saver = createRollbackSaver({
      send: async () => { throw new Error('nein') },
      show: v => shown.push(v), fail: e => failed.push(e.message),
    })
    saver.load('alt')
    await saver.save('neu')
    expect(shown).toEqual(['neu', 'alt'])
    expect(failed).toEqual(['nein'])
  })
})

describe('Einmessen', () => {
  it('Abstand ≤ 0 ist keiner', () => {
    expect(magazineGap(7, 7, 7, 30)).toBeNull()
    expect(magazineGap(487, 7, 7, 30)).toBe(50)
  })
  it('abgelehntes Speichern meldet keinen Erfolg', async () => {
    const res = await runApply(async () => { throw new Error('409') }, {})
    expect(res.ok).toBe(false)
    expect((await runApply(async () => {}, {})).ok).toBe(true)
  })
})

describe('Ergebnis des Updates', () => {
  const info = { update_available: true, installed_digest: 'sha256:alt' }
  it('gleiche Version mit neuem Image ist gelungen', () => {
    expect(updateFailed('1.0.0', info, { current: '1.0.0', installed_digest: 'sha256:neu' })).toBe(false)
    expect(updateFailed('1.0.0', info, { current: '1.0.0', update_result: { state: 'ok' } })).toBe(false)
  })
  it('gleiche Version und gleiches Image ist fehlgeschlagen', () => {
    expect(updateFailed('1.0.0', info, { current: '1.0.0', installed_digest: 'sha256:alt' })).toBe(true)
    expect(updateFailed('1.0.0', info, { current: '1.0.0', update_result: { state: 'failed' } })).toBe(true)
  })
})

describe('Drucker-Tab', () => {
  it('behält Felder, die er nicht führt', () => {
    const loaded = { compact_entry_mm: 230, holder: 'compact', storage: { extra: 1, y_engage: 1 },
                     rack_geo: { 1: { extra: 2, name: 'alt', x: 1 } } }
    const out = mergeOntoLoaded(loaded, { storage: { y_engage: 5 }, rack_geo: { 1: { x: 9 } } })
    expect(out.compact_entry_mm).toBe(230)
    expect(out.holder).toBe('compact')
    expect(out.storage).toEqual({ extra: 1, y_engage: 5 })
    expect(out.rack_geo[1]).toEqual({ extra: 2, x: 9 })
  })
  it('geänderter oder gelöschter eigener G-code nimmt die U1-Bestätigung zurück', () => {
    const ps = [{ id: 'a', confirmed_for: 3, gcode_override: { eject: 'G1' } }]
    expect(setPrinterOverride(ps, 'a', 'eject', 'G2')[0].confirmed_for).toBeNull()
    const cleared = setPrinterOverride(ps, 'a', 'eject', null)[0]
    expect(cleared.confirmed_for).toBeNull()
    expect(cleared.gcode_override).toEqual({})
  })
})

describe('Quelltext', () => {
  it('kein STUN-Server', () => {
    expect(read('components/farm/Camera.jsx')).not.toMatch(/stun:/)
  })
  it('„X1C Live starten“ baut die Verbindung auf', () => {
    expect(read('pages/Steuerung.jsx')).toMatch(/onClick=\{connectLiveCam\} disabled=\{!bambuDevice\}/)
  })
  it('Konfiguration: Speichern erst nach erfolgreichem Laden', () => {
    const src = read('pages/Configuration.jsx')
    expect(src).not.toMatch(/disabled=\{saving\} className="btn btn-secondary/)
    expect(src).toMatch(/disabled=\{saving \|\| !plugLoaded \|\| !costLoaded\}/)
    expect(src).toMatch(/!camLoaded\[bambu\.id\]\}/)
  })
})
