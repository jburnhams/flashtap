import { describe, expect, it } from 'vitest'
import { rounds } from '../../src/mocks/fixtures'
import { nextLongerRound, longOrShortRound, orderSizesRound, sortInTwoRound } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Put in order by length, Sort in two and the two held-out forms (0.64.0): the pieces and tiles are drawn lengths, so the
// pieces are told apart by their names (which say how long, for a screen reader) and the round is answered by moving them.

const piece = (name: string | RegExp) => screen.getByRole('button', { name })

describe('Length and sorting rounds', () => {
  it('puts drawn ribbons in order, longest first, and takes the right arrangement', async () => {
    server.use(orderSizesRound)
    const { user } = openApp('/') // 8 3 9 10, longest first
    await screen.findByRole('heading', { level: 1, name: rounds.order_sizes.prompt })
    for (const [n, where] of [[10, 'first'], [9, 'second'], [8, 'third'], [3, 'fourth']] as const) {
      await user.click(piece(new RegExp(`^a ribbon ${n} cubes long`)))
      await user.click(piece(new RegExp(`^Put a ribbon ${n} cubes long in ${where}`)))
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  })

  it('sorts drawn ribbons into the long ones and the short ones', async () => {
    server.use(sortInTwoRound)
    const { user } = openApp('/')
    await screen.findByRole('heading', { level: 1, name: rounds.sort_in_two.prompt })
    for (const [n, where] of [[2, 'short'], [4, 'short'], [7, 'long'], [9, 'long'], [10, 'long']] as const) {
      await user.click(piece(new RegExp(`^a ribbon ${n} cubes long`)))
      await user.click(piece(new RegExp(`^Put a ribbon ${n} cubes long in the ${where} ones`)))
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  })

  it.each([['next_longer', nextLongerRound], ['long_or_short', longOrShortRound]] as const)('%s shows a length and takes the right tile', async (mode, handler) => {
    server.use(handler)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: rounds[mode].prompt })).toBeInTheDocument()
    const right = rounds[mode].options.find(o => o.correct)!
    expect(within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')).toHaveLength(rounds[mode].options.length)
    await user.click(screen.getByRole('row', { name: new RegExp(`^${right.word}`) }))
    expect(within(screen.getByRole('row', { name: new RegExp(`^${right.word}`) })).getByText('Right')).toBeInTheDocument()
  })
})
