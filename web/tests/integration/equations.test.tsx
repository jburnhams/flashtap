import { describe, expect, it } from 'vitest'
import { rounds } from '../../src/mocks/fixtures'
import {
  gapFilledRound, makeBalanceRound, signRound, signWordsRound, sumGapRound, tenApartRound, tenMoreRound, whichTrueRound,
} from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Signs, equals, the missing number and ten more or less (0.58.0): plain text and numerals, so each shows its question
// as the heading, every tile as a row, and a right tap is told it is right.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Number sentence rounds', () => {
  it.each([
    ['sign', signRound, 'sign'],
    ['which is true', whichTrueRound, 'which_true'],
    ['missing in a sum', sumGapRound, 'sum_gap'],
    ['ten more or less', tenMoreRound, 'ten_more'],
    ['sign from words', signWordsRound, 'sign_words'],
    ['make it balance', makeBalanceRound, 'make_balance'],
    ['fill the gap', gapFilledRound, 'gap_filled'],
    ['ten apart', tenApartRound, 'ten_apart'],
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
