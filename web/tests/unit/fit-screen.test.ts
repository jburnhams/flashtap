import { describe, expect, it } from 'vitest'
import { fitScale, fitScore, fitWidths, LEAST, MOST } from '../../play/FitScreen'

const wide = { width: 1400, height: 800 }

describe('the game screen', () => {
  it('is drawn larger or smaller so that all of it is in view, and never tiny or a poster', () => {
    expect(fitScale(wide, { width: 700, height: 600 })).toBeCloseTo(4 / 3)
    expect(fitScale(wide, { width: 1400, height: 1000 })).toBe(0.8)
    expect(fitScale(wide, { width: 300, height: 100 })).toBe(MOST)
    expect(fitScale({ width: 300, height: 200 }, { width: 300, height: 2000 })).toBe(LEAST)
    expect(fitScale(wide, { width: 0, height: 0 })).toBe(1)
  })

  it('likes the layout that covers more of the window, drawn larger', () => {
    expect(fitScore(wide, { width: 700, height: 400 })).toBeGreaterThan(fitScore(wide, { width: 1400, height: 250 }))
  })

  it('tries widths from a small phone to one shrunk to fit', () => {
    const widths = fitWidths(1200)
    expect(widths[0]).toBe(320)
    expect(widths.at(-2)).toBe(1200)
    expect(widths.at(-1)).toBe(2000)
  })
})
