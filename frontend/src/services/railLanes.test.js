import { describe, it, expect } from 'vitest'
import { railLanes } from './railLanes'

describe('railLanes', () => {
  it('weit auseinander: alle in einer Zeile', () => {
    expect(railLanes([90, 50, 10], 18)).toEqual([0, 0, 0])
  })
  it('zu nah: untereinander, danach wieder oben', () => {
    expect(railLanes([10, 15, 20, 60], 18)).toEqual([0, 1, 2, 0])
  })
  it('gleiche Stelle und leere Liste', () => {
    expect(railLanes([40, 40], 18)).toEqual([0, 1])
    expect(railLanes([], 18)).toEqual([])
  })
})
