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
    const out = html({ ...buildTodo({ status, rack: { slots: {} }, maintenance }), rack: null })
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
