import { describe, expect, it } from 'vitest'
import { fitScale } from '../../play/FitScreen'

describe('the game screen', () => {
  it('is drawn smaller only when it is taller than the room, and never tiny', () => {
    expect(fitScale(800, 0, 700, 0)).toBe(1)
    expect(fitScale(800, 0, 1000, 0)).toBe(0.8)
    expect(fitScale(800, 100, 900, 25)).toBeCloseTo(0.75)
    expect(fitScale(200, 0, 2000, 0)).toBe(0.4)
    expect(fitScale(800, 0, 0, 0)).toBe(1)
  })
})
