import { cleanup, render } from '@testing-library/react'
import { StrataQueryProvider } from 'strata-react'
import { Board } from '../../play/Board'
import { Addresses } from '../../play/pictures'
import { addresses } from '../../src/pictures'
import { describe, expect, it } from 'vitest'
import { expectOneFilledButton } from 'strata-react/testing'
import { http, HttpResponse } from 'msw'
import { roundFor } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Find it on the map (0.98.0): the round's regions are drawn as one picture and each is a button named for a screen
// reader (strata-react's Hotspots); tapping one is choosing the option with its id, so tries, feedback and the report
// are the tiles'. The name is never drawn on the map.

describe('Find the country', () => {
  it('lays out every region as a button, names none of them on the map, and tells a wrong tap what it was', async () => {
    const { user } = openApp('/?mode=find_country')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find England on the map.' })).toBeInTheDocument()
    const map = screen.getByRole('group', { name: 'Find England on the map.' })
    expect(within(map).getAllByRole('button').map(b => b.getAttribute('aria-label'))).toEqual(['Scotland', 'England', 'Wales', 'Northern Ireland'])
    expect(within(map).queryByText('England')).toBeNull() // the picture never prints a name
    expect(screen.getByRole('img', { name: 'Map of the United Kingdom', hidden: true })).toBeInTheDocument()
    expect(screen.queryByRole('grid', { name: 'Choices' })).toBeNull() // the map is the choices
    await user.click(within(map).getByRole('button', { name: 'Wales' }))
    expect(within(map).getByRole('button', { name: 'Wales, not this one' })).toBeDisabled()
  })

  it('marks the right region and offers Next once it is tapped', async () => {
    const { user } = openApp('/?mode=find_country')
    await screen.findByRole('heading', { level: 1, name: 'Find England on the map.' })
    const map = screen.getByRole('group', { name: 'Find England on the map.' })
    await user.click(within(map).getByRole('button', { name: 'England' }))
    expect(within(map).getByRole('button', { name: 'England, right' })).toBeDisabled()
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expectOneFilledButton()
  })

  it('shows the answer when the tries run out', async () => {
    server.use(http.get('*/api/round', () => HttpResponse.json({ ...roundFor('find_country'), tries: 1 })))
    const { user } = openApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Find England on the map.' })
    const map = screen.getByRole('group', { name: 'Find England on the map.' })
    await user.click(within(map).getByRole('button', { name: 'Scotland' }))
    expect(await within(map).findByRole('button', { name: 'England, this one' })).toBeDisabled()
  })
})

describe('A map strata-etch draws', () => {
  const round = roundFor('find_country')
  const named = { ...round, map: { ...round.map!, image: 'map:uk' } }

  it("shows Etch's picture under the regions", () => {
    render(
      <Addresses.Provider value={addresses({ url: '/etch/', pictures: {} })}>
        <Board round={named} onNext={() => {}} />
      </Addresses.Provider>,
      { wrapper: StrataQueryProvider },
    )
    expect(screen.getByRole('img', { name: 'Map of the United Kingdom', hidden: true })).toHaveAttribute('src', '/etch/api/v1/picture?name=map%3Auk&look=educational')
    expect(screen.getByRole('button', { name: 'Wales' })).toBeInTheDocument()
  })

  it('has no picture to ask for without a library', () => {
    expect(addresses(undefined).picture('map:uk')).toBeNull()
  })

  it('draws the regions itself where there is no library to ask', async () => {
    server.use(http.get('*/api/round', () => HttpResponse.json(named)))
    openApp('/')
    await screen.findByRole('button', { name: 'Wales' })
    expect(document.querySelector('polygon')).not.toBeNull()
  })
})

describe('Find the continent', () => {
  it('lays out the seven continents on a wide map', async () => {
    openApp('/?mode=find_continent')
    await screen.findByRole('heading', { level: 1, name: /^Find .* on the map\.$/ })
    const map = screen.getByRole('group', { name: /^Find .* on the map\.$/ })
    expect(within(map).getAllByRole('button')).toHaveLength(7)
  })
})

it('draws a coloured-in map above the names, never its name as text', () => {
  const round = { ...roundFor('find_country'), map: null, mechanic: 'select_one' as const, show: 'map:uk+highlight=irish+sea' }
  const { container } = render(
    <Addresses.Provider value={addresses({ url: '/etch/', pictures: {} })}>
      <Board round={round} onNext={() => {}} />
    </Addresses.Provider>,
    { wrapper: StrataQueryProvider },
  )
  expect(screen.getByRole('img', { name: 'Map with one place coloured in' })).toHaveAttribute('src', '/etch/api/v1/picture?name=map%3Auk%2Bhighlight%3Dirish%2Bsea&look=educational')
  expect(container.textContent).not.toContain('irish')
  cleanup()
  render(<Board round={round} onNext={() => {}} />, { wrapper: StrataQueryProvider })
  expect(screen.getByText('The map could not be shown.')).toBeInTheDocument()
  expect(document.body.textContent).not.toContain('irish')
})

describe('A north-up plan', () => {
  const places = [
    { label: 'school', picture: 'noto:school', x: 0.5, y: 0.5 },
    { label: 'church', picture: 'noto:church', x: 0.5, y: 0.17 },
  ]
  const plan = { title: 'A plan of a village', aspect: 1, image: '', compass: true, squares: null, places, regions: [] }

  it('draws the places and the compass over regions that are tapped', () => {
    const round = roundFor('find_country')
    render(<Board round={{ ...round, map: { ...round.map!, places, compass: true } }} onNext={() => {}} />, { wrapper: StrataQueryProvider })
    const drawn = screen.getByRole('group', { name: round.prompt })
    expect(within(drawn).getByRole('img', { name: 'Compass: north is up, east is right', hidden: true })).toBeInTheDocument()
    const church = within(drawn).getByRole('img', { name: 'church', hidden: true }).closest('span[style]')
    expect(church).toHaveStyle({ left: '50%', top: '17%' })
    expect(within(drawn).getAllByRole('button')).toHaveLength(4)
  })

  it('is read and not tapped, with a compass, and its answers are tiles', () => {
    render(<Board round={{ ...roundFor('find_country'), map: plan }} onNext={() => {}} />, { wrapper: StrataQueryProvider })
    const drawn = screen.getByRole('group', { name: 'A plan of a village' })
    expect(within(drawn).queryByRole('button')).toBeNull()
    expect(within(drawn).getByRole('img', { name: 'Compass: north is up, east is right' })).toBeInTheDocument()
    expect(screen.getByRole('grid', { name: 'Choices' })).toBeInTheDocument()
  })

  it('rules its squares, with letters along the bottom and numbers up the side', () => {
    const map = { ...plan, title: 'A plan in squares', compass: false, squares: { columns: 2, rows: 2 } }
    render(<Board round={{ ...roundFor('find_country'), map }} onNext={() => {}} />, { wrapper: StrataQueryProvider })
    const drawn = screen.getByRole('group', { name: 'A plan in squares' })
    const at = (text: string) => within(drawn).getByText(text).style
    expect(parseFloat(at('A').left)).toBeLessThan(parseFloat(at('B').left))
    expect(parseFloat(at('1').top)).toBeGreaterThan(parseFloat(at('2').top))
    expect(drawn.querySelectorAll('rect')).toHaveLength(4)
  })

  it('says where each thing is by counting squares, for who cannot see them', () => {
    const at = (x: number, y: number) => ({ x: x / 2.6, y: y / 2.6 })
    const map = { ...plan, title: 'A plan in squares', compass: false, squares: { columns: 2, rows: 2 }, places: [{ label: 'tree', picture: 'noto:deciduous-tree', ...at(2, 1.6) }, { label: 'house', picture: 'noto:house', ...at(1, 0.6) }] }
    render(<Board round={{ ...roundFor('find_country'), map }} onNext={() => {}} />, { wrapper: StrataQueryProvider })
    expect(screen.getByRole('img', { name: 'tree, 2 across, 1 up' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'house, 1 across, 2 up' })).toBeInTheDocument()
  })
})
