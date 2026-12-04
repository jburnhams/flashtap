import { describe, expect, it } from 'vitest'
import { rounds } from '../../src/mocks/fixtures'
import { hopAlongRow, leftRight } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Position and direction (0.55.0): the pictures sit in one row, hidden from a screen reader as the answer is among
// them, and the same pictures are the tiles to tap.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Position and direction on a row', () => {
  it('asks which one is on a side of the row and takes a tap on the right picture', async () => {
    server.use(leftRight)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /^Which one is on the (left|right)/ })).toBeInTheDocument()
    expect(tiles().length).toBeGreaterThanOrEqual(2)
    const right = rounds.left_right.options.find(o => o.correct)!
    await user.click(screen.getByRole('row', { name: new RegExp(right.word) }))
    expect(within(screen.getByRole('row', { name: new RegExp(right.word) })).getByText('Right')).toBeInTheDocument()
  })

  it('shows a frog in the row and asks where it lands', async () => {
    server.use(hopAlongRow)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /^The frog makes \d hops? to the (left|right)/ })).toBeInTheDocument()
    expect(tiles().length).toBeGreaterThanOrEqual(2)
  })
})
