import { createElement } from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import { renderWithStrata } from 'strata-react/testing'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Board, Demonstrate, EXAMPLES, NEEDS_DEMO, ProvideVoice, STEP_MS } from '../../play'
import { rounds } from '../../src/mocks/fixtures'

const give = rounds.give
const board = (who: string) => render(createElement(Demonstrate.Provider, { value: who }, createElement(Board, { round: give, onNext: () => undefined })))

describe('Watch first', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })
  afterEach(() => {
    NEEDS_DEMO.clear()
    window.localStorage.clear()
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('shows none for a kind whose instructions are enough, which is every kind today', () => {
    expect(NEEDS_DEMO.size).toBe(0)
    board('fox')
    expect(screen.queryByRole('heading', { name: 'Watch first' })).not.toBeInTheDocument()
  })

  describe('for a kind that needs one', () => {
  beforeEach(() => { NEEDS_DEMO.add(give.mode) })

    it('plays an example once for a learner, then hands over', async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true })
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      const first = board('fox')
      expect(screen.getByRole('heading', { name: 'Watch first' })).toBeInTheDocument()
      // one step at a time: each sets the next one's timer once it has rendered
      for (let i = 0; i < 4; i++) await act(() => vi.advanceTimersByTimeAsync(STEP_MS))
      await user.click(screen.getByRole('button', { name: 'My turn' }))
      await waitFor(() => expect(screen.getByRole('heading', { name: give.prompt })).toBeInTheDocument())
      first.unmount()
      board('fox')
      expect(screen.queryByRole('heading', { name: 'Watch first' })).not.toBeInTheDocument()
    })

    it('keeps what was watched by kind, not by mechanic', async () => {
      const other = { ...give, mode: 'number_card' as typeof give.mode }
      NEEDS_DEMO.add(other.mode)
      const user = userEvent.setup()
      const first = board('fox')
      await user.click(screen.getByRole('button', { name: 'My turn' }))
      first.unmount()
      render(createElement(Demonstrate.Provider, { value: 'fox' }, createElement(Board, { round: other, onNext: () => undefined })))
      expect(screen.getByRole('heading', { name: 'Watch first' })).toBeInTheDocument()
    })

    it('shows none with no learner, or where the device cannot remember', () => {
      board('').unmount()
      expect(screen.queryByRole('heading', { name: 'Watch first' })).not.toBeInTheDocument()
      vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
      board('fox')
      expect(screen.queryByRole('heading', { name: 'Watch first' })).not.toBeInTheDocument()
    })

    it('waits for the clips list before saying anything', () => {
      renderWithStrata(createElement(ProvideVoice, { clips: undefined, ready: false, children: createElement(Demonstrate.Provider, { value: 'elk' }, createElement(Board, { round: give, onNext: () => undefined })) }))
      expect(screen.getByRole('heading', { name: 'Watch first' })).toBeInTheDocument()
    })

    it.each(Object.keys(EXAMPLES))('has an example for %s that goes on when storing fails', async mechanic => {
      vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('full') })
      const user = userEvent.setup()
      render(createElement(Demonstrate.Provider, { value: 'owl' }, createElement(Board, { round: { ...give, mechanic: mechanic as typeof give.mechanic }, onNext: () => undefined })))
      await user.click(screen.getByRole('button', { name: 'My turn' }))
      expect(screen.queryByRole('heading', { name: 'Watch first' })).not.toBeInTheDocument()
    })
  })
})
