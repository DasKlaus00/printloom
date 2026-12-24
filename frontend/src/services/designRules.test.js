import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

/* Quelltext-Wächter Design 06: Kritische Aktionen laufen über HoldButton, Entscheidungen
   über askChoice, Dialoge über Sheet, Schalter über Switch. */

const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

function files(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(e => {
    const p = path.join(dir, e.name)
    if (e.isDirectory()) return e.name === 'lang' ? [] : files(p)
    return /\.jsx?$/.test(e.name) && !/\.test\.jsx?$/.test(e.name) && !['i18n.js', 'changelog.js'].includes(e.name)
      ? [p] : []
  })
}
const SOURCES = files(SRC).map(p => [path.relative(SRC, p).replace(/\\/g, '/'), fs.readFileSync(p, 'utf8')])
const hits = (re, allowed = []) => SOURCES.filter(([rel, text]) => !allowed.includes(rel) && re.test(text)).map(([rel]) => rel)

describe('Design-Regeln', () => {
  it('keine Ja/Nein-Rückfrage mehr', () => {
    expect(hits(/window\.confirm\s*\(|\bconfirmDialog\b|(^|[^\w.])confirm\(/m)).toEqual([])
  })
  it('Overlays nur über Sheet (Ausnahmen: Update-Sperre und Menü)', () => {
    expect(hits(/fixed inset-0/, ['components/Sheet.jsx', 'App.jsx', 'components/Navigation.jsx'])).toEqual([])
  })
  it('keine handgebauten Schalter', () => {
    expect(hits(/rounded-full bg-white/)).toEqual([])
  })
})
