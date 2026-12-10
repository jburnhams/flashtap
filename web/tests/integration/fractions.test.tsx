import { describe, expect, it } from 'vitest'
import { halfCount, nameHalf } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Halves and quarters (0.35.0): every tile a shape cut into parts by strata-react's FractionShape, named in words and
// not given away twice; the other way, a shape to name, called only "A shape"; and an amount to halve, counted.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Fraction rounds', () => {
  it('draws a shape cut into parts on every tile, and the tile is named with what it shows', async () => {
    const { user } = openApp('/?mode=halves')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the shape with half shaded.' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
    for (const t of tiles()) expect(t.querySelectorAll('svg path').length).toBeGreaterThan(1)
    // the drawing itself is hidden: the tile's own name is the one a screen reader hears
    expect(screen.queryAllByRole('img', { name: /cut into/ })).toEqual([])
    await user.click(screen.getByRole('row', { name: /^a circle cut in 2 equal parts, 1 shaded/ }))
    expect(within(screen.getByRole('row', { name: /^a circle cut in 2 equal parts/ })).getByText('Right')).toBeInTheDocument()
  })

  it('shows a shape to name, called only "A shape", with the fractions in words on the tiles', async () => {
    server.use(nameHalf)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'What part is shaded?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A shape' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toContain('one half')
    // an equal cut offers "unequal parts" as a wrong tile; no tile says "not halves"
    expect(screen.getByRole('row', { name: /^unequal parts/ })).toHaveTextContent('unequal parts')
    expect(screen.queryByText(/not halves/)).toBeNull()
  })

  it('draws each plate of a share on a round plate of its own', async () => {
    openApp('/?mode=fair_share')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which shares the 6 pigs fairly between 3 plates?' })).toBeInTheDocument()
    const fair = screen.getByRole('row', { name: /^2 on each/ })
    const plates = fair.querySelectorAll('.rounded-pill')
    // Each pig is an icon file (a picture name, not emoji text), two to a plate.
    expect(plates).toHaveLength(3)
    for (const plate of plates) {
      const srcs = [...plate.querySelectorAll('img')].map(img => img.getAttribute('src') ?? '')
      expect(srcs).toHaveLength(2)
      for (const src of srcs) expect(src).toMatch(/pictures\/noto\/pig\.svg$/)
    }
  })

  it('shows an amount to halve and numbers to pick from', async () => {
    server.use(halfCount)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /^Half of \d+ is how many\?$/ })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
  })
})
