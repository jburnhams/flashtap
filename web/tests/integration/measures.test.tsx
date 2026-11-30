import { describe, expect, it } from 'vitest'
import { howFull, howManyCubes, nameCoin, whichBalance } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Measures, money, 3-D shapes and turns (0.44.0): each picture drawn by strata-react on the tiles or as the big
// picture, named for a screen reader by what it is (never by its answer), and answered by a tap.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')
const choices = () => screen.getByRole('grid', { name: 'Choices' })

describe('Measures rounds', () => {
  it('draws the bars to size on the tiles and takes the tallest', async () => {
    const { user } = openApp('/?mode=longer')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which is the tallest?' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
    const lengths = [...choices().querySelectorAll('[data-length]')].map(g => Number(g.getAttribute('data-length')))
    expect(lengths).toEqual([8, 9, 6, 10])
    await user.click(tiles()[3])
    expect(within(tiles()[3]).getByText('Right')).toBeInTheDocument()
  })

  it('shows the balance as the big picture, named only as a balance', async () => {
    openApp('/?mode=heavier')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which is heavier?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A balance' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(2)
  })

  it('draws coins and notes on the tiles, hidden behind the names of the tiles', async () => {
    const { user } = openApp('/?mode=find_coin')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the 5p.' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
    expect(within(choices()).queryByRole('img')).not.toBeInTheDocument()
    expect(choices().querySelectorAll('svg')).toHaveLength(4)
    await user.click(screen.getByRole('row', { name: /^5p/ }))
    expect(within(screen.getByRole('row', { name: /^5p/ })).getByText('Right')).toBeInTheDocument()
  })

  it('turns an arrow and lays out where it may point', async () => {
    openApp('/?mode=turns')
    expect(await screen.findByRole('heading', { level: 1, name: 'The arrow makes a quarter turn anticlockwise. Where does it point now?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'An arrow and a turn' })).toBeInTheDocument()
  })

  it('names a coin from its drawing, the words on the tiles', async () => {
    server.use(nameCoin)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'What is this?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A coin or note' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(['£2', '£20', '5p', '£5'])
    await user.click(screen.getByRole('row', { name: /^5p/ }))
    expect(within(screen.getByRole('row', { name: /^5p/ })).getByText('Right')).toBeInTheDocument()
  })

  it('counts a row of cubes, the numbers on the tiles', async () => {
    server.use(howManyCubes)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many cubes long is the row?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Some cubes' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(['5', '6', '4', '3'])
  })

  it('finds the balance with the heavier side down', async () => {
    server.use(whichBalance)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'The melon is heavier than the cherries. Which balance shows it?' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(3)
    expect(choices().querySelectorAll('svg[role="img"]')).toHaveLength(3)
  })

  it('draws 3-D shapes on the tiles, a flat face among them', async () => {
    const { user } = openApp('/?mode=shapes_3d')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cuboid.' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
    await user.click(screen.getByRole('row', { name: /^a cuboid/ }))
    expect(within(screen.getByRole('row', { name: /^a cuboid/ })).getByText('Right')).toBeInTheDocument()
  })

  it('draws glasses of water on the tiles', async () => {
    openApp('/?mode=fuller')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which glass has the most water?' })).toBeInTheDocument()
    expect(choices().querySelectorAll('svg')).toHaveLength(4)
  })

  it('names how full a glass is', async () => {
    server.use(howFull)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'How full is the glass?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A glass of water' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toContain('a quarter full')
  })
})
