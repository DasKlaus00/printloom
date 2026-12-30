// Unabhängige Abnahme von 6caba1b. Rot heißt: Befund.
import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { Linter } from 'eslint'
import { describe, expect, it, vi } from 'vitest'
import { needsPerson, rate } from './dayNightPlan'
import { TOAST_EVENT, toastFreedSlots } from './toast'

const SRC = path.resolve(import.meta.dirname, '..')

// Die Regel des Wächters unverändert aus seiner Datei, damit genau SIE geprüft wird.
// new Function ist hier vertretbar: Die Quelle ist eine versionierte Testdatei dieses Repos,
// die Vitest ohnehin ausführt; fremde Eingaben kommen nicht hinein.
const quelle = readFileSync(path.join(SRC, 'services/a11yNames.test.js'), 'utf8')
const regelText = quelle.slice(quelle.indexOf('const FIELDS'), quelle.indexOf('const files ='))
const rule = new Function(`${regelText}; return rule`)()
const linter = new Linter()
linter.defineRule('names', rule)
const funde = (jsx) => linter.verify(`const a = ${jsx}`, {
  parserOptions: { ecmaVersion: 2022, sourceType: 'module', ecmaFeatures: { jsx: true } }, rules: { names: 'error' },
}, 'x.jsx').length

describe('Wächter für Namen', () => {
  it.each([
    ['Taste nur mit Zeichen', '<button>✕</button>'],
    ['Zeichen als Ausdruck', '<button>{"×"}</button>'],
    ['verstecktes Zeichen', '<button><span aria-hidden="true">✕</span></button>'],
    ['Symbol-Komponente', '<button><ChevronIcon /></button>'],
    ['leerer Name', '<button aria-label=""><svg /></button>'],
    ['label ohne Text', '<label><input /></label>'],
    ['id ohne label', '<input id="x" />'],
  ])('erkennt: %s', (_, jsx) => expect(funde(jsx)).toBe(1))
})

// Unabhängig vom Wächter: Tasten, deren ganzer Inhalt aus Zeichen ohne Buchstaben besteht.
const dateien = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap(e =>
  (e.isDirectory() ? dateien(path.join(dir, e.name)) : e.name.endsWith('.jsx') ? [path.join(dir, e.name)] : []))

it('keine Taste im Code trägt nur ein Zeichen ohne Namen', () => {
  const l = new Linter()
  l.defineRule('zeichen', {
    create: (ctx) => ({
      JSXElement(el) {
        if (el.openingElement.name?.name !== 'button') return
        if (el.openingElement.attributes.some(a => a.type === 'JSXSpreadAttribute'
          || ['aria-label', 'aria-labelledby', 'title'].includes(a.name?.name))) return
        const kinder = el.children.filter(c => !(c.type === 'JSXText' && !c.value.trim()))
        if (kinder.length && kinder.every(c => c.type === 'JSXText' && !/[\p{L}\p{N}]/u.test(c.value))) {
          ctx.report({ node: el, message: kinder.map(c => c.value.trim()).join('') })
        }
      },
    }),
  })
  const out = dateien(SRC).flatMap(f => l.verify(readFileSync(f, 'utf8'), {
    parserOptions: { ecmaVersion: 2022, sourceType: 'module', ecmaFeatures: { jsx: true } }, rules: { zeichen: 'error' },
  }, 'x.jsx').filter(m => m.ruleId === 'zeichen').map(m => `${path.relative(SRC, f)}:${m.line} ${m.message}`))
  expect(out).toEqual([])
})

describe('needsPerson', () => {
  const plan = (x) => ({ id: 1, plate: true, reason: null, ...x })
  it('knappe Spule schlägt fehlende Platte', () => {
    expect(needsPerson(plan({ plate: false }), { state: 'short' })).toBe('during')
  })
  it('leeres Filament bleibt vor dem Start', () => {
    expect(needsPerson(plan({ plate: false }), { state: 'no_material' })).toBe('before')
  })
  it('Druck von Hand ohne Platte: nachts fertig zählt als Halt', () => {
    const at = (h) => new Date(2027, 0, 5, h).getTime()
    const r = rate([{ id: 1, startAt: at(15), endAt: at(23) }],
      { jobs: [plan({ plate: false, reason: 'by_hand' })], spools: {} }, { start: '22:00', end: '07:00' })
    expect(r.stops).toBe(1)
  })
})

describe('toastFreedSlots', () => {
  const lauf = (res) => {
    const gesehen = []
    vi.stubGlobal('window', { dispatchEvent: (e) => gesehen.push([e.type, e.detail.kind, e.detail.message]) })
    vi.stubGlobal('CustomEvent', class { constructor(type, o) { this.type = type; this.detail = o.detail } })
    toastFreedSlots(res, (s, x) => s.replace('{0}', x))
    vi.unstubAllGlobals()
    return gesehen
  }
  it('warnt mit den Fachnummern', () => {
    const [[typ, art, text]] = lauf({ data: { freed_slots: ['1-1', '2-3'] } })
    expect([typ, art]).toEqual([TOAST_EVENT, 'warn'])
    expect(text).toContain('1-1, 2-3')
  })
  it.each([[undefined], [{ data: {} }], [{ data: { freed_slots: [] } }]])('schweigt bei %j', (res) => {
    expect(lauf(res)).toEqual([])
  })
})
