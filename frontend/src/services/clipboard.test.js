/* Kopieren muss auch über http://<IP> gehen: dort fehlt navigator.clipboard ganz.
   Testumgebung ist node — document und navigator als Attrappe. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { readFileSync, readdirSync } from 'node:fs'
import { copyText } from './clipboard'

let field, button, exec
beforeEach(() => {
  field = { style: {}, focus: vi.fn(), select: vi.fn(), setSelectionRange: vi.fn(), remove: vi.fn() }
  button = { focus: vi.fn() }
  exec = vi.fn(() => true)
  vi.stubGlobal('document', {
    activeElement: button, createElement: () => field, body: { appendChild: vi.fn() }, execCommand: exec,
  })
})
afterEach(() => vi.unstubAllGlobals())

describe('copyText', () => {
  it('nutzt über https die Zwischenablage des Browsers', async () => {
    const writeText = vi.fn(async () => {})
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    expect(await copyText('abc')).toBe(true)
    expect(writeText).toHaveBeenCalledWith('abc')
    expect(exec).not.toHaveBeenCalled()
  })
  it('kopiert über http mit dem Textfeld, räumt auf und gibt den Fokus zurück', async () => {
    vi.stubGlobal('navigator', {})
    expect(await copyText('claude mcp add')).toBe(true)
    expect(field.value).toBe('claude mcp add')
    expect(exec).toHaveBeenCalledWith('copy')
    expect(field.remove).toHaveBeenCalled()
    expect(button.focus).toHaveBeenCalled()
  })
  it('nimmt das Textfeld auch, wenn der Browser die Zwischenablage verweigert', async () => {
    vi.stubGlobal('navigator', { clipboard: { writeText: async () => { throw new Error('NotAllowedError') } } })
    expect(await copyText('x')).toBe(true)
    expect(exec).toHaveBeenCalled()
  })
  it('meldet ehrlich, wenn beides scheitert', async () => {
    vi.stubGlobal('navigator', {})
    exec.mockReturnValue(false)
    expect(await copyText('x')).toBe(false)
    exec.mockImplementation(() => { throw new Error('gesperrt') })
    expect(await copyText('x')).toBe(false)
    expect(field.remove).toHaveBeenCalledTimes(2)
  })
})

it('niemand kopiert an copyText vorbei', () => {
  const src = new URL('../', import.meta.url)
  const direct = readdirSync(src, { recursive: true }).map(String)
    .filter(f => /\.jsx?$/.test(f) && !/clipboard(\.test)?\.js$/.test(f))
    .filter(f => readFileSync(new URL(f.replaceAll('\\', '/'), src), 'utf8').includes('navigator.clipboard'))
  expect(direct).toEqual([])
})
