import { describe, expect, it } from 'vitest'
import { rounds } from '../../src/mocks/fixtures'
import {
  blocksForNumberRound, blocksRound, jumpsRound, rulerRound, sameShapeRound, tableRound, thermometerRound, groupsOfRound, groupsSumRound, lineForNumberRound, numberLineRound, partsRound, pictogramCountRound,
  pictogramMostRound, pictogramReadRound, tallyCountRound, tallyForNumberRound, tensOnesRound,
} from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Tallies, pictograms, tens and ones, number lines and equal groups (0.57.0): each drawn by strata-react as the big
// picture and named for a screen reader by what it is, never by what it shows (the answer); and, for the held-out
// forms, the tiles are drawings told apart by their place.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Pictures of how a number or a count is made', () => {
  it.each([
    ['tally', tallyCountRound, 'How many does the tally show?', 'Tally marks', 'tally_count'],
    ['pictogram', pictogramReadRound, /^How many \w+\?/, 'A pictogram', 'pictogram_read'],
    ['blocks', tensOnesRound, 'How many are there?', 'Blocks of tens and ones', 'tens_ones'],
    ['number line', numberLineRound, 'What number is the dot on?', 'A number line with a dot on it', 'number_line'],
    ['groups', groupsOfRound, 'How many dots are there in all?', 'Equal groups of dots', 'groups_of'],
  ] as const)('draws %s as the big picture, named for what it is, and takes the right numeral', async (_name, handler, heading, label, mode) => {
    server.use(handler)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: heading })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: label })).toBeInTheDocument()
    expect(tiles()).toHaveLength(rounds[mode].options.length)
    const right = rounds[mode].options.find(o => o.correct)!
    await user.click(screen.getByRole('row', { name: new RegExp(`^${right.word}\\b`) }))
    expect(within(screen.getByRole('row', { name: new RegExp(`^${right.word}\\b`) })).getByText('Right')).toBeInTheDocument()
  })

  // The pictures a template's own question is read from (0.172.0).
  it.each([
    ['jumps', jumpsRound, 'img', 'Jumps on a number line', '7'],
    ['a ruler', rulerRound, 'img', 'Something on a ruler', '6 cm'],
    ['a thermometer', thermometerRound, 'img', 'A thermometer', '20'],
    ['a block diagram', blocksRound, 'img', 'A block diagram', '6'],
    ['a table', tableRound, 'table', 'A table', '2'],
    ['a shape in parts', partsRound, 'img', 'A shape', '1'],
    ['a shape in another size', sameShapeRound, 'img', 'A shape', 'small square'],
  ] as const)('draws %s above the answers, named for what it is', async (_name, handler, role, label, right) => {
    server.use(handler)
    const { user } = openApp('/')
    expect(await screen.findByRole(role, { name: label })).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: new RegExp(`^${right}`) }))
    expect(within(screen.getByRole('row', { name: new RegExp(`^${right}`) })).getByText('Right')).toBeInTheDocument()
  })

  it('asks which row has the most and takes the name of the right row', async () => {
    server.use(pictogramMostRound)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /^Which has the (most|fewest)\?/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A pictogram' })).toBeInTheDocument()
    const right = rounds.pictogram_most.options.find(o => o.correct)!
    await user.click(screen.getByRole('row', { name: new RegExp(right.word) }))
    expect(within(screen.getByRole('row', { name: new RegExp(right.word) })).getByText('Right')).toBeInTheDocument()
  })

  it.each([
    ['blocks', blocksForNumberRound, /^Which blocks show \d+\?/, 'blocks_for_number'],
    ['a number line', lineForNumberRound, /^Which line has the dot on \d+\?/, 'line_for_number'],
    ['a tally', tallyForNumberRound, /^Which tally shows \d+\?/, 'tally_for_number'],
  ] as const)('shows %s as tiles told apart by their place, never by what they show', async (_name, handler, heading, mode) => {
    server.use(handler)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: heading })).toBeInTheDocument()
    expect(tiles()).toHaveLength(rounds[mode].options.length)
    const right = rounds[mode].options.find(o => o.correct)!
    await user.click(screen.getByRole('row', { name: new RegExp(right.word) }))
    expect(within(screen.getByRole('row', { name: new RegExp(right.word) })).getByText('Right')).toBeInTheDocument()
  })

  it('adds equal groups as a sum and takes the total', async () => {
    server.use(groupsSumRound)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /^What is \d( \+ \d+)+\?/ })).toBeInTheDocument()
    const right = rounds.groups_sum.options.find(o => o.correct)!
    await user.click(screen.getByRole('row', { name: new RegExp(`^${right.word}\\b`) }))
    expect(within(screen.getByRole('row', { name: new RegExp(`^${right.word}\\b`) })).getByText('Right')).toBeInTheDocument()
  })

  it('counts the pictures in a row of a pictogram', async () => {
    server.use(pictogramCountRound)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /^How many \w+ are there\?/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A pictogram' })).toBeInTheDocument()
  })
})
