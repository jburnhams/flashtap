import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { DrawingView, PicturedBalance } from '../../play/Board'

// A balance's pans hold catalogue pictures (`noto:elephant`): strata-react's Balance would print the name itself.

describe('A balance with named pictures', () => {
  it('draws each picture over its pan and prints no name', () => {
    const { container } = render(<PicturedBalance left="noto:elephant" right="noto:mouse-face" down="left" label="A balance" />)
    expect(container.textContent).not.toContain('noto:')
    expect(container.querySelectorAll('img')).toHaveLength(2)
    expect(container.querySelector('svg[role="img"]')).toHaveAttribute('aria-label', 'A balance')
  })

  it('leaves an emoji or a word to the balance as before', () => {
    const { container } = render(<PicturedBalance left="🐘" right="🐭" down="level" />)
    expect(container.textContent).toContain('🐘')
    expect(container.querySelectorAll('img')).toHaveLength(0)
  })
})

describe('A purse of coins', () => {
  it('draws each coin and names the whole drawing for a screen reader', () => {
    const { container, getByRole } = render(<DrawingView drawing={{ kind: 'coins', pence: [5, 2, 2, 1] }} label="Some coins" />)
    expect(getByRole('img', { name: 'Some coins' })).toBeInTheDocument()
    expect(container.querySelectorAll('svg')).toHaveLength(4)
  })

  it('has a name of its own when none is given', () => {
    const { getByRole } = render(<DrawingView drawing={{ kind: 'coins', pence: [10] }} />)
    expect(getByRole('img', { name: 'Some coins' })).toBeInTheDocument()
  })
})
