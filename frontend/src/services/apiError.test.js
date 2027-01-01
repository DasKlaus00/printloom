import { describe, it, expect, vi } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { apiError, apiDetail } from './apiError'

// Echte Formen von axios-Fehlern
const resp = (status, detail) => ({ response: { status, data: detail === undefined ? {} : { detail } } })

describe('API-Fehler als Satz', () => {
  it('Pydantic-Liste (422) wird lesbar, nie ein Objekt', () => {
    const t = apiError(resp(422, [{ loc: ['body', 'count'], msg: 'field required', type: 'missing' }]))
    expect(typeof t).toBe('string')
    expect(t).toContain('count')
  })
  it('ohne Antwort: Server nicht erreichbar', () => {
    expect(apiError({ message: 'Network Error' })).toBe('Server nicht erreichbar')
  })
  it('Zeitüberschreitung', () => {
    expect(apiError({ code: 'ECONNABORTED', message: 'timeout of 15000ms exceeded' })).toMatch(/Zeitüberschreitung/)
  })
  it('502 ohne detail', () => {
    expect(apiError(resp(502))).toBe('Server antwortet nicht (HTTP 502)')
  })
  it('detail als Text', () => {
    expect(apiError(resp(404, 'Job nicht gefunden'))).toBe('Job nicht gefunden')
  })
  it('Objekt mit message oder problems', () => {
    expect(apiError(resp(409, { error: 'X', message: 'Sequenzen geändert' }))).toBe('Sequenzen geändert')
    expect(apiError(resp(400, { problems: [{ template: 'A {0}', params: ['b'], message: 'A b' }] }))).toBe('A b')
  })
  it('Rückfall nur, wenn nichts Besseres da ist', () => {
    expect(apiError(resp(500), 'Speichern fehlgeschlagen')).toBe('Speichern fehlgeschlagen')
    expect(apiError(null, 'x')).toBe('x')
  })
  it('apiDetail liefert das rohe detail für Entscheidungen', () => {
    expect(apiDetail(resp(400, 'BACKUP_PASSWORT_FALSCH'))).toBe('BACKUP_PASSWORT_FALSCH')
    expect(apiDetail({})).toBeUndefined()
  })
})

describe('Quelltext', () => {
  it('rohes response?.data?.detail nur in apiError.js', () => {
    const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
    const funde = []
    const walk = (dir) => {
      for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
        const p = path.join(dir, e.name)
        if (e.isDirectory()) walk(p)
        else if (/\.(jsx?|tsx?)$/.test(e.name) && !/\.test\./.test(e.name) && e.name !== 'apiError.js') {
          if (fs.readFileSync(p, 'utf8').includes('response?.data?.detail')) funde.push(path.relative(SRC, p))
        }
      }
    }
    walk(SRC)
    expect(funde).toEqual([])
  })
})

describe('Ablehnungen mit eingesetzten Zahlen', () => {
  it('werden über ihre Vorlage übersetzt', () => {
    vi.stubGlobal('localStorage', { getItem: (k) => (k === 'ottomat3d_lang' ? 'en' : null) })
    try {
      expect(apiError(resp(400, 'Fach 3-4: Bis dicht darunter reicht der Druck aus Fach 3-7, der Greifer passt nicht dazwischen — ein höheres Fach nehmen')))
        .toBe('Slot 3-4: the print in slot 3-7 reaches to just below it and the gripper does not fit in between — use a higher slot')
      expect(apiError(resp(409, 'Regal 2: Der Arm hebt beim Holen zu hoch an, die Platte stieße an die darüber (Kalibrierung, „Platte aufnehmen“)')))
        .toBe('Rack 2: the arm lifts too high when picking up, the plate would hit the one above (Calibration, “Pick up the plate”)')
    } finally { vi.unstubAllGlobals() }
  })
})


describe('Grenze über dem obersten Fach', () => {
  it('die Ablehnung einer Handfahrt wird zerlegt und übersetzt', async () => {
    const { trCompactGrip } = await import('./apiError')
    expect(trCompactGrip('Fach 1-2: Hier passen höchstens 86 mm, sonst stößt der Druck über dem obersten Fach an')).toContain('86')
    expect(trCompactGrip('Höhe des Drucks unbekannt, und über dem obersten Fach ist nur begrenzt Platz — nicht in Fach 1-1 gelegt')).toContain('1-1')
  })
})
