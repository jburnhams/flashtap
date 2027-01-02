import { describe, expect, it } from 'vitest'
import { http, HttpResponse } from 'msw'
import { FlatShape } from 'strata-react'
import { render } from '@testing-library/react'
import { rounds } from '../../src/mocks/fixtures'
import {
  blocksForNumberRound, blocksRound, jumpsRound, rulerRound, sameShapeRound, groupsOfTwoRound, arrayTilesRound, coinTilesRound, tableRound, thermometerRound, groupsOfRound, groupsSumRound, lineForNumberRound, numberLineRound, partsRound, pictogramCountRound,
  pictogramMostRound, pictogramReadRound, tallyCountRound, tallyForNumberRound, tensOnesRound,
  roundFor,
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
    ['a shape in another size', sameShapeRound, 'img', 'A shape with 4 equal sides and square corners', 'small square'],
  ] as const)('draws %s above the answers, named for what it is', async (_name, handler, role, label, right) => {
    server.use(handler)
    const { user } = openApp('/')
    expect(await screen.findByRole(role, { name: label })).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: new RegExp(`^${right}`) }))
    expect(within(screen.getByRole('row', { name: new RegExp(`^${right}`) })).getByText('Right')).toBeInTheDocument()
  })

  it('turns and stretches a shape, and says what is seen of it and not its name', async () => {
    const shape = { kind: 'shape', shape: 'rectangle', sides: 5, ratio: 2, size: 100, rotate: 30 } as const
    const plain = { ...shape, ratio: null, rotate: 0 }
    const six = { ...shape, shape: 'regular', sides: 6, ratio: null } as const
    const base = roundFor('number_line')
    server.use(http.get('*/api/round', () => HttpResponse.json({ ...base, drawing: six, options: base.options.slice(0, 2).map((o, i) => ({ ...o, drawing: i ? plain : shape })) })))
    openApp('/')
    expect(await screen.findByRole('img', { name: 'A shape with 6 equal sides' })).toBeInTheDocument()
    const [turned, still] = tiles().map(t => t.querySelector('svg')!)
    const drawnWith = (rest: object) => render(<FlatShape shape="rectangle" {...rest} />).container.querySelector('svg')!.innerHTML
    expect(turned!.innerHTML).toBe(drawnWith({ ratio: 2, rotate: 30 }))
    expect(still!.innerHTML).toBe(drawnWith({}))
    expect(new Set([drawnWith({}), drawnWith({ ratio: 2 }), drawnWith({ rotate: 30 })]).size).toBe(3)
  })

  it('draws the coins on every tile one size, whatever each has', async () => {
    server.use(coinTilesRound)
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Which makes 7p?' })
    const coins = tiles().flatMap(t => [...t.querySelectorAll('.min-w-8')])
    expect(coins).toHaveLength(6)
    expect(coins.every(c => c.classList.contains('w-[44%]'))).toBe(true)
  })

  it('draws a few things in boxed groups at a size of their own', async () => {
    server.use(groupsOfTwoRound)
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: 'How many groups are there?' })
    expect(document.querySelectorAll('.size-\\[3em\\]')).toHaveLength(8)
  })

  it('sizes a drawing by the others of its kind only', async () => {
    const round = roundFor('number_line')
    const drawn = [{ kind: 'coins', pence: [5] }, { kind: 'array', rows: 2, columns: 2 }, null] as const
    const options = round.options.slice(0, 3).map((o, i) => ({ ...o, drawing: drawn[i] as typeof o.drawing }))
    server.use(http.get('*/api/round', () => HttpResponse.json({ ...round, options })))
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: round.prompt })
    expect(tiles()[0]!.querySelector('.min-w-8')).toHaveClass('w-[70%]')
    expect(tiles()[1]!.querySelector<HTMLElement>('span[style*="width"]')).toHaveStyle({ width: '100%' })
  })

  it('draws the arrays on the tiles at one scale', async () => {
    server.use(arrayTilesRound)
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Which is a square?' })
    const widths = tiles().map(t => t.querySelector<HTMLElement>('span[style*="width"]')!.style.width).map(parseFloat)
    // Dots 14 apart: the widest, of four, fills its tile.
    expect(widths.map(Math.round)).toEqual([53, 100, 30])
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
