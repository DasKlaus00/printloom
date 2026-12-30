import { describe, it, expect } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import TodoList from '../components/farm/TodoList'
import { buildTodo } from './todo'

/* Das Panel mit echter Datenform einmal wirklich zeichnen. */
const html = (todo) => renderToStaticMarkup(createElement(TodoList, { todo, onJump: () => {} }))
const rack = { plates_open: 1, plate_target: '3-1', magazine_count: 2,
  slots: { '1-2': { status: 'done', file_name: 'halter.3mf' } } }
const status = { running: true, paused: false, jobs: [], error_help: null, recovery: null }
const maintenance = { items: [] }

describe('Panel „Zu tun“', () => {
  it('leer und vollständig bekannt: „Nichts zu tun“', () => {
    const out = html({ ...buildTodo({ status, rack: { slots: {} }, forecast: { spools: {} }, maintenance }), rack: null })
    expect(out).toContain('Nichts zu tun')
  })
  it('unbekannter Regal-Stand wird genannt, nicht als erledigt gezeigt', () => {
    const out = html({ ...buildTodo({ status, maintenance }), rack: null })
    expect(out).toContain('Regal-Stand unbekannt.')
    expect(out).not.toContain('Nichts zu tun')
  })
  it('zeigt „Entnommen“ je Fach und „Liegt drin“ mit dem Zielfach', () => {
    const out = html({ ...buildTodo({ status, rack, maintenance }), rack })
    expect(out).toContain('Entnommen')
    expect(out).toContain('halter.3mf')
    expect(out).toContain('Liegt drin')
    expect(out).toContain('Regal 3, Fach 1')
  })
})

describe('Panel „Zu tun“: viele fertige Drucke', () => {
  const slots = Object.fromEntries(['1-1', '1-2', '2-1', '2-2', '2-3']
    .map(k => [k, { status: 'done', file_name: `Teil ${k}.3mf` }]))
  const full = { slots }
  const out = html({ ...buildTodo({ status, rack: full, maintenance }), rack: full })

  it('gesammelt, aber jede Taste liegt offen da', () => {
    expect(out).toContain('5 fertige Drucke entnehmen')
    expect(out).not.toContain('<details')
    for (const k of Object.keys(slots)) expect(out).toContain(`aria-label="Fach ${k}: Druck entnommen"`)
  })
  it('ist nur so hoch wie sein Inhalt', () => {
    expect(out).toContain('panel-natural')
  })
  it('jede Zeile hat eine Taste', () => {
    const todo = buildTodo({ status: { ...status, paused: true }, rack: { ...full, ...rack, slots },
      maintenance: { items: [{ id: 1, name: 'Schienen', due: true }] } })
    const rows = html({ ...todo, rack }).split('<li class="rounded').slice(1)
    expect(rows.length).toBe(todo.items.length)
    for (const row of rows) expect(row).toContain('<button')
  })
})
