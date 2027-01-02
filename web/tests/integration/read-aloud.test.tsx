import { afterEach, describe, expect, it } from 'vitest'
import { fireEvent } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { installFakeSpeech } from 'strata-react/testing'
import { matchingHeard, roundFor } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, waitFor, within } from '../utils/render'

// Tiles that are words a learner may not read yet (the days and months): their cues drawn under them, read aloud once
// in turn after the prompt with each lit as it is said, and said when a mouse comes over one (the owner, 2026-11-29).

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')
const lit = () => [...document.querySelectorAll('[data-reading]')].map(el => el.getAttribute('aria-label') ?? el.textContent)
const tile = (word: string) => screen.getByRole('row', { name: new RegExp(`^${word}(,|$)`) })

/** What the learner points with, as the browser tells it; returns what puts it back. */
function pointsWith(what: 'mouse' | 'finger') {
  const real = window.matchMedia
  window.matchMedia = query => ({ matches: query === '(hover: hover)' && what === 'mouse', media: query, addEventListener() {}, removeEventListener() {} }) as unknown as MediaQueryList
  return () => { window.matchMedia = real }
}

describe('Reading the tiles aloud', () => {
  let speech: ReturnType<typeof installFakeSpeech>
  afterEach(() => speech.uninstall())

  it('reads each tile in turn after the prompt, lit as it is said, and stops at the first tap', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    const { user } = openApp('/?mode=tomorrow')
    expect(await screen.findByRole('heading', { level: 1, name: 'Pretend today is Sunday. What day was yesterday?' })).toBeInTheDocument()
    const order = tiles().map(t => t.getAttribute('aria-label'))
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Pretend today is Sunday. What day was yesterday?'))
    expect(lit()).toEqual([])
    speech.finish()
    await waitFor(() => expect(lit()).toEqual([order[0]]))
    expect(speech.texts().at(-1)).toBe(order[0])
    speech.finish()
    await waitFor(() => expect(lit()).toEqual([order[1]]))
    await user.click(tile('Saturday'))
    expect(lit()).toEqual([])
    speech.finish()
    await new Promise(r => setTimeout(r, 400))
    expect(lit()).toEqual([])
    expect(speech.texts()).not.toContain(order[2])
  })

  it('says a tile when a mouse comes over it once the prompt is said, never a touch', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    openApp('/?mode=tomorrow')
    await screen.findByRole('heading', { level: 1, name: 'Pretend today is Sunday. What day was yesterday?' })
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Pretend today is Sunday. What day was yesterday?'))
    fireEvent.pointerEnter(tile('Friday'), { pointerType: 'mouse' })
    expect(speech.texts().at(-1)).toBe('Pretend today is Sunday. What day was yesterday?') // the prompt is not cut off
    speech.finish()
    await waitFor(() => expect(lit()).toHaveLength(1)) // the reading has begun
    fireEvent.pointerEnter(tile('Friday'), { pointerType: 'mouse' })
    expect(speech.texts().at(-1)).toBe('Friday')
    expect(lit()).toEqual([]) // hovering ended the reading
    fireEvent.pointerEnter(tile('Monday'), { pointerType: 'touch' })
    expect(speech.texts().at(-1)).toBe('Friday')
  })

  it('says what a column of a block diagram is called as a mouse comes over it, once the question is said', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    const drawing = { kind: 'blocks', axis: true, rows: [{ label: 'Dogs', value: 6, picture: 'noto:dog' }, { label: 'Fish', value: 2 }] }
    server.use(http.get('*/api/round', () => HttpResponse.json({ ...roundFor('number_line'), prompt: 'How many dogs?', say: 'How many dogs?', drawing, say_on_hover: true })))
    openApp('/')
    await waitFor(() => expect(speech.texts().at(-1)).toBe('How many dogs?'))
    const dogs = () => document.querySelector('[data-column="Dogs"]')!
    expect(dogs().querySelector('img')).toHaveAttribute('src', expect.stringContaining('dog'))
    const fish = document.querySelector('[data-column="Fish"]')!
    expect(fish).toHaveTextContent('Fish')
    expect(fish.querySelector('img')).toBeNull() // no picture of it yet: its name alone
    fireEvent.pointerEnter(dogs(), { pointerType: 'mouse' })
    expect(speech.texts().at(-1)).toBe('How many dogs?')
    speech.finish()
    await waitFor(() => {
      fireEvent.pointerEnter(dogs(), { pointerType: 'mouse' })
      expect(speech.texts().at(-1)).toBe('Dogs')
    })
  })

  it('says a tile from its speaker without choosing it, for a touch screen', async () => {
    const restore = pointsWith('finger')
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    const { user } = openApp('/?mode=tomorrow')
    await screen.findByRole('heading', { level: 1, name: 'Pretend today is Sunday. What day was yesterday?' })
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Pretend today is Sunday. What day was yesterday?'))
    speech.finish()
    await user.click(await screen.findByRole('button', { name: 'Hear Friday' }))
    expect(speech.texts().at(-1)).toBe('Friday')
    expect(tile('Friday')).toHaveAttribute('data-choice', 'open')
    restore()
  })

  it('has no speakers with a mouse, which hears a tile by coming over it', async () => {
    const restore = pointsWith('mouse')
    try {
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      const { user } = openApp('/?mode=tomorrow')
      await screen.findByRole('heading', { level: 1, name: 'Pretend today is Sunday. What day was yesterday?' })
      await waitFor(() => expect(speech.texts().at(-1)).toBe('Pretend today is Sunday. What day was yesterday?'))
      speech.finish()
      await waitFor(() => {
        fireEvent.pointerEnter(tile('Friday'), { pointerType: 'mouse' })
        expect(speech.texts().at(-1)).toBe('Friday')
      })
      expect(screen.queryByRole('button', { name: 'Hear Friday' })).not.toBeInTheDocument()
      await user.tab() // the keyboard, which has no speaker to press either, comes to the tiles and along them
      tile('Monday').focus()
      expect(speech.texts().at(-1)).toBe('Monday')
      expect(tile('Monday')).toHaveAttribute('data-choice', 'open')
    } finally {
      restore()
    }
  })

  it('draws a day’s number under it and a month’s season with its number and name', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    openApp('/?mode=tomorrow')
    await screen.findByRole('heading', { level: 1, name: 'Pretend today is Sunday. What day was yesterday?' })
    expect(tile('Saturday').querySelector('[data-caption]')).toHaveTextContent('6')
  })

  it('draws a month as its season with its number and name, and says the places and pieces on hover', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    openApp('/?mode=months')
    await screen.findByRole('heading', { level: 1, name: 'Put the months in order, starting with January.' })
    const january = screen.getByRole('button', { name: 'January' })
    expect(january.querySelector('img')?.getAttribute('src')).toMatch(/noto\/snowflake\.svg$/)
    expect(january.querySelector('[data-caption]')).toHaveTextContent('1 January')
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Put the months in order, starting with January.'))
    speech.finish()
    await waitFor(() => expect(lit()).toHaveLength(1))
    fireEvent.pointerEnter(screen.getByRole('button', { name: 'second' }).closest('[data-place]')!, { pointerType: 'mouse' })
    expect(speech.texts().at(-1)).toBe('second')
    expect(lit()).toEqual([])
    fireEvent.pointerEnter(january.closest('[data-piece]')!, { pointerType: 'mouse' })
    expect(speech.texts().at(-1)).toBe('January')
  })

  it('never reads a round whose tiles are not words to read', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    openApp('/?mode=matching')
    await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Find the cow.'))
    speech.finish()
    await new Promise(r => setTimeout(r, 400))
    expect(lit()).toEqual([])
    expect(speech.texts().at(-1)).toBe('Find the cow.')
    expect(document.querySelector('[data-caption]')).toBeNull()
  })

  it('reads a missing number’s run after the question, "missing" for the gap, and then keeps the gap lit', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    const { user } = openApp('/?mode=missing')
    await screen.findByRole('heading', { level: 1, name: 'Which number is missing?' })
    const part = (i: number) => document.querySelector(`[data-part="run:${i}"]`)
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Which number is missing?'))
    expect(document.querySelector('[data-target]')).toBeNull()
    for (const [i, said] of ['4', '5', 'missing', '7', '8'].entries()) {
      speech.finish() // the prompt, then each part before this one
      await waitFor(() => expect(part(i)).toHaveAttribute('data-reading'))
      expect(speech.texts().at(-1)).toBe(said)
    }
    speech.finish()
    await waitFor(() => expect(part(2)).toHaveAttribute('data-target'))
    expect(document.querySelector('[data-reading]')).toBeNull() // number tiles are not read
    await user.click(screen.getByRole('button', { name: '4, 5, missing, 7, 8' }))
    expect(speech.texts().at(-1)).toBe('4, 5, missing, 7, 8')
    await user.click(screen.getByRole('row', { name: /^6(,|$)/ }))
    expect(document.querySelector('[data-target]')).toBeNull() // answered: the gap is no longer pointed at
  })

  it('shows a first-sound picture’s word under it and reads the pictures out, never the letters', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    openApp('/?mode=sort_sounds')
    const heading = await screen.findByRole('heading', { level: 1, name: 'Put each picture with the letter it starts with.' })
    const pile = within(screen.getByRole('group', { name: 'Pictures to place' })).getAllByRole('button')
    const first = pile[0]!
    expect(first.querySelector('[data-caption]')).toHaveTextContent(first.getAttribute('aria-label')!)
    await waitFor(() => expect(speech.texts().at(-1)).toMatch(/^Put each picture/))
    speech.finish()
    await waitFor(() => expect(lit()).toHaveLength(1))
    expect(speech.texts().at(-1)).toBe(first.getAttribute('aria-label'))
    const letter = document.querySelector('[data-place]')!
    fireEvent.pointerEnter(letter, { pointerType: 'mouse' })
    expect(speech.texts().at(-1)).toBe(first.getAttribute('aria-label')) // a letter's name is not its sound: not said
    expect(heading).toBeInTheDocument()
  })

  it('hears a word the screen no longer shows: a speaker where the picture was, which says the word again when tapped', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    server.use(matchingHeard)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the picture.' })).toBeInTheDocument()
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Find the cow.'))
    speech.finish()
    await user.click(screen.getByRole('button', { name: /hear/i }))
    await waitFor(() => expect(speech.texts().at(-1)).toBe('Find the cow.'))
  })
})
