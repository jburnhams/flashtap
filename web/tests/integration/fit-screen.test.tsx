import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { FitArea, FitScreen } from '../../play/FitScreen'

// jsdom lays nothing out, so a round's height is given as a browser would work it out from the width it is laid at.
let refit = () => {}
let heightAt: (width: number) => number
const disconnect = vi.fn()

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class {
    constructor(on: () => void) { refit = on }
    observe() {}
    disconnect = disconnect
  })
  vi.stubGlobal('innerHeight', 800)
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000)
  vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockReturnValue(0)
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockImplementation(function (this: HTMLElement) { return heightAt(parseFloat(this.style.width)) })
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const scale = (el: HTMLElement) => Number(el.dataset.scale)
const shown = (round: React.ReactNode = 'round') => render(<FitArea><FitScreen>{round}</FitScreen></FitArea>)

describe('a round on the play screen', () => {
  it('is drawn larger than it was laid out where there is room, and all of it in view where there is not', () => {
    heightAt = () => 200
    const view = shown()
    const drawn = screen.getByText('round')
    expect(scale(drawn)).toBeGreaterThan(1.5)
    expect(200 * scale(drawn)).toBeLessThanOrEqual(800)
    view.unmount()
    expect(disconnect).toHaveBeenCalled()

    heightAt = () => 1600
    shown()
    expect(scale(screen.getByText('round'))).toBeCloseTo(0.5)
  })

  it('only ever shrinks once it has been pressed, so nothing grows under a finger', () => {
    heightAt = () => 400
    shown()
    const drawn = screen.getByText('round')
    const before = scale(drawn)
    fireEvent.pointerDown(drawn)
    heightAt = () => 200
    act(() => refit())
    expect(scale(drawn)).toBe(before)
    heightAt = () => 1000
    act(() => refit())
    expect(scale(drawn)).toBeCloseTo(0.8)
    heightAt = () => 400
    act(() => { window.dispatchEvent(new Event('resize')) }) // a turned phone is laid out afresh
    expect(scale(drawn)).toBe(before)
  })

  const widest = (at: (width: number) => number) =>
    vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockImplementation(function (this: HTMLElement) { return at(parseFloat(this.style.width)) })
  const withFonts = (run: (arrives: () => void) => void) => {
    const fonts = new EventTarget()
    Object.defineProperty(document, 'fonts', { value: fonts, configurable: true })
    run(() => act(() => { fonts.dispatchEvent(new Event('loadingdone')) }))
    Reflect.deleteProperty(document, 'fonts')
  }

  it('is laid out at another width when a face or a picture arrives that changes only widths', () => withFonts(arrives => {
    heightAt = () => 400
    const view = shown(<img alt="a duck" />)
    const drawn = document.querySelector<HTMLElement>('[data-fit]')!
    const before = drawn.style.width
    expect(parseFloat(before)).toBeLessThan(700)
    widest(width => (width < 700 ? 1900 : 0)) // the words of the face that arrived need 700px
    act(() => refit())
    expect(drawn.style.width).toBe(before) // nothing an observer sees has changed
    arrives()
    expect(parseFloat(drawn.style.width)).toBeGreaterThanOrEqual(700)
    widest(() => 0)
    fireEvent.load(screen.getByAltText('a duck'))
    expect(drawn.style.width).toBe(before)
    view.unmount()
  }))

  it('does not slide under a finger when a late face makes it narrower, and moves only to stay in view', () => withFonts(arrives => {
    heightAt = () => 760
    widest(() => 800)
    const view = shown()
    const drawn = screen.getByText('round')
    const [at, before] = [drawn.style.transform, scale(drawn)]
    fireEvent.pointerDown(drawn)
    widest(() => 600)
    arrives()
    expect(drawn.style.transform).toBe(at)
    widest(() => 940)
    arrives()
    expect(scale(drawn)).toBe(before)
    expect(parseFloat(/translateX\((.*)px\)/.exec(drawn.style.transform)![1]!)).toBeCloseTo(1000 - 940 * before)
    view.unmount()
  }))

  it('is measured as it is laid out, not as it was drawn before', () => {
    heightAt = () => 740
    // Four on one line, the last 0.48px lower: drawn larger that rounds to a pixel, which would pass for a second line.
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
      const fitted = this.closest<HTMLElement>('[data-fit]')
      const drawnAt = Number(/ scale\((.*)\)/.exec(fitted?.style.transform ?? '')?.[1] ?? 1)
      const low = this.getAttribute('data-i') === '3' && parseFloat(fitted!.style.width) < 900
      return this.hasAttribute('data-i') ? new DOMRect(0, low ? 0.48 * drawnAt : 0, 100, 100) : new DOMRect(0, 0, 0, 0)
    })
    shown(<ul><li data-i="0" /><li data-i="1" /><li data-i="2" /><li data-i="3"><img alt="a duck" /></li></ul>)
    const drawn = document.querySelector<HTMLElement>('[data-fit]')!
    const before = drawn.style.width
    expect(scale(drawn)).toBeGreaterThan(1.05)
    fireEvent.load(screen.getByAltText('a duck'))
    expect(drawn.style.width).toBe(before)
  })

  // Rows of 100px things: three to a line in less than 450px, else all four.
  const tops = (wraps: (i: number, width: number) => number) =>
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
      const at = this.getAttribute('data-i')
      const width = parseFloat(this.closest<HTMLElement>('[data-fit]')?.style.width ?? '0')
      return at === null ? new DOMRect(0, 0, 0, 0) : new DOMRect(0, wraps(Number(at), width), 100, 100)
    })

  it('is not laid out so that one thing is left alone on a line', () => {
    heightAt = () => 760 // the narrowest would be drawn as large as any, and narrow is otherwise no worse
    tops((i, width) => (i === 3 && width < 900 ? 110 : 0))
    shown(<ul><li data-i="0" /><li data-i="1" /><li data-i="2" /><li data-i="3" /></ul>)
    const drawn = document.querySelector<HTMLElement>('[data-fit]')!
    expect(parseFloat(drawn.style.width)).toBeGreaterThanOrEqual(900)
  })

  it('leaves no picture of a sum alone on a line, whatever its plus is lined up with', () => {
    heightAt = () => 760
    tops((i, width) => (i === 9 ? 30 : i === 3 && width < 900 ? 110 : 0))
    shown(<div data-pictures><i data-i="0" /><i data-i="1" /><span data-sign data-i="9">+</span><i data-i="2" /><i data-i="3" /></div>)
    const drawn = document.querySelector<HTMLElement>('[data-fit]')!
    expect(parseFloat(drawn.style.width)).toBeGreaterThanOrEqual(900)
  })

  it('leaves no box of an arrangement alone on a line', () => {
    heightAt = () => 760
    tops((i, width) => (i === 2 && width < 900 ? 110 : 0))
    shown(<div><div data-place="open" data-i="0" /><div data-place="open" data-i="1" /><div data-place="open" data-i="2" /></div>)
    const drawn = document.querySelector<HTMLElement>('[data-fit]')!
    expect(parseFloat(drawn.style.width)).toBeGreaterThanOrEqual(900)
  })

  it('keeps a pattern on one line where that is not much smaller', () => {
    heightAt = width => (width < 700 ? 420 : 360)
    tops((i, width) => (i === 1 && width < 700 ? 110 : 0))
    shown(<div data-balanced><span data-line data-i="0" /><span data-line data-i="1" /></div>)
    const drawn = document.querySelector<HTMLElement>('[data-fit]')!
    expect(parseFloat(drawn.style.width)).toBeGreaterThanOrEqual(700)
  })

  it('is not laid out so narrow that a tile’s words run over its edge, and a hidden thing is no line of its own', () => {
    heightAt = () => 760
    tops(() => 0)
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(function (this: HTMLElement) { return this.tagName === 'BUTTON' ? 100 : 1000 })
    vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockImplementation(function (this: HTMLElement) {
      return this.tagName === 'BUTTON' && parseFloat(this.closest<HTMLElement>('[data-fit]')!.style.width) < 900 ? 140 : 0
    })
    shown(<div role="group"><button data-i="0">365</button><button data-i="1">12</button><i /></div>)
    const drawn = document.querySelector<HTMLElement>('[data-fit]')!
    expect(parseFloat(drawn.style.width)).toBeGreaterThanOrEqual(900)
  })

  it('is drawn as it is on a grown-up’s page', () => {
    heightAt = () => 1600
    render(<FitScreen>round</FitScreen>)
    expect(document.querySelector('[data-fit]')).toBeNull()
  })
})
