import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FitScreen } from '../../play/FitScreen'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the game screen in a window', () => {
  it('is scaled down where it is taller than the window, and left alone where it fits', () => {
    let refit = () => {}
    let height = 1000
    const disconnect = vi.fn()
    vi.stubGlobal('ResizeObserver', class {
      constructor(on: () => void) { refit = on }
      observe() {}
      disconnect = disconnect
    })
    vi.stubGlobal('innerHeight', 800)
    vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockImplementation(() => height)
    const view = render(<div style={{ paddingBottom: '40px' }}><FitScreen>round</FitScreen></div>)
    const drawn = screen.getByText('round')
    expect(drawn.style.transform).toBe('scale(0.76)')
    expect(parseFloat(drawn.style.marginBottom)).toBeCloseTo(-240)
    height = 500
    refit()
    expect(drawn.style.transform).toBe('')
    view.unmount()
    expect(disconnect).toHaveBeenCalled()
  })
})
