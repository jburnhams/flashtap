import { describe, expect, it } from 'vitest'
import { numberBond, rekenrekCount, tenFrameCount } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Counting pictures with structure (0.53.0): a ten frame, a rekenrek and a number bond, each drawn by strata-react as
// the big picture and named for a screen reader by what it is (never by how many it shows), with numerals to tap.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Counting pictures with structure', () => {
  it('draws counters on a ten frame, named only as a ten frame, and takes the right numeral', async () => {
    server.use(tenFrameCount)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many counters are on the frame?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Counters on a ten frame' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
    await user.click(screen.getByRole('row', { name: /^5\b/ }))
    expect(within(screen.getByRole('row', { name: /^5\b/ })).getByText('Right')).toBeInTheDocument()
  })

  it('draws beads on a rekenrek, named only as a rekenrek', async () => {
    server.use(rekenrekCount)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many beads have been slid along?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Beads on a rekenrek' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
  })

  it('draws a number bond with its empty part named as a part missing, never the answer', async () => {
    server.use(numberBond)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /What goes in the empty box to make/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A number bond with a part missing' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
  })

  it('puts the right number in the empty box of a number bond once it is found', async () => {
    server.use(numberBond)
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: /^1/ }))
    expect(await screen.findByRole('img', { name: 'Five, made of four and one' })).toBeInTheDocument()
  })
})
