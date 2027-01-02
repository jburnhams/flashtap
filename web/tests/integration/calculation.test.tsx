import { describe, expect, it } from 'vitest'
import { http, HttpResponse } from 'msw'
import { addMissing, moreOrSame, roundFor } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// More and fewer, bonds, doubles, odd and even, adding and taking away (0.36.0): a More or fewer tile draws its group
// in a row, packed or spread out; Take away draws every one there was with those gone crossed out; More, fewer or the
// same puts each kind in a row of its own; and the sentences with a gap ask in their title.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Number rounds', () => {
  it('draws each More or fewer group as its pictures, one by one, and is answered by the group with fewer', async () => {
    const { user } = openApp('/?mode=more_fewer')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which has fewer?' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(3)
    // each picture drawn on its own, so a spread group's gaps are drawn and an emoji is never cut in half
    const drawn = tiles().map(t => [...t.querySelectorAll('svg image')].filter(i => i.getAttribute('href')?.endsWith('noto/rooster.svg')))
    expect(drawn.map(d => d.length).sort()).toEqual([4, 5, 7])
    // every group in one square, so a chicken is the same size in each tile and the biggest group fills its tile
    const boxes = new Set(tiles().map(t => t.querySelector('svg')!.getAttribute('viewBox')))
    expect([...boxes]).toEqual(['0 0 3 3'])
    await user.click(screen.getByRole('row', { name: /^4 chickens/ }))
    expect(within(screen.getByRole('row', { name: /^4 chickens/ })).getByText('Right')).toBeInTheDocument()
  })

  it('shows every one there was in Take away, those taken away crossed out', async () => {
    openApp('/?mode=take_away')
    expect(await screen.findByRole('heading', { level: 1, name: '4 − 3 = ?' })).toBeInTheDocument()
    expect(document.querySelectorAll('.opacity-40')).toHaveLength(3)
  })

  it('puts each kind of thing in a row of its own to compare', async () => {
    server.use(moreOrSame)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'More cows or more pigs?' })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /^the same/ })).toBeInTheDocument()
  })

  it('fills the empty places of a bond with its things once it is answered right, and not before', async () => {
    const drawn = (what: string) => document.querySelectorAll(`img[src*="${what}"]`).length
    const { user } = openApp('/?mode=bonds_5')
    expect(await screen.findByRole('heading', { level: 1, name: '3 and how many make 5?' })).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: /^3/ }))
    expect([drawn('hot-pepper'), drawn('white-circle')]).toEqual([3, 2])
    await user.click(screen.getByRole('row', { name: /^2/ }))
    expect([drawn('hot-pepper'), drawn('white-circle')]).toEqual([5, 0])
  })

  it.each([
    ['as many empty places as the answer are filled', 2, [5, 0]],
    ['a circle there for any other reason stays one', 1, [3, 1]],
  ] as const)('in a row a template writes, %s', async (_what, circles, after) => {
    const items = [...Array<string>(3).fill('noto:hot-pepper'), ...Array<string>(circles).fill('noto:white-circle')]
    server.use(http.get('*/api/round', () => HttpResponse.json({ ...roundFor('bonds_5'), show: '', display: { kind: 'picture_row', items } })))
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: /^2/ }))
    const drawn = (what: string) => document.querySelectorAll(`img[src*="${what}"]`).length
    expect([drawn('hot-pepper'), drawn('white-circle')]).toEqual(after)
  })

  it('splits what does not fit on one line evenly: four as two and two, nine as five and four', async () => {
    const lines = () => [...document.querySelectorAll('[data-halves] > [data-pictures]')].map(l => l.childElementCount)
    const ducks = (n: number) => Array<string>(n).fill('noto:duck')
    const shown = (display: object) => server.use(http.get('*/api/round', () => HttpResponse.json({ ...roundFor('bonds_5'), show: '', display })))
    shown({ kind: 'groups', groups: [ducks(2), ducks(2), ducks(2), []] }) // an empty group is a box too, with room in it
    const first = openApp('/')
    await screen.findByRole('heading', { level: 1 })
    expect(lines()).toEqual([2, 2])
    const empty = document.querySelector('[data-group="0"]')!
    expect([empty.childElementCount, empty.querySelectorAll('img').length]).toEqual([2, 0])
    first.unmount()
    shown({ kind: 'take_away', items: ducks(9).map((picture, i) => ({ picture, gone: i > 6 })) })
    openApp('/')
    await screen.findByRole('heading', { level: 1 })
    expect(lines()).toEqual([5, 4])
  })

  it('asks for the missing number in its title, with numbers to pick from', async () => {
    server.use(addMissing)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: '1 + ? = 3' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(['1', '2', '3', '4'])
  })
})
