import { describe, expect, it } from 'vitest'
import { readClock } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Clock rounds (0.33.0): hear a time and tap the clock that shows it, each tile a strata-react ClockFace named with its
// time; and the other way, a clock to read, named only "A clock", with the times in words on the tiles.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Clock rounds', () => {
  it('draws a clock on every tile, each named with its time and not given away twice', async () => {
    const { user } = openApp('/?mode=clock_hours')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find one o’clock.' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
    for (const t of tiles()) expect(t.querySelector('svg [data-hand="minute"]')).not.toBeNull()
    // the clock itself is hidden: the tile's own name is the one a screen reader hears
    expect(screen.queryAllByRole('img', { name: /o’clock|past|to/ })).toEqual([])
    await user.click(screen.getByRole('row', { name: /^one o’clock/ }))
    expect(within(screen.getByRole('row', { name: /^one o’clock/ })).getByText('Right')).toBeInTheDocument()
  })

  it('shows a clock to read, named only "A clock", and the times in words on the tiles', async () => {
    server.use(readClock)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'What time does the clock say?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A clock' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toContain('one o’clock')
  })
})
