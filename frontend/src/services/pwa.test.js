/* Installation als App: Angebot des Browsers aufheben, Zustand ehrlich melden. */
import { describe, it, expect, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { initInstall, installState, platformOf, promptInstall, subscribeInstall } from './pwa'
import { PATH_TO_PAGE } from './pages'

const fakeWin = (extra = {}) => ({
  matchMedia: () => ({ matches: false }), navigator: { userAgent: 'x' }, isSecureContext: true, ...extra,
})

describe('Installation', () => {
  it('hebt das Angebot auf und nutzt es genau einmal', async () => {
    const handlers = {}
    initInstall({ addEventListener: (t, fn) => { handlers[t] = fn } })
    const seen = vi.fn()
    subscribeInstall(seen)
    expect(installState(fakeWin()).canPrompt).toBe(false)
    const event = { preventDefault: vi.fn(), prompt: vi.fn(), userChoice: Promise.resolve({ outcome: 'accepted' }) }
    handlers.beforeinstallprompt(event)
    expect(event.preventDefault).toHaveBeenCalled()
    expect(installState(fakeWin()).canPrompt).toBe(true)
    expect(await promptInstall()).toBe(true)
    expect(await promptInstall()).toBe(false)
    expect(event.prompt).toHaveBeenCalledTimes(1)
    handlers.appinstalled()
    expect(installState(fakeWin()).installed).toBe(true)
    expect(seen).toHaveBeenCalled()
  })
  it('erkennt App-Fenster, iPad und fehlenden sicheren Kontext', () => {
    expect(installState(fakeWin({ matchMedia: q => ({ matches: q.includes('standalone') }) })).standalone).toBe(true)
    expect(installState(fakeWin({ navigator: { userAgent: 'x', standalone: true } })).standalone).toBe(true)
    expect(installState(fakeWin({ isSecureContext: false })).secure).toBe(false)
    expect(platformOf({ userAgent: 'Macintosh Safari/605', platform: 'MacIntel', maxTouchPoints: 5 })).toBe('ios')
    expect(platformOf({ userAgent: 'Windows Chrome/1 Safari/1 Edg/1' })).toBe('chromium')
  })
})

describe('Manifest', () => {
  const src = resolve(dirname(fileURLToPath(import.meta.url)), '..')
  const manifest = JSON.parse(readFileSync(resolve(src, '../public/manifest.webmanifest'), 'utf8'))

  it('bleibt unter jedem Basis-Pfad richtig (nur relative Adressen)', () => {
    const urls = [manifest.start_url, manifest.scope, ...manifest.shortcuts.map(s => s.url), ...manifest.icons.map(i => i.src)]
    expect(urls.filter(u => u.startsWith('/') || /^https?:/.test(u))).toEqual([])
  })
  it('jede Verknüpfung führt auf eine Seite, die es gibt', () => {
    expect(manifest.shortcuts.filter(s => !PATH_TO_PAGE[s.url.slice(1)]).map(s => s.url)).toEqual([])
  })
  it('der Service Worker wird nirgends am Basis-Pfad vorbei angemeldet', () => {
    for (const f of ['main.jsx', 'services/push.js']) {
      expect(readFileSync(resolve(src, f), 'utf8')).not.toMatch(/register\(\s*'\/sw\.js'/)
    }
  })
})
