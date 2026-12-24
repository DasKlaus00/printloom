/* Anleitung zum Verbinden eines KI-Programms (System → KI-Zugriff). */
import { withBase } from './basePath'

export const KEY_PLACEHOLDER = '<KEY>'

/** Muss der Client sich als Programm ausweisen? Ohne Browser nimmt Printloom über einen
    öffentlichen Namen (farm.example.de) nur Anfragen mit diesem Kopf an; IP-Adressen und
    Heimnetz-Namen gehen ohne (backend/app/services/request_guard.py). Zu viel schadet nie. */
export const needsClientHeader = (hostname) => {
  const h = String(hostname || '').toLowerCase()
  return h.includes('.') && !/^\d+(\.\d+){3}$/.test(h) && !h.endsWith('.local') && !h.endsWith('.lan')
}

/** → { url, headers, command, json } für die Adresse, unter der die Seite gerade offen ist. */
export function mcpSetup(key, loc = window.location) {
  const url = `${loc.origin}${withBase('/api/mcp')}`
  const headers = { Authorization: `Bearer ${key || KEY_PLACEHOLDER}` }
  if (needsClientHeader(loc.hostname)) headers['Sec-Printloom-Client'] = 'mcp'
  const flags = Object.entries(headers).map(([k, v]) => `--header "${k}: ${v}"`).join(' ')
  return {
    url,
    headers,
    // --header nimmt mehrere Werte und muss deshalb hinten stehen.
    command: `claude mcp add --transport http --scope user printloom ${url} ${flags}`,
    json: JSON.stringify({ mcpServers: { printloom: { type: 'http', url, headers } } }, null, 2),
  }
}
