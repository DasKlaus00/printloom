/* Jedes Eingabefeld und jede Taste braucht einen Namen für Screenreader und Sprachsteuerung.
   Ein Platzhalter ist keiner: Er verschwindet beim Tippen. Geprüft wird der Quelltext, damit
   auch Zustände auffallen, die gerade niemand sieht. */
import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { Linter } from 'eslint'
import { expect, it } from 'vitest'

const SRC = path.resolve(import.meta.dirname, '..')
const FIELDS = new Set(['input', 'select', 'textarea'])
const NAMED = new Set(['aria-label', 'aria-labelledby', 'title'])

const nameOf = (el) => el.openingElement?.name?.name
const attrs = (el) => el.openingElement.attributes
const has = (el, names) => attrs(el).some(a => a.type === 'JSXSpreadAttribute'
  || (names.has(a.name?.name) && !(a.value?.type === 'Literal' && !String(a.value.value).trim())))
const WORD = /[\p{L}\p{N}]/u           // „✕“ oder „▲“ liest niemand sinnvoll vor
const hidden = (el) => attrs(el).some(a => a.name?.name === 'aria-hidden' && a.value?.value !== 'false')
const text = (el, name) => {
  const v = attrs(el).find(a => a.name?.name === name)?.value
  return v?.type === 'Literal' ? v.value : null
}
/* Kann daraus sichtbarer Text werden? Ausdrücke im Zweifel ja, reine Symbole nein. */
const speaks = (n, field) => {
  if (!n || n === field) return false
  if (n.type === 'JSXText') return WORD.test(n.value)
  if (n.type === 'JSXExpressionContainer') return speaks(n.expression, field)
  if (n.type === 'ConditionalExpression') return speaks(n.consequent, field) || speaks(n.alternate, field)
  if (n.type === 'LogicalExpression') return speaks(n.right, field)
  if (n.type === 'Literal') return typeof n.value === 'string' && WORD.test(n.value)
  if (n.type === 'JSXFragment') return n.children.some(c => speaks(c, field))
  if (n.type === 'JSXElement') {
    if (hidden(n) || nameOf(n) === 'svg' || /Icon$/.test(nameOf(n) || '')) return false
    return has(n, new Set(['aria-label'])) || n.children.some(c => speaks(c, field)) || (/^[A-Z]/.test(nameOf(n) || '') && !n.children.length)
  }
  return n.type !== 'JSXEmptyExpression'
}

/* Eine id hilft nur, wenn in derselben Datei ein <label htmlFor> darauf zeigt. */
const labelled = (ctx, el) => {
  const id = attrs(el).find(a => a.name?.name === 'id')
  return !!id?.value && ctx.sourceCode.getText().includes(`htmlFor=${ctx.sourceCode.getText(id.value)}`)
}

const rule = {
  create: (ctx) => ({
    JSXElement(el) {
      const tag = nameOf(el)
      const up = ctx.sourceCode.getAncestors(el)
      if (FIELDS.has(tag)) {
        if (has(el, NAMED) || labelled(ctx, el) || text(el, 'type') === 'hidden') return
        if ((text(el, 'className') || '').split(' ').includes('hidden')) return
        if (up.some(a => a.type === 'JSXElement' && (nameOf(a) === 'Field'
          || (nameOf(a) === 'label' && a.children.some(c => speaks(c, el)))))) return
        ctx.report({ node: el, message: `<${tag}> ohne Namen` })
      } else if (tag === 'button' && !has(el, NAMED) && !el.children.some(c => speaks(c))) {
        ctx.report({ node: el, message: '<button> ohne Namen' })
      }
    },
  }),
}

const files = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap(e =>
  (e.isDirectory() ? files(path.join(dir, e.name)) : e.name.endsWith('.jsx') ? [path.join(dir, e.name)] : []))

const linter = new Linter()
linter.defineRule('names', rule)
const check = (code) => linter.verify(code, {
  parserOptions: { ecmaVersion: 2022, sourceType: 'module', ecmaFeatures: { jsx: true } }, rules: { names: 'error' },
}, 'x.jsx').filter(m => m.ruleId === 'names' || m.fatal)

it('der Wächter selbst erkennt, was fehlt', () => {
  const n = (jsx) => check(`const a = ${jsx}`).length
  expect(n('<input placeholder="Suchen" />')).toBe(1)
  expect(n('<label>Name<input /></label>')).toBe(0)
  expect(n('<input aria-label="Name" />')).toBe(0)
  expect(n('<button><svg /></button>')).toBe(1)
  expect(n('<button>{busy ? <svg /> : null}</button>')).toBe(1)
  expect(n('<button>{tr("Weg")}</button>')).toBe(0)
})

it('jedes Feld und jede Taste hat einen Namen', () => {
  const out = files(SRC).flatMap(f => check(readFileSync(f, 'utf8')).map(m => `${path.relative(SRC, f)}:${m.line} ${m.message}`))
  expect(out).toEqual([])
})
