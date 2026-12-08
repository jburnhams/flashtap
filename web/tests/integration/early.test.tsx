import { describe, expect, it } from 'vitest'
import { rounds } from '../../src/mocks/fixtures'
import {
  countNoneRound, emptyFrameRound, fiveAndRound, fiveFrameRound, sameNumberGroupRound, sameOrMoreRound, twoPartsRound, whichBondRound,
} from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// The early number kinds (0.58.0): zero, two parts, five and some more, and the same number laid out two ways. Each shows
// its question as the heading and every tile as a row, and a right tap is told it is right.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Early number rounds', () => {
  it.each([
    ['how many, even none', countNoneRound, 'count_none'],
    ['two parts', twoPartsRound, 'two_parts'],
    ['five and some more', fiveAndRound, 'five_and'],
    ['same number', sameNumberGroupRound, 'same_number_group'],
    ['find the empty one', emptyFrameRound, 'empty_frame'],
    ['which bond', whichBondRound, 'which_bond'],
    ['which frame', fiveFrameRound, 'five_frame'],
    ['same, or more', sameOrMoreRound, 'same_or_more'],
  ] as const)('%s asks its question and takes the right tile', async (_name, handler, mode) => {
    server.use(handler)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: rounds[mode].prompt })).toBeInTheDocument()
    expect(tiles()).toHaveLength(rounds[mode].options.length)
    const right = rounds[mode].options.find(o => o.correct)!
    const row = () => screen.getByRole('row', { name: new RegExp(`^${right.word.replace(/[+?]/g, '\\$&')}\\b`) })
    await user.click(row())
    expect(within(row()).getByText('Right')).toBeInTheDocument()
  })
})
