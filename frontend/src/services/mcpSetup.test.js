import { describe, it, expect } from 'vitest'
import { mcpSetup, needsClientHeader } from './mcpSetup'

describe('KI-Zugriff einrichten', () => {
  it('Befehl und JSON tragen Adresse und Schlüssel', () => {
    const s = mcpSetup('plk_x', { origin: 'http://192.168.1.5:8000', hostname: '192.168.1.5' })
    expect(s.command).toBe('claude mcp add --transport http --scope user printloom '
      + 'http://192.168.1.5:8000/api/mcp --header "Authorization: Bearer plk_x"')
    expect(JSON.parse(s.json).mcpServers.printloom).toEqual({
      type: 'http', url: 'http://192.168.1.5:8000/api/mcp', headers: { Authorization: 'Bearer plk_x' } })
  })
  it('ohne Schlüssel steht ein Platzhalter da', () => {
    expect(mcpSetup('', { origin: 'http://farm', hostname: 'farm' }).command).toContain('Bearer <KEY>')
  })
  it('über einen öffentlichen Namen weist sich der Client aus', () => {
    expect(['farm', 'localhost', '10.0.0.5', 'farm.local', '[::1]'].map(needsClientHeader))
      .toEqual([false, false, false, false, false])
    expect(needsClientHeader('farm.example.de')).toBe(true)
    expect(mcpSetup('k', { origin: 'https://farm.example.de', hostname: 'farm.example.de' }).command)
      .toMatch(/--header "Sec-Printloom-Client: mcp"$/)
  })
})
