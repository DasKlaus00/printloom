/* Das Regal hat einen Ort: die Seite „Regal“. Hier die Wege dorthin und von dort weg. */
import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import RackTest from '../components/RackTest'
import { askCalibration, askRackTab, takeCalibration, takeRackTab, takeSection } from './pageTarget'
import { navGroups, pageForPath } from './pages'
import { trReason } from './apiError'

const src = (p) => fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', p), 'utf8')

describe('Seite „Regal“', () => {
  it('steht in der Leiste, das alte Lesezeichen /rack führt weiter hin', () => {
    expect(pageForPath('/rack')).toBe('rack')
    expect(navGroups().flatMap(g => g.pages).filter(p => p.id === 'rack')).toHaveLength(1)
  })

  it('Vorwahl für Reiter und Kalibrierung nimmt dem Drucker-Tab nichts weg', () => {
    askRackTab('settings')
    askCalibration({ stage: 'racks', rack: 2, slot: 7 })
    expect(takeSection()).toBeNull()
    expect(takeRackTab()).toBe('settings')
    expect(takeCalibration()).toEqual({ stage: 'racks', rack: 2, slot: 7 })
    expect(takeCalibration()).toBeNull()
  })

  it('Konfiguration stellt das Regal nicht mehr selbst ein, sie verweist', () => {
    const config = src('pages/Configuration.jsx')
    expect(config).not.toContain('rackManagerService')
    expect(config).toContain("askRackTab('settings')")
  })

  it('Regal-Seite und Setup benutzen dieselben Bausteine', () => {
    for (const p of ['components/RackSettings.jsx', 'pages/Setup.jsx']) {
      for (const teil of ['RackSizeFields', 'RackMix', 'CompactRackPlan']) expect(src(p), p).toContain(`<${teil}`)
    }
    expect(src('pages/AutoFarm.jsx')).toContain('<RackBoard')
    expect(src('pages/RackManager.jsx')).toContain('<RackBoard')
  })

  it('„Greifen testen“ bleibt gesperrt, bis der Server geantwortet hat, und nennt den Grund', () => {
    const h = renderToStaticMarkup(createElement(RackTest, { rack: 1, slot: 3 }))
    expect(h).toMatch(/<button[^>]*disabled=""[^>]*>(?:(?!<\/button>).)*Greifen testen/s)
    expect(h).toContain('Wird geprüft')
    expect(h).not.toContain('Platte zurücklegen')
  })

  it('Gründe mit Regalnummer werden übersetzbar zerlegt', () => {
    const text = 'Regal 2: Der Arm hebt beim Holen zu hoch an, die Platte stieße an die darüber (Kalibrierung, „Platte aufnehmen“)'
    expect(trReason(text)).toBe(text)
  })
})
