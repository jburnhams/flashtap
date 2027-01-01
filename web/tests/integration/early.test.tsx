import { describe, expect, it } from 'vitest'
import { rounds } from '../../src/mocks/fixtures'
import {
  storyAnswerRound, storyHeardRound, storyFirstRound, storyWhoRound, storyTrueFalseRound, storyGapRound, storyOrdinalRound, storyCountRound, thSoundRound, sameThRound, countNoneRound, emptyPlateRound, fullPlateRound, emptyFrameRound, fiveAndRound, fiveFrameRound, sameNumberGroupRound, sameOrMoreRound, twoPartsRound, whichBondRound, whatNextRound, payExactlyRound, missingInPatternRound, coinsTotalRound, oppositeOfRound, oppositeHeardRound, matchNumberRound, whichGroupRound, howManyMoreRound, oddStartRound, ooSoundRound, sameStartRound, sameOoRound, frameForNumberRound, frameNeedsRound,
} from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// The early number kinds (0.58.0): zero, two parts, five and some more, and the same number laid out two ways. Each shows
// its question as the heading and every tile as a row, and a right tap is told it is right.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Early number rounds', () => {
  it.each([['an empty plate', emptyPlateRound, 0], ['five on a plate', fullPlateRound, 5]])('draws %s, and its number is right', async (_, handler, n) => {
    server.use(handler)
    const { user, container } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many are on the plate?' })).toBeInTheDocument()
    expect(container.querySelectorAll('.rounded-pill.aspect-square img')).toHaveLength(n)
    await user.click(screen.getByRole('row', { name: new RegExp(`^${n}\\b`) }))
    expect(within(screen.getByRole('row', { name: new RegExp(`^${n}\\b`) })).getByText('Right')).toBeInTheDocument()
  })

  it.each([
    ['how many, even none', countNoneRound, 'count_none'],
    ['two parts', twoPartsRound, 'two_parts'],
    ['five and some more', fiveAndRound, 'five_and'],
    ['same number', sameNumberGroupRound, 'same_number_group'],
    ['find the empty one', emptyFrameRound, 'empty_frame'],
    ['which bond', whichBondRound, 'which_bond'],
    ['which frame', fiveFrameRound, 'five_frame'],
    ['same, or more', sameOrMoreRound, 'same_or_more'],
    ['what comes next', whatNextRound, 'what_next'],
    ['pay exactly', payExactlyRound, 'pay_exactly'],
    ['missing in a pattern', missingInPatternRound, 'missing_in_pattern'],
    ['how much are the coins', coinsTotalRound, 'coins_total'],
    ['opposite of', oppositeOfRound, 'opposite_of'],
    ['opposite from the word', oppositeHeardRound, 'opposite_heard'],
    ['match the number', matchNumberRound, 'match_number'],
    ['which group', whichGroupRound, 'which_group'],
    ['how many more', howManyMoreRound, 'how_many_more'],
    ['frame for this number', frameForNumberRound, 'frame_for_number'],
    ['frame that needs more', frameNeedsRound, 'frame_needs'],
    ['odd one out by start', oddStartRound, 'odd_start'],
    ['long or short oo', ooSoundRound, 'oo_sound'],
    ['same start', sameStartRound, 'same_start'],
    ['same oo', sameOoRound, 'same_oo'],
    ['breathy or voiced th', thSoundRound, 'th_sound'],
    ['same th', sameThRound, 'same_th'],
    ['hear a story and answer', storyAnswerRound, 'story_answer'],
    ['heard in the story', storyHeardRound, 'story_heard'],
    ['which came first', storyFirstRound, 'story_first'],
    ['who did it', storyWhoRound, 'story_who'],
    ['true or false story', storyTrueFalseRound, 'story_truefalse'],
    ['fill the story gap', storyGapRound, 'story_gap'],
    ['second or third', storyOrdinalRound, 'story_ordinal'],
    ['how many in the story', storyCountRound, 'story_count'],
  ] as const)('%s asks its question and takes the right tile', async (_name, handler, mode) => {
    server.use(handler)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: rounds[mode].prompt })).toBeInTheDocument()
    expect(tiles()).toHaveLength(rounds[mode].options.length)
    const right = rounds[mode].options.find(o => o.correct)!
    // the shortest match: "2p" is also the start of "2p and 1p"
    const row = () => screen.getAllByRole('row', { name: new RegExp(`^${right.word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}${/\w$/.test(right.word) ? '\\b' : ''}`) }).sort((a, b) => a.textContent!.length - b.textContent!.length)[0]!
    await user.click(row())
    expect(within(row()).getByText('Right')).toBeInTheDocument()
  })
})
