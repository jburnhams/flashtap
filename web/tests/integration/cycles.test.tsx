import { describe, expect, it } from 'vitest'
import { expectOneFilledButton } from 'strata-react/testing'
import { openApp, screen } from '../utils/render'

// Seasons and life cycles (0.99.0): a ring round is judged as an ordinary sequence, but drawn as strata-react's
// `CycleWheel`: the first card is fixed at the top, a card is picked up and then put in a slot, and Check waits until
// every card is placed.

// Picks a card up and puts it in the first free slot: each free slot is a button "Put <card> in ...", in ring order.
const put = async (user: ReturnType<typeof openApp>['user'], card: string) => {
  await user.click(screen.getByRole('button', { name: new RegExp(`^${card}$`) }))
  await user.click(screen.getAllByRole('button', { name: new RegExp(`^Put ${card} in`) })[0])
}

describe('Seasons in a ring', () => {
  it('keeps Check greyed until every card is placed, then marks the ring and offers Next once it is right', async () => {
    const { user } = openApp('/?mode=seasons_ring')
    await screen.findByRole('heading', { level: 1, name: 'Put the seasons in order round the ring, starting with summer.' })
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
    expectOneFilledButton()
    await put(user, 'autumn')
    await put(user, 'winter')
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
    await put(user, 'spring')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Check' })).toBeNull()
  })

  it('says not yet for a card in the wrong slot and lets it be moved', async () => {
    const { user } = openApp('/?mode=seasons_ring')
    await screen.findByRole('heading', { level: 1, name: /Put the seasons in order/ })
    await put(user, 'winter')
    await put(user, 'autumn')
    await put(user, 'spring')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findAllByText(/Not yet/)).not.toHaveLength(0)
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
  })
})

describe('Taking a card back', () => {
  it('sends a placed card back to the pile, so Check stays greyed', async () => {
    const { user } = openApp('/?mode=seasons_ring')
    await screen.findByRole('heading', { level: 1, name: /Put the seasons in order/ })
    await put(user, 'autumn')
    await put(user, 'winter')
    await put(user, 'spring')
    expect(screen.getByRole('button', { name: 'Check' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: /^autumn, .*Take it back$/ }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
    expect(screen.getByRole('button', { name: /^autumn$/ })).toBeInTheDocument()
  })
})

describe('Life cycles', () => {
  it('draws a life as a ring with its first stage fixed', async () => {
    openApp('/?mode=life_ring')
    await screen.findByRole('heading', { level: 1, name: /^Put the life of a .* in order round the ring, starting with egg\.$/ })
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
  })
})
