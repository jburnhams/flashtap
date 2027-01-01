import { describe, expect, it } from 'vitest'
import { circleOfDots, lineToCount, roundMadeBefore, countGroups, scatteredCount, wordToNumber } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, waitFor, within } from '../utils/render'

// Counting on to 100, in 2s, 5s and 10s, and number words (0.37.0): a run with a gap past 20, words on the tiles, groups
// counted in steps each in a box of its own, and a word read for its numeral.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Counting rounds', () => {
  it('asks for the number missing from a run across a ten', async () => {
    const { user } = openApp('/?mode=count_on')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which number is missing?' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(['70', '50', '60', '61'])
    await user.click(screen.getByRole('row', { name: /^60/ }))
    expect(within(screen.getByRole('row', { name: /^60/ })).getByText('Right')).toBeInTheDocument()
  })

  it('puts number words on the tiles, the -ty word beside the -teen', async () => {
    openApp('/?mode=number_words')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the word for 18.' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(expect.arrayContaining(['eighteen', 'eighty']))
  })

  it('draws each group of ten in a box of its own', async () => {
    server.use(countGroups)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many lions? Count in 10s.' })).toBeInTheDocument()
    const boxes = document.querySelectorAll('.rounded-surface.grid')
    expect([...boxes].map(b => b.children.length)).toEqual([10, 10, 10])
  })

  it('shows a number word to read, and numerals to pick from', async () => {
    server.use(wordToNumber)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which number is this word?' })).toBeInTheDocument()
    expect(screen.getByText('fourteen')).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toContain('40')
  })
})

describe('counting pictures laid out', () => {
  it('draws each picture where the round puts it', async () => {
    server.use(scatteredCount)
    openApp('/?mode=counting')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    await waitFor(() => expect(document.querySelectorAll('[data-arranged] > span')).toHaveLength(10))
  })

  it('draws each as large as the most there can be leave room for, and small ones made before as they were', async () => {
    const widths = () => [...document.querySelectorAll<HTMLElement>('[data-arranged] > span > span > span')].map(el => el.style.width)
    server.use(lineToCount)
    const view = openApp('/?mode=counting')
    await waitFor(() => expect(widths()).toEqual(Array(5).fill('16.8%')))
    view.unmount()
    server.use(roundMadeBefore)
    openApp('/?mode=counting')
    await waitFor(() => expect(widths()).toEqual(Array(3).fill('12.5%')))
  })

  it('draws plain dots as a dot arrangement', async () => {
    server.use(circleOfDots)
    openApp('/?mode=counting')
    expect(await screen.findByRole('img', { name: 'Some dots' })).toBeInTheDocument()
  })
})
