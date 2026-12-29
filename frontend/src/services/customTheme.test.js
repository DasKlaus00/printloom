/* Eigene Farben: OG muss Zeile für Zeile dem generierten Block in index.css
   entsprechen (eine Wahrheit), Dateien werden streng geprüft, und kaputte Daten
   führen zurück zu OG, ohne etwas zu überschreiben. */
import { describe, it, expect, beforeEach } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import vm from 'node:vm'
import {
  OG, OG_ID, ROLES, MODES, CACHE_KEY, buildVars, channelText, contrastProblems, copyOf, deleteTheme,
  loadThemes, activeId, activeTheme, makeReadable, mix, parseThemeFile, saveTheme, selectPalette, themeFile,
} from './customTheme'
import { applyPalette, applyTheme, previewPalette } from './theme'

const HERE = dirname(fileURLToPath(import.meta.url))
const read = (rel) => readFileSync(resolve(HERE, rel), 'utf8').replace(/\r\n/g, '\n')

// Dasselbe Format wie block() in theme_vars.py.
function block(selector, mode) {
  const vars = buildVars(OG[mode], mode)
  const roles = vars.slice(0, vars.findIndex(([n]) => n === 's-50'))
  const line = (part) => '  ' + part.map(([n, h]) =>
    `--${n}: ${channelText(h).split(' ').map(c => c.padStart(3)).join(' ')};`).join('  ')
  const out = [`${selector} {`]
  for (let i = 0; i < roles.length; i += 6) out.push(line(roles.slice(i, i + 6)))
  for (let i = roles.length; i < vars.length; i += 11) {
    out.push(line(vars.slice(i, i + 6)), line(vars.slice(i + 6, i + 11)))
  }
  out.push(`  color-scheme: ${mode};`, '}')
  return out.join('\n')
}

let store, style, attrs, meta
beforeEach(() => {
  store = new Map()
  style = new Map()
  attrs = {}
  meta = {}
  globalThis.localStorage = {
    getItem: k => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: k => store.delete(k),
  }
  globalThis.document = {
    documentElement: {
      setAttribute: (k, v) => { attrs[k] = v },
      style: { setProperty: (k, v) => style.set(k, v), removeProperty: k => style.delete(k) },
    },
    querySelector: () => ({ setAttribute: (k, v) => { meta[k] = v } }),
  }
  globalThis.window = { dispatchEvent: () => {}, matchMedia: () => ({ matches: false, addEventListener: () => {} }) }
  globalThis.CustomEvent = class { constructor(type, init) { this.type = type; this.detail = init?.detail } }
})

const mine = () => {
  const t = copyOf(null, 'Meins')
  return { ...t, light: { ...t.light, paper: '#ffffff' } }
}

describe('Rechenweg', () => {
  it('ergibt für OG genau den Block aus index.css', () => {
    const css = read('../index.css')
    const gen = css.slice(css.indexOf('/* @@VARS-BEGIN@@ */\n') + '/* @@VARS-BEGIN@@ */\n'.length, css.indexOf('\n/* @@VARS-END@@ */'))
    expect(`${block(':root,\n[data-theme="light"]', 'light')}\n\n${block('[data-theme="dark"]', 'dark')}`).toBe(gen)
  })
  it('rundet wie Python (halbe Werte zur geraden Zahl)', () => {
    expect(mix('#010101', '#000000', .5)).toBe('#000000')
    expect(mix('#030303', '#000000', .5)).toBe('#020202')
  })
  it('endet auch bei Farben ohne jeden Kontrast', () => {
    const grey = Object.fromEntries(ROLES.map(r => [r, '#808080']))
    for (const mode of MODES) expect(buildVars(grey, mode).every(([, h]) => /^#[0-9a-f]{6}$/.test(h))).toBe(true)
  })
  it('„red“ ist nicht änderbar: Notaus bleibt wie bei OG', () => {
    expect(ROLES).not.toContain('red')
    const v = Object.fromEntries(buildVars({ ...OG.light, red: '#00ff00', paper: '#000000' }, 'light'))
    expect(v['rot-600']).toBe(OG.light.red)
  })
})

describe('Lesbarkeit', () => {
  it('OG hat keine Warnung', () => {
    for (const mode of MODES) expect(contrastProblems(OG[mode], mode)).toEqual([])
  })
  it('warnt bei heller Schrift auf heller Seite und macht sie lesbar', () => {
    const bad = { ...OG.light, ink: '#eeeeee' }
    expect(contrastProblems(bad, 'light').map(p => p.label)).toContain('Haupttext auf der Seite')
    const fixed = makeReadable(bad, 'light')
    expect(contrastProblems(fixed, 'light')).toEqual([])
    expect(fixed.paper).toBe(OG.light.paper)
  })
  it('warnt, wenn der Notaus im Rahmen untergeht', () => {
    const bad = { ...OG.light, frame: OG.light.red }
    expect(contrastProblems(bad, 'light').map(p => p.label)).toContain('Notaus auf dem Rahmen')
  })
  it('findet auch bei widersprüchlichen Farben einen lesbaren Stand', () => {
    for (const hex of ['#000000', '#ffffff', '#808080', '#ff0000']) {
      for (const mode of MODES) {
        const all = Object.fromEntries(ROLES.map(r => [r, hex]))
        expect(contrastProblems(makeReadable(all, mode), mode), `${mode} ${hex}`).toEqual([])
      }
    }
  })
})

describe('Theme-Datei', () => {
  const good = () => JSON.parse(themeFile(mine()))
  const parse = (change) => { const x = good(); change(x); return parseThemeFile(JSON.stringify(x)) }

  it('Export und Import ergeben dasselbe', () => {
    const t = mine()
    expect(parseThemeFile(themeFile(t)).theme).toEqual({ name: t.name, light: t.light, dark: t.dark })
  })
  it('lehnt alles Unbekannte ab', () => {
    expect(parseThemeFile('x'.repeat(30000)).error).toBe('size')
    expect(parseThemeFile('{').error).toBe('json')
    expect(parseThemeFile('[]').error).toBe('type')
    expect(parse(x => { x.schema = 2 }).error).toBe('schema')
    expect(parse(x => { x.css = 'body{}' }).error).toBe('fields')
    expect(parse(x => { x.name = 'a'.repeat(41) }).error).toBe('name')
    expect(parse(x => { x.name = '   ' }).error).toBe('name')
    expect(parse(x => { x.light.red = '#000000' }).error).toBe('colors')
    expect(parse(x => { x.light.ink = 'red;}body{display:none' }).error).toBe('colors')
    expect(parse(x => { x.dark.ink = '#fff' }).error).toBe('colors')
    expect(parse(x => { delete x.dark.ink }).error).toBe('colors')
  })
})

describe('Speichern und Anwenden', () => {
  it('ohne Wahl gilt OG und nichts wird gesetzt', () => {
    applyTheme('light')
    expect(activeId()).toBe(OG_ID)
    expect(style.size).toBe(0)
  })
  it('gewählte Farben liegen am <html>, OG räumt sie wieder weg', () => {
    const t = mine()
    expect(saveTheme(t)).toBe(true)
    applyPalette(t.id)
    expect(style.get('--paper')).toBe('255 255 255')
    expect(meta.content).toBe(t.light.frame)
    applyPalette(OG_ID)
    expect(style.size).toBe(0)
    expect(meta.content).toBe('#dfdfd8')
  })
  it('die Vorschau speichert nichts', () => {
    previewPalette({ mode: 'dark', colors: { ...OG.dark, paper: '#000000' } })
    expect(attrs['data-theme']).toBe('dark')
    expect(style.get('--paper')).toBe('0 0 0')
    previewPalette(null)
    expect(style.size).toBe(0)
    expect(store.size).toBe(0)
  })
  it('die Vorschau meldet keinen Wechsel (sonst spränge der Editor-Reiter zurück)', () => {
    const events = []
    window.dispatchEvent = e => events.push(e.type)
    previewPalette({ mode: 'dark', colors: OG.dark })
    previewPalette(null)
    expect(events).toEqual([])
  })
  it('Löschen des gewählten Themes führt zu OG', () => {
    const t = mine()
    saveTheme(t); selectPalette(t.id)
    expect(deleteTheme(t.id)).toBe(true)
    expect(loadThemes()).toEqual([])
    expect(activeId()).toBe(OG_ID)
  })
  it('kaputte Daten: OG, und vor dem Überschreiben eine Sicherung', () => {
    store.set('printloom_custom_themes', '{kaputt')
    store.set('printloom_palette', 'tabc')
    expect(activeTheme()).toBeNull()
    expect(store.get('printloom_custom_themes')).toBe('{kaputt')
    saveTheme(mine())
    expect(store.get('printloom_custom_themes_broken')).toBe('{kaputt')
    expect(loadThemes()).toHaveLength(1)
  })
})

describe('Vorab-Skript in index.html', () => {
  const script = read('../../index.html').match(/<script>([\s\S]*?)<\/script>/)[1]
  const run = () => vm.runInNewContext(script, { localStorage, document, window: {} })

  it('setzt die abgelegten Farben vor dem ersten Bild', () => {
    const t = mine()
    saveTheme(t); selectPalette(t.id)
    run()
    expect(style.get('--paper')).toBe('255 255 255')
  })
  it('bleibt bei kaputten oder fremden Werten ganz bei OG', () => {
    const t = mine()
    saveTheme(t); selectPalette(t.id)
    const cache = JSON.parse(store.get(CACHE_KEY))
    for (const bad of ['{', 'null', JSON.stringify({ ...cache, id: 'tfremd' }),
      JSON.stringify({ ...cache, light: { ...cache.light, '--ink': 'url(x)' } }),
      JSON.stringify({ ...cache, light: { '--paper': '1 2 3' } })]) {
      store.set(CACHE_KEY, bad)
      run()
      expect(style.size, bad).toBe(0)
    }
  })
})
