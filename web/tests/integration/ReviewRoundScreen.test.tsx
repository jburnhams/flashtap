import { describe, expect, it } from 'vitest'
import { openApp, screen } from '../utils/render'

describe('Review round, one exact round for the review kit', () => {
  it('draws the round the link names, with no nav', async () => {
    openApp('/review/round?mode=counting&seed=5&level=0')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  })

  it('asks for a kind and a seed when the link has none', async () => {
    openApp('/review/round')
    expect(await screen.findByText('Name a round')).toBeInTheDocument()
  })
})
