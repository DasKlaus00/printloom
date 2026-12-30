/* „Entnommen“ mit Rückgängig: Der Eintrag bleibt 10 s, ein abgelehntes Zurücknehmen ist endgültig,
   ein Netzfehler nicht. „final“ kommt nur, wenn die Entnahme wirklich gilt. */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { rackManagerService } from './api'
import { takeSlot, undoTaken, takenList, releasedCount, subscribeTaken, RACK_CHANGED_EVENT } from './taken'

let events
beforeEach(() => {
  vi.useFakeTimers()
  events = []
  vi.stubGlobal('window', { dispatchEvent: (e) => { if (e.type === RACK_CHANGED_EVENT) events.push(e.detail.type) } })
  vi.stubGlobal('CustomEvent', class { constructor(type, o) { this.type = type; this.detail = o?.detail } })
  vi.spyOn(rackManagerService, 'slotTaken').mockResolvedValue({ data: { undo: { token: 'abc', seconds: 10 } } })
})
afterEach(async () => { await vi.runAllTimersAsync(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('taken', () => {
  it('nach 10 s gilt die Entnahme', async () => {
    await takeSlot('1-1')
    expect(takenList().map(e => e.slot)).toEqual(['1-1'])
    vi.advanceTimersByTime(9999)
    expect(events).toEqual(['taken'])
    vi.advanceTimersByTime(1)
    expect(events).toEqual(['taken', 'final'])
    expect(takenList()).toEqual([])
    // Der Server bucht erst nach seiner Netz-Zugabe: dann noch einmal laden.
    vi.advanceTimersByTime(3500)
    expect(events).toEqual(['taken', 'final', 'released'])
  })

  it('nach der Buchung am Server ändert sich der Zähler: Die Vorhersage wird neu geholt', async () => {
    const start = releasedCount()
    const seen = []
    const stop = subscribeTaken(() => seen.push(releasedCount() - start))
    await takeSlot('1-4')
    vi.advanceTimersByTime(10000)
    expect(releasedCount()).toBe(start)          // „final“: Der Server hält das Fach noch zurück
    vi.advanceTimersByTime(3500)
    expect(releasedCount()).toBe(start + 1)
    expect(seen.at(-1)).toBe(1)
    stop()
  })

  it('zurückgenommen: kein „final“', async () => {
    const undo = vi.spyOn(rackManagerService, 'slotTakenUndo').mockResolvedValue({})
    await takeSlot('1-2')
    await undoTaken('1-2')
    expect(undo).toHaveBeenCalledWith('1-2', 'abc')
    vi.advanceTimersByTime(20000)
    expect(events).toEqual(['taken', 'undone'])
  })

  it('abgelehnt ist endgültig, ein Netzfehler nicht', async () => {
    const undo = vi.spyOn(rackManagerService, 'slotTakenUndo').mockRejectedValueOnce(new Error('Network Error'))
    await takeSlot('1-3')
    await expect(undoTaken('1-3')).rejects.toThrow()
    expect(takenList()).toHaveLength(1)
    undo.mockRejectedValueOnce({ response: { status: 409 } })
    await expect(undoTaken('1-3')).rejects.toBeTruthy()
    expect(takenList()).toEqual([])
    expect(events).toEqual(['taken', 'refused'])
  })
})
