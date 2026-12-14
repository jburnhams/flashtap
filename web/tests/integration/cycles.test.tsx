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
    for (const card of ['autumn', 'winter', 'spring']) {
      expect(screen.getByRole('button', { name: new RegExp(`^${card}, right`) })).toHaveTextContent('Right')
    }
    expect(screen.queryByText('Not yet')).toBeNull()
  })

  it('marks each slot, lets a wrong card be taken back, and takes the ring once it is right', async () => {
    const { user } = openApp('/?mode=seasons_ring') // summer, then autumn, winter, spring
    await screen.findByRole('heading', { level: 1, name: /Put the seasons in order/ })
    await put(user, 'winter')
    await put(user, 'autumn')
    await put(user, 'spring')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByRole('button', { name: /^winter, not yet/ })).toHaveTextContent('Not yet')
    expect(screen.getByRole('button', { name: /^autumn, not yet/ })).toHaveTextContent('Not yet')
    expect(screen.getByRole('button', { name: /^spring, right/ })).toHaveTextContent('Right')
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    // the two wrong cards go back to the pile and into the right slots, so the Check waits, then passes
    await user.click(screen.getByRole('button', { name: /^winter, not yet.*Take it back$/ }))
    await user.click(screen.getByRole('button', { name: /^autumn, not yet.*Take it back$/ }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
    await put(user, 'autumn')
    await put(user, 'winter')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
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
  it('draws a life as a ring with its first stage fixed and takes it once the stages are in order', async () => {
    const { user } = openApp('/?mode=life_ring') // egg, then chick, hen
    await screen.findByRole('heading', { level: 1, name: /^Put the life of a .* in order round the ring, starting with egg\.$/ })
    expect(screen.getByRole('img', { name: 'egg' })).toBeInTheDocument() // the fixed card at the top
    expect(screen.queryByRole('button', { name: /^egg$/ })).toBeNull() // and not in the pile
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
    await put(user, 'chick')
    await put(user, 'hen')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })
})
