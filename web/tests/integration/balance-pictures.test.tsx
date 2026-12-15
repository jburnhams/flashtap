import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { PicturedBalance } from '../../play/Board'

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
