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

describe('Find the continent', () => {
  it('lays out the seven continents on a wide map', async () => {
    openApp('/?mode=find_continent')
    await screen.findByRole('heading', { level: 1, name: /^Find .* on the map\.$/ })
    const map = screen.getByRole('group', { name: /^Find .* on the map\.$/ })
    expect(within(map).getAllByRole('button')).toHaveLength(7)
  })
})
