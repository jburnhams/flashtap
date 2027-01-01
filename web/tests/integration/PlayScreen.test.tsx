import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { answers, type AttemptIn, type Next } from '../../src/api'
import { modeLabel } from '../../src/screens/PlayScreen'
import { rounds } from '../../src/mocks/fixtures'
import { storyQuestionRound, attemptRefused, attemptUnreachable, decisionFor, handlers, learnersError, nextChoice, nextError, nextUnreachable, pickFails, quickLookGoes, ratingRefused, roundError, roundUnreachable, scoreError, scoreLoading, SESSION, sessionError, talkError, talkWritten, voiceLoading } from '../../src/mocks/handlers'
import { act, fireEvent, openApp, screen, waitFor, within } from '../utils/render'
import { mock, server } from '../utils/server'
import { cut, PROMPT_AT_MOST } from '../../play/Board'
import { expectOneFilledButton, installFakeSpeech } from 'strata-react/testing'
import { stopSpeaking } from 'strata-react'

/** The list of answers the server refused (the nav is a list too). */
const refusedList = () => screen.getByText(/^The server refused/).closest('div')?.querySelector('ul') as HTMLElement
const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')
// A tile is named by what it shows, then its mark once it has one ("duck, not this one").
const tile = (word: string) => new RegExp(`^${word}(,|$)`)

// What a test leaves half said is still being said in the next one, and a round's countdown waits for it: nothing
// ends speech in jsdom, and since strata-react 3.2.11 leaving a screen stops only what its own parts were saying.
afterEach(() => stopSpeaking())

describe('Play', () => {
  it('shows the round in the saved mode, with no names printed on the tiles', async () => {
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })).toBeInTheDocument()
    expect(tiles().map(t => t.getAttribute('aria-label'))).toEqual(['pig', 'cow', 'duck', 'lion'])
    // Each tile draws its picture name as the icon file (0.56.0), so the tiles show the file, not the emoji.
    expect(tiles().map(t => t.querySelector('img')?.getAttribute('src')?.split('/').slice(-2).join('/'))).toEqual(['noto/pig.svg', 'noto/cow.svg', 'noto/duck.svg', 'noto/lion.svg'])
    expect(screen.getByRole('combobox', { name: 'Kind of round' })).toHaveValue('mixed')
  })

  it('ignores taps for a moment after a wrong one, so a burst cannot run through the tiles', async () => {
    mock.settings = { ...mock.settings, settle_ms: 300 }
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: tile('duck') }))
    await user.click(screen.getByRole('row', { name: tile('cow') })) // inside the settle: not an answer
    expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument()
    // the light is red for the settle, so the press it did not take is answered, then green again
    const light = document.querySelector('[data-ready]') as HTMLElement
    expect(light).toHaveAttribute('data-ready', 'shut')
    expect(screen.getByRole('row', { name: tile('cow') })).not.toHaveAttribute('aria-disabled')
    await new Promise(r => setTimeout(r, 320))
    expect(light).toHaveAttribute('data-ready', 'open')
    await user.click(screen.getByRole('row', { name: tile('cow') }))
    expect(within(screen.getByRole('row', { name: tile('cow') })).getByText('Right')).toBeInTheDocument()
  })

  it('greys out a wrong tile and keeps playing, then marks the right one and offers Next', async () => {
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: tile('duck') }))
    const duck = screen.getByRole('row', { name: tile('duck') })
    expect(duck).toHaveAttribute('aria-disabled', 'true')
    expect(within(duck).getByText('Not this one')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument()
    // The finding's room is held while the round is played (hidden), so the tiles do not drop when it shows.
    expect(screen.getByText('That’s right.').closest('[data-hidden]')).not.toBeNull()

    await user.click(screen.getByRole('row', { name: tile('cow') }))
    expect(within(screen.getByRole('row', { name: tile('cow') })).getByText('Right')).toBeInTheDocument()
    expect(screen.getByText('That’s right.').closest('[data-hidden]')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument()
  })

  it('asks for a new round, not the one just played, after Next and a change of kind and back', async () => {
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await screen.findByRole('row', { name: tile('pig') })
    const asked = mock.roundRequests
    const kind = screen.getByRole('combobox', { name: 'Kind of round' })
    await user.selectOptions(kind, 'colours')
    await screen.findByRole('heading', { level: 1, name: 'Which one is yellow?' })
    await user.selectOptions(kind, 'mixed')
    await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })
    expect(mock.roundRequests).toBe(asked + 2)
  })

  it('shows where the answer was once the tries run out', async () => {
    mock.tries = 1
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: tile('lion') }))
    expect(within(screen.getByRole('row', { name: tile('cow') })).getByText('This one')).toBeInTheDocument()
    expect(screen.getByText('The answer is shown below.')).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: tile('pig') })) // the round is over: nothing changes
    expect(screen.queryByText('Not this one', { selector: '*' })).toBeInTheDocument()
    expect(within(screen.getByRole('row', { name: tile('pig') })).queryByText('Not this one')).not.toBeInTheDocument()
  })

  it('keeps the kind of round in the URL', async () => {
    const { user, router } = openApp('/')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Kind of round' }), 'counting')
    expect(router.state.location.search).toBe('?mode=counting')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(['5', '3', '9', '2'])
    await user.selectOptions(screen.getByRole('combobox', { name: 'Kind of round' }), 'mixed')
    expect(router.state.location.search).toBe('') // the saved mode needs no parameter
  })

  it('opens on a kind of round from a link', async () => {
    openApp('/?mode=letters')
    expect(await screen.findByRole('heading', { level: 1, name: 'What starts with the letter D?' })).toBeInTheDocument()
  })

  it('says the server could not answer', async () => {
    server.use(roundError)
    openApp('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('The server could not answer (503)')
  })

  it('fills the row with its tiles and pulses one at a time until the round is answered', async () => {
    const { user } = openApp('/')
    const grid = await screen.findByRole('grid', { name: 'Choices' })
    expect(grid.style.gridTemplateColumns).toContain('auto-fit')
    await vi.waitFor(() => expect(grid.querySelectorAll('[data-beckon]')).toHaveLength(1), { timeout: 2500 })
    await user.click(screen.getByRole('row', { name: tile('cow') }))
    expect(grid.querySelectorAll('[data-beckon]')).toHaveLength(0)
  })

  it('has one filled button at most', async () => {
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(screen.getAllByRole('button').filter(b => b.getAttribute('data-variant') === 'default')).toHaveLength(1)
  })

  describe('spoken aloud', () => {
    let speech: ReturnType<typeof installFakeSpeech>
    afterEach(() => speech.uninstall())

    it('says the prompt, each tap and the prompt again on request, in a UK English voice', async () => {
      speech = installFakeSpeech([{ lang: 'en-US', name: 'Samantha' }, { lang: 'en-GB', name: 'Daniel' }])
      const { user } = openApp('/')
      await user.click(await screen.findByRole('row', { name: tile('pig') }))
      await user.click(screen.getByRole('button', { name: 'Say again: Find the cow.' }))
      speech.finish() // the round's last move waits for what is being said, rather than cutting it off
      await user.click(screen.getByRole('row', { name: tile('cow') }))
      expect(speech.said.map(s => s.text)).toEqual(['Find the cow.', 'No, that\u2019s a pig. Try again.', 'Find the cow.', 'Yes! You found the cow.'])
      expect(speech.said[0]).toMatchObject({ lang: 'en-GB', voice: 'Daniel', rate: 0.9 })
    })

    it('keeps the board out of reach until the prompt has been said', async () => {
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      openApp('/')
      const grid = (await screen.findByRole('grid', { name: 'Choices' })).closest('[data-waiting]')
      expect(grid).toHaveAttribute('inert')
      speech.finish() // the prompt ends
      await waitFor(() => expect(grid).not.toHaveAttribute('inert'))
    })

    it('takes taps after a while even if the prompt never ends', async () => {
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      // the clock is the one true external here: only the wait for the prompt (`PROMPT_AT_MOST`) is shortened, every other timer runs as it does
      const real = globalThis.setTimeout
      const spy = vi.spyOn(globalThis, 'setTimeout').mockImplementation(((fn: () => void, ms?: number, ...args: unknown[]) => real(fn, ms === PROMPT_AT_MOST ? 10 : ms, ...args)) as typeof setTimeout)
      try {
        openApp('/')
        await screen.findByRole('grid', { name: 'Choices' })
        await waitFor(() => expect(screen.getByRole('grid', { name: 'Choices' }).closest('[inert]')).toBeNull())
      } finally {
        spy.mockRestore()
      }
    })

    it('says the answer to the last move only once what was being said has ended', async () => {
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      const { user } = openApp('/')
      await user.click(await screen.findByRole('button', { name: 'Say again: Find the cow.' }))
      await user.click(screen.getByRole('row', { name: tile('cow') }))
      // the prompt is still being said: the cheer is queued, not cutting it off or talking over it
      expect(speech.said.map(s => [s.text, s.cancelled])).toEqual([['Find the cow.', true], ['Find the cow.', false]])
      speech.finish()
      await waitFor(() => expect(speech.said.at(-1)?.text).toBe('Yes! You found the cow.'))
      expect(speech.said.filter(s => s.cancelled)).toHaveLength(1)
    })

    it('falls back to British English without a matching voice', async () => {
      speech = installFakeSpeech([{ lang: 'de-DE', name: 'Anna' }])
      openApp('/')
      await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })
      expect(speech.said[0]).toMatchObject({ text: 'Find the cow.', lang: 'en-GB', voice: null })
    })
  })
})

const piece = (name: string | RegExp) => screen.getByRole('button', { name })
const place = (name: string | RegExp) => screen.getByRole('button', { name })

describe('Play, the new kinds of round', () => {
  it('lists every kind, by name', async () => {
    // Each lesson skill has the three practice kinds (the new-example kind is held out).
    const lessonNames = Array.from({ length: 14 }, () => ['Which did the lesson say', 'True or false lesson', 'Fill the lesson gap']).flat()
    openApp('/')
    const kind = await screen.findByRole('combobox', { name: 'Kind of round' })
    expect(within(kind).getAllByRole('option').map(o => o.textContent)).toEqual([
      'Chosen for them', 'Same animal', 'Same colour', 'Same shape', 'Same letter', 'Same number', 'Matching', 'Colours', 'Shapes', 'Letters', 'Counting', 'Find the number', 'Match the number', 'Frames and numbers', 'How many more', 'Odd one out by start', 'Long or short oo', 'Read the er word', 'Breathy or voiced th', 'Hear a story and answer', 'Which came first', 'Who did it', 'True or false story', 'Fill the story gap', 'Fix the story', 'Which sentence said it', 'Second or third', 'How do they feel', 'Not in the story', 'What happens next', 'What did they do about it', 'Then and now', 'Find the country', 'Find the continent', 'Seasons in a ring', 'Life cycles', 'Make a tally', 'Make a pictogram', 'Steer the robot', 'Where does the robot end up', 'Make it match', 'Mix two paints', 'Will it float', 'Which sound is higher', 'Which sound is louder', 'Copy the rhythm', 'How many in the story', 'More in the story', 'Story in order', 'Where the story went', 'Cause and effect', 'Where things were', 'How many altogether', 'How many more', 'Missing number', 'Quick look', 'Listen', 'Give a number', 'Order', 'Capitals', 'Sort by sound', 'Sounds', 'Days in order', 'Missing day', 'Tomorrow', 'Months in order', 'Missing month', 'O’clock and half past', 'Quarter past and to', 'Five minutes', 'Set the clock: hours', 'Set the clock: quarters', 'Set the clock: five minutes', 'Digital clock', 'To the minute', 'Later', 'How long', 'Time facts', 'Parts of the day', 'The day in order', '24-hour clock', 'Roman numerals', 'Find the half', 'Find the quarter', 'Half of', 'A quarter of', 'Share fairly', 'More or fewer', 'Bonds to 5', 'Bonds to 10', 'Doubles', 'Odd or even', 'Add', 'Take away', 'Count on', 'Count in steps', 'Number words', 'Sound talk', 'Blend the sounds', 'Two bits', 'Which word', 'Last and middle sound', 'Beats', 'Change a sound', 'Capital sound', 'Double letters', 'Letter name', 'Next letter', 'Digraph sounds', 'Long vowel sounds', 'ar or ur sounds', 'ow and oi sounds', 'ear air ure sounds', 'Letters in a word', 'Two sounds, one letter', 'Rhyme', 'Count the sounds', 'Read the word', 'Tricky words', 'Longer and taller', 'Heavier', 'Full and empty', 'Find the coin', 'Worth more', '3-D shapes', 'Turns', 'Put in order by length', 'Sort in two', 'Ten frame: how many', 'Rekenrek: how many', 'Number bond: the missing part', 'Next to', 'Left and right', 'Hops along a row', 'Count the tally', 'Which has the most', 'Read the pictogram', 'Tens and ones', 'Number line', 'Groups of', 'Which sign', 'Which is true', 'Missing in a sum', 'Ten more, ten less', 'How many, even none', 'Two parts', 'Five and some more', 'Same number', 'What comes next', 'Pay exactly', 'Opposite of', 'Read a cluster word', 'Count the cluster sounds', 'Read a long word', 'Spell the word', 'Parts of a book', ...lessonNames, 'Mixed',
    ])
  })

  it('plays a saved held-out kind as Mixed, which the kind selector offers', async () => {
    server.use(http.get('*/api/settings', () => HttpResponse.json({ mode: 'robot_talk', choices: 4, tries: 0, next_after: 1, rate_every: 0 })))
    openApp('/')
    const kind = await screen.findByRole('combobox', { name: 'Kind of round' })
    expect(kind).toHaveValue('mixed')
  })

  it('shows a missing day’s run of names as a title, not a picture', async () => {
    openApp('/?mode=missing_day')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which day is missing?' })).toBeInTheDocument()
    // a button to hear it again, named as it is said
    const run = screen.getByRole('button', { name: 'missing, Monday, Tuesday, Wednesday' })
    expect(run).toHaveTextContent('?MondayTuesdayWednesday')
    expect(run).toHaveClass('type-title')
    expect(run).not.toHaveClass('type-picture')
  })

  it('asks for yesterday from a day it names, with the day names as tiles', async () => {
    const { user } = openApp('/?mode=tomorrow')
    expect(await screen.findByRole('heading', { level: 1, name: 'Pretend today is Sunday. What day was yesterday?' })).toBeInTheDocument()
    expect(tiles().map(t => t.getAttribute('aria-label')).sort()).toEqual(['Friday', 'Monday', 'Saturday', 'Sunday'])
    await user.click(screen.getByRole('row', { name: tile('Saturday') }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  })

  it('shows a first-steps picture big and takes the same one', async () => {
    const { user } = openApp('/?mode=same_picture')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the same one.' })).toBeInTheDocument()
    expect(tiles().map(t => t.getAttribute('aria-label'))).toEqual(['bee', 'duck', 'cat', 'chicken'])
    await user.click(screen.getByRole('row', { name: tile('bee') }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  })

  it('shows a run with a gap and takes the missing number', async () => {
    const { user } = openApp('/?mode=missing')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which number is missing?' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '4, 5, missing, 7, 8' })).toHaveClass('type-picture')
    await user.click(screen.getByRole('row', { name: tile('6') }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  })

  // A quick look counts down 3 seconds before every look (strata-react's Glimpse), so these wait in real time.
  const glimpse = () => document.querySelector('[data-glimpse]')?.getAttribute('data-glimpse')
  const gone = () => waitFor(() => expect(glimpse()).toBe('gone'), { timeout: 5000 })

  it('counts down 3 2 1, shows a quick look’s pictures for a moment, then hides them keeping the tiles', async () => {
    server.use(quickLookGoes)
    openApp('/?mode=quick_look')
    await waitFor(() => expect(glimpse()).toBe('counting'))
    expect(document.querySelector('[data-glimpse] [data-countdown]')).toHaveTextContent('3')
    // the board's ready light is a status too: the quick look's own is the one that is not it
    const said = () => screen.getAllByRole('status').find(x => !x.hasAttribute('data-ready'))
    expect(said()).toHaveTextContent('Get ready to look.')
    await gone()
    expect(said()).toHaveTextContent('The pictures have gone.')
    // The group is drawn as its icon files (0.56.0); the svg that holds them is hidden, its room kept.
    expect(document.querySelector('img[src$="noto/duck.svg"]')?.closest('.invisible')).not.toBeNull()
    expect(tiles()).toHaveLength(4)
  }, 10_000)

  it('shows a quick look again after a wrong tap, and once more on Look again, which then goes', async () => {
    server.use(quickLookGoes)
    const { user } = openApp('/?mode=quick_look')
    await waitFor(() => expect(glimpse()).toBe('counting'))
    await user.click(screen.getByRole('row', { name: tile('3') })) // before the pictures have shown: no answer taken
    expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument()
    await gone()
    await user.click(screen.getByRole('row', { name: tile('8') }))
    expect(glimpse()).toBe('counting') // the wrong tap brings them back, counted down
    await gone()
    await user.click(screen.getByRole('button', { name: 'Look again' })) // the round allows one
    expect(screen.queryByRole('button', { name: 'Look again' })).not.toBeInTheDocument()
    expect(glimpse()).toBe('counting')
    await gone()
    expect(screen.queryByRole('button', { name: 'Look again' })).not.toBeInTheDocument() // used
    await user.click(screen.getByRole('row', { name: tile('3') }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  }, 20_000)

  describe('spoken', () => {
    let speech: ReturnType<typeof installFakeSpeech>
    afterEach(() => speech.uninstall())

    it('says the Listen word aloud without printing it', async () => {
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      const { user } = openApp('/?mode=listen')
      expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the letter it starts with.' })).toBeInTheDocument()
      expect(screen.queryByText(/dog/)).not.toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: /^Say again: dog\./ }))
      expect(speech.said.map(s => s.text)).toEqual(['dog. Which letter does dog start with?', 'dog. Which letter does dog start with?'])
    })

    it('says how many were given when a basket is checked', async () => {
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      const { user } = openApp('/?mode=give')
      await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })
      for (let i = 0; i < 4; i++) {
        // One basket: a tap puts a duck straight in.
        await user.click(within(screen.getByRole('group', { name: 'Pictures to place' })).getAllByRole('button', { name: 'Put duck in the basket' })[0])
      }
      await user.click(screen.getByRole('button', { name: 'Check' }))
      expect(speech.said.at(-1)?.text).toBe('You put 4 in the basket. That’s too many. Try again.')
      speech.finish()
      // The mark is in the place's name too, not only drawn inside it.
      expect(place('the basket, not yet')).toHaveTextContent('Not yet')
      // Taking one out clears the mark; three is right.
      await user.click(within(screen.getByRole('group', { name: 'In the basket' })).getAllByRole('button', { name: 'Take duck out of the basket' })[0])
      expect(place('the basket')).not.toHaveTextContent('Not yet')
      await user.click(screen.getByRole('button', { name: 'Check' }))
      expect(speech.said.at(-1)?.text).toBe('Yes! There are 3 ducks in the basket.')
      expect(place('the basket, right')).toHaveTextContent('Right')
      expect(screen.queryByRole('button', { name: 'Check' })).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Next' })).toBeInTheDocument()
    })
  })

  it('cannot be checked until every number is placed in an order, a set number of answers', async () => {
    const { user } = openApp('/?mode=order') // 1 4 7 9
    await screen.findByRole('heading', { level: 1, name: 'Put the numbers in order, smallest first.' })
    const check = () => screen.getByRole('button', { name: 'Check' })
    expect(check()).toBeDisabled()
    for (const [n, where] of [['1', 'first'], ['4', 'second'], ['7', 'third']]) {
      await user.click(piece(n))
      await user.click(place(`Put ${n} in ${where}`))
      expect(check()).toBeDisabled()
    }
    await user.click(piece('9'))
    await user.click(place('Put 9 in fourth'))
    expect(check()).toBeEnabled()
  })

  it('has its Check ready from the start where how many to place is the challenge', async () => {
    openApp('/?mode=give')
    await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })
    expect(screen.getByRole('button', { name: 'Check' })).toBeEnabled()
  })

  it('marks the places that are right and the ones that are not yet, then takes the order', async () => {
    const { user } = openApp('/?mode=order') // 1 4 7 9
    await screen.findByRole('heading', { level: 1, name: 'Put the numbers in order, smallest first.' })
    const put = async (n: string, where: string | RegExp) => {
      await user.click(piece(n))
      await user.click(place(where instanceof RegExp ? where : `Put ${n} in ${where}`))
    }
    await put('1', 'first')
    await put('7', 'second')
    await put('4', 'third')
    await put('9', 'fourth')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(place('first, right')).toHaveTextContent('Right')
    expect(place('second, not yet')).toHaveTextContent('Not yet')
    expect(place('third, not yet')).toHaveTextContent('Not yet')
    expect(place('fourth, right')).toHaveTextContent('Right')
    // 7 on top of 4 sends 4 back to the pile, so the Check waits again until it is placed.
    await put('7', /^Put 7 in third.*in place of 4/)
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
    await put('4', /^Put 4 in second/)
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
    expect(screen.getAllByRole('button').filter(b => b.getAttribute('data-variant') === 'default')).toHaveLength(1)
  })

  it('puts a number on top of another in an order, sending that one back', async () => {
    const { user } = openApp('/?mode=order') // 1 4 7 9
    await screen.findByRole('heading', { level: 1, name: 'Put the numbers in order, smallest first.' })
    await user.click(piece('7'))
    await user.click(place('Put 7 in first'))
    await user.click(piece('1'))
    await user.click(place('Put 1 in first in place of 7'))
    expect(within(screen.getByRole('group', { name: 'In first' })).getByRole('button', { name: '1' })).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Pictures to place' })).getByRole('button', { name: '7' })).toBeInTheDocument()
  })

  it('shows the answer in place once the checks run out', async () => {
    mock.tries = 1
    const { user } = openApp('/?mode=capitals')
    await screen.findByRole('heading', { level: 1, name: 'Put each small letter on its capital.' })
    for (const [small, capital] of [['b', 'D'], ['d', 'B'], ['p', 'P'], ['e', 'E']]) {
      await user.click(piece(`small ${small}`))
      await user.click(place(`Put small ${small} in capital ${capital}`))
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByText('The answer is shown below.')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'In capital B' })).getByRole('button', { name: 'small b' })).toBeDisabled()
    expect(place('capital D')).not.toHaveTextContent('Not yet')
  })

  it('can check capitals with the spare letter left in the pile', async () => {
    const was = rounds.capitals
    rounds.capitals = { ...was, pieces: [...was.pieces, { id: 'small_q', picture: 'q', word: 'small q', caption: '' }] }
    try {
      const { user } = openApp('/?mode=capitals')
      await screen.findByRole('heading', { level: 1, name: 'Put each small letter on its capital.' })
      expect(screen.getByRole('button', { name: 'Check' })).toBeEnabled()
      for (const l of ['b', 'd', 'p', 'e']) {
        await user.click(piece(`small ${l}`))
        await user.click(place(`Put small ${l} in capital ${l.toUpperCase()}`))
      }
      await user.click(screen.getByRole('button', { name: 'Check' }))
      expect(screen.getByText('That’s right.')).toBeInTheDocument()
      expect(within(screen.getByRole('group', { name: 'Pictures to place' })).getByRole('button', { name: 'small q' })).toBeInTheDocument()
    } finally {
      rounds.capitals = was
    }
  })

  it('sorts pictures under the letters they start with', async () => {
    const { user } = openApp('/?mode=sort_sounds')
    await screen.findByRole('heading', { level: 1, name: 'Put each picture with the letter it starts with.' })
    for (const [word, letter] of [['bus', 'b'], ['bell', 'b'], ['dog', 'd'], ['duck', 'd']]) {
      await user.click(piece(word))
      await user.click(place(`Put ${word} in ${letter}`))
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  })
})

describe('Play records rounds for the learner playing', () => {
  it('cuts a tile id for the tap summary by whole characters, never through one', () => {
    const face = '\u{1f600}'
    expect(cut('duck')).toBe('duck')
    expect(cut('x'.repeat(255) + face + 'tail')).toBe('x'.repeat(255) + face) // 256 characters as the server counts
    expect(Array.from(cut(face.repeat(300)))).toHaveLength(256)
  })

  const FOX = 'a'.repeat(32)

  it('records nothing while nobody is chosen', async () => {
    const { user } = openApp('/')
    expect(await screen.findByRole('combobox', { name: 'Who is playing' })).toHaveValue('')
    expect(screen.getByRole('option', { name: 'Nobody (not recorded)' })).toBeInTheDocument()
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await screen.findByRole('row', { name: tile('pig') })
    expect(mock.attempts).toEqual([])
  })

  it('sends how the round was tapped: presses on the shut board, when it opened, each tile and what pressed', async () => {
    const speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    try {
      const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
      const board = (await screen.findByRole('grid', { name: 'Choices' })).closest('section') as HTMLElement
      // the board is shut while the prompt is said: each press on it is counted and answers nothing
      fireEvent.pointerDown(board, { pointerType: 'touch' })
      fireEvent.pointerDown(board, { pointerType: 'touch' })
      fireEvent.pointerDown(board, { pointerType: '' }) // a press that does not say what made it still counts
      expect(mock.attempts).toEqual([])
      // the ready light says the board is shut, and pulses for the press it could not take
      const light = board.querySelector('[data-ready]') as HTMLElement
      expect(light).toHaveTextContent('Wait')
      expect(light).toHaveAttribute('data-ready', 'shut')
      // the device's clock steps back while the round is up: no time in the summary may fall before 0
      const clock = vi.spyOn(Date, 'now').mockReturnValue(0)
      speech.finish()
      await waitFor(() => expect(board.querySelector('[data-waiting]')).toBeNull())
      clock.mockRestore()
      expect(light).toHaveTextContent('Go')
      expect(light).toHaveAttribute('data-ready', 'open')
      await user.click(screen.getByRole('row', { name: tile('duck') }))
      speech.finish()
      await user.click(screen.getByRole('row', { name: tile('cow') }))
      await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
      const { taps } = mock.attempts[0]
      expect(taps).toMatchObject({ shut: 3, pointer: 'mouse', taps: [{ tile: 'duck' }, { tile: 'cow' }] })
      expect(taps!.opened).toBe(0)
      expect(taps!.taps![0].at).toBeGreaterThanOrEqual(taps!.opened!)
    } finally {
      speech.uninstall()
    }
  })

  it('counts a tap before a quick look has shown as a press on a shut board, and opens once it has', async () => {
    server.use(quickLookGoes)
    const { user } = openApp(`/?mode=quick_look&learner=${FOX}`)
    await waitFor(() => expect(document.querySelector('[data-glimpse]')?.getAttribute('data-glimpse')).toBe('counting'))
    await user.click(screen.getByRole('row', { name: tile('3') })) // a guess at pictures not yet seen
    await waitFor(() => expect(document.querySelector('[data-glimpse]')?.getAttribute('data-glimpse')).toBe('gone'), { timeout: 5000 })
    await user.click(screen.getByRole('row', { name: tile('3') }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    const { taps } = mock.attempts[0]
    // no press ever landed on the board outside a tile: the kind of pointer is read on the way down to the tile
    expect(taps).toMatchObject({ shut: 1, pointer: 'mouse' })
    expect(taps!.taps).toHaveLength(1)
    expect(taps!.opened).toBeGreaterThan(1000) // after the 3-2-1, not when the prompt was said
    // a press after the report has gone changes nothing in it
    fireEvent.pointerDown(screen.getByRole('grid', { name: 'Choices' }), { pointerType: 'pen' })
    expect(mock.attempts[0].taps!.pointer).toBe('mouse')
  }, 10_000)

  it('sends the first answer, the tries and how the round ended, once', async () => {
    const { user, router } = openApp('/?mode=mixed')
    const who = await screen.findByRole('combobox', { name: 'Who is playing' })
    await screen.findByRole('option', { name: 'Fox' })
    await user.selectOptions(who, FOX)
    expect(router.state.location.search).toBe(`?mode=mixed&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('duck') }))
    expect(mock.attempts).toEqual([]) // still playing
    await user.click(screen.getByRole('row', { name: tile('cow') }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    const [a] = mock.attempts
    expect(a).toMatchObject({ learner_id: FOX, mode: 'matching', version: 1, content: rounds.matching.content, choices: 4, seed: 7, level: null, asked: 'mixed', first_answer: { option: 'duck' }, tries: 2, outcome: 'right' })
    expect(a.event_id).toMatch(/^[0-9a-f]{32}$/)
    expect(Date.parse(a.answered_at)).toBeGreaterThanOrEqual(Date.parse(a.presented_at))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await screen.findByRole('row', { name: tile('pig') })
    await user.click(screen.getByRole('row', { name: tile('cow') }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(2))
    expect(mock.attempts[1]).toMatchObject({ first_answer: { option: 'cow' }, tries: 1, outcome: 'right', session_id: a.session_id })
    expect(mock.attempts[1].event_id).not.toBe(a.event_id)
    await user.selectOptions(screen.getByRole('combobox', { name: 'Who is playing' }), '')
    expect(router.state.location.search).toBe('?mode=mixed')
  })

  it('hands the choice to the engine when a learner plays and the saved kind is Mixed', async () => {
    // Mixed draws from every kind, letters and sounds too; a new learner starts on the first steps only through the engine
    const { user } = openApp('/')
    const kind = await screen.findByRole('combobox', { name: 'Kind of round' })
    expect(kind).toHaveValue('mixed')
    await screen.findByRole('option', { name: 'Fox' })
    await user.selectOptions(screen.getByRole('combobox', { name: 'Who is playing' }), FOX)
    expect(kind).toHaveValue('next')
    await user.selectOptions(kind, 'mixed') // still there to pick by hand
    expect(kind).toHaveValue('mixed')
  })

  it('reports a round left half done, and a missed one', async () => {
    mock.tries = 1
    const { user } = openApp(`/?learner=${FOX}&mode=counting`)
    await user.click(await screen.findByRole('row', { name: tile('5') }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({ mode: 'counting', asked: 'counting', outcome: 'missed', tries: 1 })
    mock.tries = null
    await user.selectOptions(screen.getByRole('combobox', { name: 'Kind of round' }), 'matching')
    await user.click(await screen.findByRole('row', { name: tile('pig') }))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Kind of round' }), 'colours')
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(2))
    expect(mock.attempts[1]).toMatchObject({ mode: 'matching', first_answer: { option: 'pig' }, tries: 1, outcome: 'left' })
  })

  it('asks for a fresh round when who is playing changes, so a half-done round is not answered again', async () => {
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('duck') })) // wrong first answer
    const asked = mock.roundRequests
    const who = screen.getByRole('combobox', { name: 'Who is playing' })
    await user.selectOptions(who, '')
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({ first_answer: { option: 'duck' }, outcome: 'left' })
    await user.selectOptions(who, FOX)
    await vi.waitFor(() => expect(mock.roundRequests).toBe(asked + 2))
    await screen.findByRole('row', { name: tile('pig') })
  })

  it('sends a placing round’s arrangement at its first check', async () => {
    mock.tries = 1
    const { user } = openApp(`/?learner=${FOX}&mode=order`)
    for (const [n, where] of [['1', 'first'], ['9', 'second'], ['4', 'third'], ['7', 'fourth']]) {
      await user.click(await screen.findByRole('button', { name: n }))
      await user.click(screen.getByRole('button', { name: `Put ${n} in ${where}` }))
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({ mode: 'order', first_answer: { placement: { n1: 'first', n9: 'second', n4: 'third', n7: 'fourth' } }, tries: 1, outcome: 'missed' })
  })

  it('keeps an answer the server cannot take, says so for the grown-up, and sends it once the server is back', async () => {
    server.use(attemptUnreachable)
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(await screen.findByText(/^1\sanswer kept on this device\. The server could not be reached\./)).toBeInTheDocument()
    expect(mock.attempts).toEqual([])
    await user.click(screen.getByRole('button', { name: 'Next' })) // play goes on without it
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })).toBeInTheDocument()
    server.resetHandlers(...handlers)
    // Sent late, the answer still refreshes the learners' records, as one sent at once does.
    let reads = 0
    server.use(http.get('*/api/learners', () => { reads += 1 }))
    await user.click(screen.getByRole('button', { name: 'Send now' }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({ learner_id: FOX, first_answer: { option: 'cow' }, asked: 'mixed' })
    await vi.waitFor(() => expect(screen.queryByText(/kept on this device/)).not.toBeInTheDocument())
    await vi.waitFor(() => expect(reads).toBeGreaterThan(0))
  })

  it('lists an answer the server refused, with its reason, until dismissed', async () => {
    server.use(attemptRefused)
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(await screen.findByText('The server refused 1 answer; it will not be sent.')).toBeInTheDocument()
    expect(within(refusedList()).getByRole('listitem')).toHaveTextContent('Fox, Matching: counting was made from words@1; the packs are now words@2')
    await user.click(screen.getByRole('button', { name: 'Dismiss' }))
    expect(screen.queryByText(/The server refused/)).not.toBeInTheDocument()
  })

  it('keeps rounds from the server, plays one when the server cannot be reached, and sends its answer later', async () => {
    const { user } = openApp(`/?learner=${FOX}&mode=counting`)
    await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })
    await vi.waitFor(() => expect(mock.keptRequests).toEqual([8])) // one request keeps eight
    expect(screen.queryByText(/kept on this device/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: tile('3') }))
    server.use(roundUnreachable, attemptUnreachable)
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText('The server can’t be reached, so this round is one kept on this device. Answers are sent when it is back.')).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: tile('3') }))
    expect(await screen.findByText(/^1\sanswer kept on this device/)).toBeInTheDocument()
    server.resetHandlers(...handlers)
    await user.click(screen.getByRole('button', { name: 'Send now' }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(2))
    expect(mock.attempts.map(a => [a.seed, a.asked])).toEqual([[5, 'counting'], [9000, 'counting']]) // judged by the server like any other
  })

  it('shows a refusal for a round, rather than a kept one: the server answered', async () => {
    const { user } = openApp('/?mode=counting')
    await user.click(await screen.findByRole('row', { name: tile('3') }))
    await vi.waitFor(() => expect(mock.keptRequests).toEqual([8]))
    server.use(http.get('*/api/round', () => HttpResponse.json({ detail: 'counting is at version 2; version 1 is not kept' }, { status: 400 })))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('version 1 is not kept')
  })

  it('says when no round is kept and the server cannot be reached', async () => {
    server.use(roundUnreachable)
    openApp('/')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })

  it('lets the child play when the learners cannot be loaded', async () => {
    server.use(learnersError)
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    expect(await screen.findByText('The learners could not be loaded, so these rounds are not recorded.')).toBeInTheDocument()
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(mock.attempts).toEqual([])
  })
})

describe('Play, chosen for them', () => {
  const FOX = 'a'.repeat(32)

  it('goes on one round, not two, when the reply to an answer never comes and Next is pressed again', async () => {
    let land = () => {}
    const landed = new Promise<void>(resolve => { land = resolve })
    server.use(http.post('*/api/attempts', async () => {
      await landed
      return HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })
    }))
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('3') }))
    try {
      await user.click(screen.getByRole('button', { name: 'Next' }))
      await user.click(screen.getByRole('button', { name: 'Next' }))
      expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' }, { timeout: 4000 })).toBeInTheDocument()
      expect(mock.nextRequests).toEqual([0, 1])
    } finally {
      land() // the teardown waits for the queue to empty
    }
  })

  it('shows the round the server held without asking for one, and starts afresh after it when its session is old', async () => {
    let starts = 0
    server.use(http.post('*/api/v1/sessions', () => {
      const resume = starts++ === 0 ? { seq: 1, next: decisionFor(1), last: true } : null
      return HttpResponse.json({ id: resume ? SESSION : 'b'.repeat(32), learner_id: FOX, policy: 'utility@4', config: {}, started_at: '2026-11-23T09:00:00Z', resume }, { status: 201 })
    }))
    mock.plan = ['counting', 'matching', 'end']
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(mock.nextRequests).not.toContain(1)
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(starts).toBe(2))
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    expect(mock.nextSessions.at(-1)).toBe('b'.repeat(32))
  })

  it('does not show an answered round again while its answer is still on the way', async () => {
    let land = () => {}
    const landed = new Promise<void>(resolve => { land = resolve })
    let answered = false
    let starts = 0
    server.use(
      http.post('*/api/attempts', async () => {
        await landed
        answered = true
        return HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })
      }),
      http.post('*/api/v1/sessions', () => {
        starts++
        const resume = answered ? null : { seq: 1, next: decisionFor(1), last: true }
        return HttpResponse.json({ id: resume ? SESSION : 'b'.repeat(32), learner_id: FOX, policy: 'utility@4', config: {}, started_at: '2026-11-23T09:00:00Z', resume }, { status: 201 })
      }),
    )
    mock.plan = ['counting', 'matching', 'end']
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    try {
      await user.click(screen.getByRole('button', { name: 'Next' }))
      await waitFor(() => expect(starts).toBe(2), { timeout: 8000 })
      expect(screen.queryByRole('row', { name: tile('cow') })).not.toBeInTheDocument()
    } finally {
      land()
    }
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' }, { timeout: 4000 })).toBeInTheDocument()
    expect(starts).toBe(3)
  }, 20_000)

  it('waits only so long for that answer, then plays on without showing the answered round', async () => {
    let land = () => {}
    const landed = new Promise<void>(resolve => { land = resolve })
    server.use(
      http.post('*/api/attempts', async () => {
        await landed
        return HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })
      }),
      http.post('*/api/v1/sessions', () => HttpResponse.json({ id: SESSION, learner_id: FOX, policy: 'utility@4', config: {}, started_at: '2026-11-23T09:00:00Z', resume: { seq: 1, next: decisionFor(1), last: true } }, { status: 201 })),
    )
    mock.plan = ['counting', 'matching', 'end']
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    try {
      await user.click(screen.getByRole('button', { name: 'Next' }))
      expect(await screen.findByText(/this round is one kept on this device/, {}, { timeout: 10_000 })).toBeInTheDocument()
    } finally {
      land()
    }
  }, 20_000)

  it('plays on the same way when the unanswered round has no kind to keep, as a template round has none', async () => {
    let land = () => {}
    const landed = new Promise<void>(resolve => { land = resolve })
    let starts = 0
    server.use(
      http.post('*/api/attempts', async () => {
        await landed
        return HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })
      }),
      http.post('*/api/v1/sessions', () => {
        const next = starts++ === 0 ? decisionFor(1) : { ...decisionFor(1), round: null }
        return HttpResponse.json({ id: SESSION, learner_id: FOX, policy: 'utility@4', config: {}, started_at: '2026-11-23T09:00:00Z', resume: { seq: 1, next, last: true } }, { status: 201 })
      }),
    )
    mock.plan = ['counting', 'matching', 'end']
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    try {
      await user.click(screen.getByRole('button', { name: 'Next' }))
      expect(await screen.findByText('No rounds kept on this device', {}, { timeout: 10_000 })).toBeInTheDocument()
    } finally {
      land()
    }
  }, 20_000)

  // What a reload finds on the device: the answer still queued, and which decision it was for. Nothing in memory.
  const leftBehind = (event: string) => {
    localStorage.setItem('flashtap-answered', JSON.stringify([[decisionFor(1).id, event]]))
    void answers.add({ method: 'POST', path: '/api/attempts', json: { event_id: event }, id: event })
  }
  const held = (next: Next) => HttpResponse.json({ id: SESSION, learner_id: FOX, policy: 'utility@4', config: {}, started_at: '2026-11-23T09:00:00Z', resume: { seq: 1, next, last: true } }, { status: 201 })

  it('still knows the round is answered after a reload, and asks nothing of the old session while its answer is unsent', async () => {
    let taking = false
    let starts = 0
    mock.plan = ['counting', 'matching', 'end']
    server.use(
      http.post('*/api/attempts', () => taking
        ? HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })
        : HttpResponse.json({ detail: 'busy' }, { status: 503 })),
      http.post('*/api/v1/sessions', () => {
        starts++
        // A template round keeps no kind, so there is no kept round to play: the retry button shows.
        if (!taking) return held({ ...decisionFor(1), round: null })
        return HttpResponse.json({ id: 'b'.repeat(32), learner_id: FOX, policy: 'utility@4', config: {}, started_at: '2026-11-23T09:00:00Z', resume: null }, { status: 201 })
      }),
    )
    leftBehind('e1')
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    const retry = await screen.findByRole('button', { name: 'Try the server again' }, { timeout: 10_000 })
    const before = starts
    await user.click(retry)
    await waitFor(() => expect(retry).toBeEnabled(), { timeout: 8000 })
    expect(starts).toBe(before)
    expect(mock.nextRequests).toEqual([])

    taking = true
    await user.click(retry)
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' }, { timeout: 10_000 })).toBeInTheDocument()
  }, 30_000)

  it('is not held up by another write that is still waiting once the answer itself is sent', async () => {
    mock.plan = ['counting', 'matching', 'end']
    server.use(
      http.post('*/api/attempts', () => HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })),
      http.post('*/api/attempts/:event/rating', () => HttpResponse.json({ detail: 'busy' }, { status: 503 })),
      http.post('*/api/v1/sessions', () => held(decisionFor(1))),
    )
    leftBehind('e2')
    void answers.add({ method: 'POST', path: '/api/attempts/e0/rating', json: {}, id: 'f0' })
    openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('row', { name: tile('cow') }, { timeout: 10_000 })).toBeInTheDocument()
    expect(screen.queryByText(/this round is one kept on this device/)).not.toBeInTheDocument()
  }, 20_000)

  it('shows the round again when the server refused its answer', async () => {
    mock.plan = ['counting', 'matching', 'end']
    server.use(
      http.post('*/api/attempts', () => HttpResponse.json({ detail: 'no' }, { status: 422 })),
      http.post('*/api/attempts/:event/rating', () => HttpResponse.json({ detail: 'busy' }, { status: 503 })),
      http.post('*/api/v1/sessions', () => held(decisionFor(1))),
    )
    leftBehind('e3')
    void answers.add({ method: 'POST', path: '/api/attempts/e0/rating', json: {}, id: 'f1' })
    openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('row', { name: tile('cow') }, { timeout: 10_000 })).toBeInTheDocument()
  }, 20_000)

  it.each(['null', 'not a list', '{}', '[1, ["a"]]', JSON.stringify([[decisionFor(0).id, null]])])('plays on past a stored list that reads %s', async stored => {
    localStorage.setItem('flashtap-answered', stored)
    mock.plan = ['matching', 'counting', 'end']
    // An unrelated write waits, so a stored entry wrongly read as this round's answer would hold Play back.
    server.use(http.post('*/api/attempts/:event/rating', () => HttpResponse.json({ detail: 'busy' }, { status: 503 })), http.post('*/api/v1/sessions', () => held(decisionFor(0))))
    void answers.add({ method: 'POST', path: '/api/attempts/e0/rating', json: {}, id: 'f2' })
    openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('row', { name: tile('cow') })).toBeInTheDocument()
  })

  it('remembers what was answered for as long as the page, when the device will not store it', async () => {
    const set = Storage.prototype.setItem
    const full = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(function (this: Storage, key: string, value: string) {
      if (key === 'flashtap-answered') throw new DOMException('full', 'QuotaExceededError')
      set.call(this, key, value)
    })
    mock.plan = ['matching', 'counting', 'end']
    server.use(
      http.post('*/api/attempts', () => HttpResponse.json({ detail: 'busy' }, { status: 503 })),
      http.post('*/api/v1/sessions', () => held(decisionFor(0))),
    )
    try {
      const first = openApp(`/?mode=next&learner=${FOX}`)
      await first.user.click(await screen.findByRole('row', { name: tile('cow') }))
      first.unmount()
      openApp(`/?mode=next&learner=${FOX}`)
      expect(await screen.findByText(/kept on this device/, {}, { timeout: 10_000 })).toBeInTheDocument()
    } finally {
      full.mockRestore()
    }
  }, 20_000)

  it('asks who is playing before choosing for them', async () => {
    openApp('/?mode=next')
    expect(await screen.findByText('Choose who is playing')).toBeInTheDocument()
    expect(mock.nextRequests).toEqual([])
  })

  it('plays the rounds the engine chooses, says why, and records each against its decision', async () => {
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    expect(screen.getByText('Why this round: Practising: Count a set of things.')).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Kind of round' })).toHaveValue('next')
    await user.click(screen.getByRole('row', { name: tile('3') }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({ learner_id: FOX, session_id: SESSION, decision_id: 'd0'.padEnd(32, '0'), mode: 'counting', seed: 5, level: 1, asked: 'next', first_answer: { option: 'n3' }, tries: 1, outcome: 'right' })
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
    expect(mock.nextRequests).toEqual([0, 1])
  })

  it('offers a break: keep playing asks for the next decision, stopping ends here', async () => {
    mock.plan = ['break', 'matching']
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('heading', { name: 'Time for a break?' })).toBeInTheDocument()
    expect(screen.getAllByRole('button').filter(b => b.getAttribute('data-variant') === 'default').map(b => b.textContent)).toEqual(['Keep playing'])
    await user.click(screen.getByRole('button', { name: 'Keep playing' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })).toBeInTheDocument()

    mock.plan = ['break']
    mock.nextRequests = []
    const again = openApp(`/?mode=next&learner=${FOX}`)
    await again.user.click(await screen.findByRole('button', { name: 'Stop for now' }))
    expect(await screen.findByRole('heading', { name: /^Played 0\srounds$/ })).toBeInTheDocument()
    expect(mock.nextRequests).toEqual([0])
  })

  it('ends when the engine says the session is over, with a way to see what was shown', async () => {
    mock.plan = ['matching', 'end']
    const { user, router } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('heading', { name: /^Played 1\sround$/ })).toBeInTheDocument()
    expect(screen.getByText(/A session is 1 round at most\. The next session picks up/)).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'See what Fox has shown' }))
    expect(router.state.location.pathname).toBe(`/learners/${FOX}`)
  })

  it('plays a transfer kind the engine chose, showing the card to count out', async () => {
    mock.plan = ['number_card', 'end']
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('heading', { level: 1, name: 'Put this many in the basket.' })).toBeInTheDocument()
    expect(screen.getByText(rounds.number_card.show, { selector: 'div' })).toBeInTheDocument() // the card, not the score's 3
    expect(screen.getByRole('combobox', { name: 'Kind of round' })).not.toHaveTextContent('Number card') // held out of the list
    for (let i = 0; i < 3; i++) {
      await user.click(within(screen.getByRole('group', { name: 'Pictures to place' })).getAllByRole('button')[0] as HTMLElement)
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
    expect(mock.keptRequests).toEqual([]) // never kept for playing away: offline it would be practice, not a check
  })

  describe('talk', () => {
    let speech: ReturnType<typeof installFakeSpeech>
    afterEach(() => speech.uninstall())

    it('greets the learner, says a new kind is coming, and cheers with their name in place of Yes', async () => {
      mock.talk = structuredClone(talkWritten)
      mock.plan = ['counting', 'give', 'end']
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })
      await waitFor(() => expect(speech.said).toHaveLength(1))
      await user.click(screen.getByRole('row', { name: tile('2') }))
      speech.finish()
      await user.click(screen.getByRole('row', { name: tile('3') }))
      await user.click(screen.getByRole('button', { name: 'Next' }))
      await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })
      await waitFor(() => expect(speech.said).toHaveLength(4))
      expect(speech.said.map(s => s.text)).toEqual([
        'Hello, Fox! Let\u2019s play. Now for some counting. How many apples are there?',
        'No, that\u2019s 2. Have another look.',
        'Brilliant, Fox! There are 3 apples.',
        'Time to fill the basket. Put 3 ducks in the basket.',
      ])
    })

    it('says the fixed lines when the talk cannot be read', async () => {
      server.use(talkError)
      speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })
      await user.click(screen.getByRole('row', { name: tile('2') }))
      speech.finish()
      await user.click(screen.getByRole('row', { name: tile('3') }))
      expect(speech.said.map(s => s.text).slice(-2)).toEqual(['No, that\u2019s 2. Try again.', 'Yes! There are 3 apples.'])
    })
  })

  it('asks for the next decision only once the answer is saved, so the engine knows it', async () => {
    let land = () => {}
    const landed = new Promise<void>(resolve => { land = resolve })
    server.use(http.post('*/api/attempts', async ({ request }) => {
      mock.attempts.push((await request.json()) as AttemptIn)
      await landed
      return HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })
    }))
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('3') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.nextRequests).toEqual([0])
    land()
    expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
    expect(mock.nextRequests).toEqual([0, 1])
  })

  it('has the next decision ready before Next is pressed, once the answer is saved', async () => {
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('3') }))
    await vi.waitFor(() => expect(mock.nextRequests).toEqual([0, 1]))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
    expect(mock.nextRequests).toEqual([0, 1])
  })

  it('keeps playing kept rounds of the kinds chosen while the engine cannot be reached, then goes back to it', async () => {
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })
    await vi.waitFor(() => expect(mock.keptRequests).toEqual([8]))
    server.use(nextUnreachable, attemptUnreachable)
    await user.click(screen.getByRole('row', { name: tile('3') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText(/one kept on this device/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: tile('3') }))
    await user.click(screen.getByRole('button', { name: 'Next' })) // the engine is asked again, and still away: another kept round
    expect(await screen.findByText(/one kept on this device/)).toBeInTheDocument()
    server.resetHandlers(...handlers)
    await user.click(await screen.findByRole('row', { name: tile('3') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(3)) // the last answer, kept with the server back, took the rest along
    const [chosen, ...away] = mock.attempts
    expect(chosen).toMatchObject({ session_id: SESSION, decision_id: 'd0'.padEnd(32, '0'), asked: 'next' })
    expect(away.map(a => [a.asked, a.decision_id ?? null, a.seed])).toEqual([['offline', null, 9000], ['offline', null, 9001]])
    expect(new Set(away.map(a => a.session_id)).size).toBe(1) // a sitting of their own, not the engine's
    expect(away[0].session_id).not.toBe(SESSION)
  })

  it('says when no round of the chosen kinds is kept, and asks the engine again on request', async () => {
    server.use(nextUnreachable)
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByText('No rounds kept on this device')).toBeInTheDocument()
    server.resetHandlers(...handlers)
    await user.click(screen.getByRole('button', { name: 'Try the server again' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
  })

  it('says the server could not start a session or choose a round', async () => {
    server.use(sessionError)
    openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('alert')).toHaveTextContent('The server could not answer (503)')
    server.resetHandlers(nextError)
    openApp(`/?mode=next&learner=${FOX}`)
    await vi.waitFor(() => expect(screen.getAllByRole('alert').length).toBeGreaterThan(0))
  })

  it('says so when the engine refuses a decision, rather than playing kept rounds', async () => {
    server.use(http.post('*/api/v1/sessions/:id/next', () => HttpResponse.json({ detail: 'No engine session eeee.' }, { status: 404 })))
    openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('alert')).toHaveTextContent('No engine session eeee.')
  })

  it('falls back on an older kind the engine chose when none of the latest is kept', async () => {
    mock.plan = ['counting', 'give', 'end']
    server.use(http.get('*/api/rounds', ({ request }) => {
      const mode = new URL(request.url).searchParams.get('mode')
      if (mode === 'give') return HttpResponse.error()
      mock.keptRequests.push(8)
      return HttpResponse.json(Array.from({ length: 8 }, (_, i) => ({ ...decisionFor(0).round, seed: 9000 + i })))
    }))
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('3') }))
    await vi.waitFor(() => expect(mock.keptRequests).toEqual([8]))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })
    server.use(nextUnreachable)
    for (let i = 0; i < 3; i++) {
      await user.click(within(screen.getByRole('group', { name: 'Pictures to place' })).getAllByRole('button')[0])
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText(/one kept on this device/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument() // counting: no give was kept
  })

  describe('engagement', () => {
    const FOX = 'a'.repeat(32)
    const choices = () => within(screen.getByRole('grid', { name: 'Which one next?' })).getAllByRole('row')

    it('offers a choice of two, plays the one picked, and asks how it was', async () => {
      server.use(nextChoice)
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      expect(await screen.findByRole('heading', { level: 1, name: 'Which one next?' })).toBeInTheDocument()
      expect(choices().map(t => t.getAttribute('aria-label'))).toEqual(['Counting', 'Listen'])
      expect(choices().map(t => t.querySelector('img')?.getAttribute('src')?.split('/').slice(-2).join('/'))).toEqual(['noto/input-numbers.svg', 'noto/ear.svg'])
      expect(screen.getByText(/^Why two: Two to pick from/)).toBeInTheDocument()
      await user.click(screen.getByRole('row', { name: 'Listen' }))
      expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the letter it starts with.' })).toBeInTheDocument()
      expect(mock.picks).toEqual({ 0: 1 })
      expect(screen.queryByRole('heading', { name: 'How was the last round?' })).not.toBeInTheDocument() // not until it is over
      await user.click(screen.getByRole('row', { name: tile('d') }))
      await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
      expect(mock.attempts[0]).toMatchObject({ decision_id: 'd0'.padEnd(32, '0'), mode: 'listen', seed: 2 })
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      expect(screen.getByRole('heading', { name: 'How was the last round?' })).toBeInTheDocument()
      expectOneFilledButton() // Next stays the one filled button: the faces are optional
      await user.click(screen.getByRole('radio', { name: 'Liked it' }))
      await vi.waitFor(() => expect(mock.ratings).toEqual([{ event_id: mock.attempts[0].event_id, value: 1 }]))
      expect(await screen.findByRole('heading', { name: /^Played 1\sround$/ })).toBeInTheDocument()
      expect(mock.nextRequests).toEqual([0, 1])
    })

    it('plays the pick at once with the server away, and sends it ahead of the answer', async () => {
      server.use(nextChoice, pickFails)
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      await user.click(await screen.findByRole('row', { name: 'Counting' }))
      await user.click(await screen.findByRole('row', { name: tile('3') })) // on screen though no pick has landed
      expect(mock.picks).toEqual({})
      expect(mock.attempts).toHaveLength(0) // the answer waits behind the pick
      server.resetHandlers()
      server.use(nextChoice, ratingRefused)
      await answers.flush()
      await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
      expect(mock.picks).toEqual({ 0: 0 })
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      await user.click(screen.getByRole('radio', { name: 'Did not like it' }))
      await vi.waitFor(() => expect(screen.queryByRole('heading', { name: 'How was the last round?' })).not.toBeInTheDocument())
    })

    it('puts the server’s own round on screen when it refuses a pick', async () => {
      server.use(nextChoice)
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      await screen.findByRole('heading', { level: 1, name: 'Which one next?' })
      mock.picks[0] = 1 // picked elsewhere meanwhile: Listen
      await user.click(screen.getByRole('row', { name: 'Counting' }))
      expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the letter it starts with.' })).toBeInTheDocument()
      await user.click(screen.getByRole('row', { name: tile('d') }))
      await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
      expect(mock.attempts[0]).toMatchObject({ mode: 'listen' })
    })

    it('asks for no later decision while the pick is unsent', async () => {
      server.use(nextChoice, pickFails, http.get('*/api/rounds', () => HttpResponse.error())) // and no rounds to keep
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      await user.click(await screen.findByRole('row', { name: 'Counting' }))
      await user.click(await screen.findByRole('row', { name: tile('3') }))
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      await screen.findByRole('heading', { name: 'How was the last round?' }) // a choice asks: its own Next moves on
      await user.click(screen.getByRole('button', { name: /^Next/ }))
      const again = await screen.findByRole('button', { name: 'Try the server again' }, { timeout: 8000 })
      await user.click(again)
      await vi.waitFor(() => expect(again).toBeEnabled(), { timeout: 8000 })
      expect(mock.nextRequests).toEqual([0]) // decision 1 would make the server refuse the pick and its answer
      server.resetHandlers()
      server.use(nextChoice)
      await answers.flush()
      await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
      expect(mock.picks).toEqual({ 0: 0 })
    }, 20_000) // several waits of the two seconds Next gives a reply

    it('restores the server’s round when a later try of the pick is refused', async () => {
      server.use(nextChoice, pickFails)
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      await user.click(await screen.findByRole('row', { name: 'Counting' }))
      await screen.findByRole('row', { name: tile('3') })
      mock.picks[0] = 1 // picked elsewhere meanwhile: Listen
      server.resetHandlers()
      server.use(nextChoice)
      await answers.flush()
      expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the letter it starts with.' })).toBeInTheDocument()
    })

    it('stores the sad face as -1', async () => {
      mock.settings = { ...mock.settings, rate_every: 1 }
      const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
      await user.click(await screen.findByRole('row', { name: tile('cow') }))
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      await user.click(await screen.findByRole('radio', { name: 'Did not like it' }))
      await vi.waitFor(() => expect(mock.ratings).toEqual([{ event_id: mock.attempts[0].event_id, value: -1 }]))
    })

    it('asks how it was every few rounds when the grown-up picks the kind, only for a recorded learner', async () => {
      mock.settings = { ...mock.settings, rate_every: 2 }
      const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
      await user.click(await screen.findByRole('row', { name: tile('cow') }))
      expect(screen.queryByRole('heading', { name: 'How was the last round?' })).not.toBeInTheDocument() // round 1 of 2
      await user.click(screen.getByRole('button', { name: 'Next' }))
      await user.click(await screen.findByRole('row', { name: tile('cow') }))
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      await user.click(await screen.findByRole('radio', { name: 'It was all right' }))
      await vi.waitFor(() => expect(mock.ratings).toEqual([{ event_id: mock.attempts[1].event_id, value: 0 }]))

      mock.settings = { ...mock.settings, rate_every: 1 }
      const nobody = openApp('/')
      await nobody.user.click(await screen.findAllByRole('row', { name: tile('cow') }).then(r => r[r.length - 1]))
      expect(screen.queryAllByRole('heading', { name: 'How was the last round?' })).toHaveLength(0)
    })

    it('asks how an arrangement was too, once it is checked', async () => {
      mock.plan = ['give+rate', 'end']
      const { user } = openApp(`/?mode=next&learner=${FOX}`)
      expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
      for (let i = 0; i < 3; i++) {
        await user.click(within(screen.getByRole('group', { name: 'Pictures to place' })).getAllByRole('button')[0])
      }
      expect(screen.queryByRole('heading', { name: 'How was the last round?' })).not.toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: 'Check' }))
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      await user.click(await screen.findByRole('radio', { name: 'Liked it' }))
      await vi.waitFor(() => expect(mock.ratings).toHaveLength(1))
    })

    it('sends a face after the answer it rates, kept with it while the server is away', async () => {
      mock.settings = { ...mock.settings, rate_every: 1 }
      server.use(attemptUnreachable)
      const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
      await user.click(await screen.findByRole('row', { name: tile('cow') }))
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      await user.click(screen.getByRole('radio', { name: 'Liked it' }))
      expect(await screen.findByText(/^2\sanswers kept on this device/)).toBeInTheDocument()
      server.resetHandlers(...handlers)
      await user.click(screen.getByRole('button', { name: 'Send now' }))
      await vi.waitFor(() => expect(mock.ratings).toHaveLength(1))
      expect(mock.ratings).toEqual([{ event_id: mock.attempts[0].event_id, value: 1 }])
    })

    it('does not send a face for an answer the server refused', async () => {
      mock.settings = { ...mock.settings, rate_every: 1 }
      server.use(attemptRefused)
      const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
      await user.click(await screen.findByRole('row', { name: tile('cow') }))
      await user.click(await screen.findByRole('button', { name: /^Next/ }))
      await user.click(screen.getByRole('radio', { name: 'Liked it' }))
      expect(mock.ratings).toEqual([])
      expect(within(refusedList()).getAllByRole('listitem').map(li => li.textContent)).toEqual([
        expect.stringMatching(/^Fox, Matching: counting was made/),
        expect.stringMatching(/^Fox, a face: Not sent, as what it follows was refused/),
      ])
    })
  })
})

describe('Play, the running score', () => {
  const FOX = 'a'.repeat(32)
  /** The two counts, as a screen reader reads them: "12 right", "3 wrong". */
  const score = () => within(screen.getByRole('list', { name: 'Score' })).getAllByRole('listitem').map(li => li.textContent)

  it('shows the learner’s score from the server, all time, and counts each first answer at once', async () => {
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    await vi.waitFor(() => expect(score()).toEqual(['12 right', '3 wrong']))
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(score()).toEqual(['13 right', '3 wrong'])
    await user.click(screen.getByRole('button', { name: 'Next' }))
    // wrong first and then found: wrong, as the server judges the first answer
    await user.click(await screen.findByRole('row', { name: tile('duck') }))
    await user.click(screen.getByRole('row', { name: tile('cow') }))
    expect(score()).toEqual(['13 right', '4 wrong'])
  })

  it('counts an arrangement by its first check', async () => {
    mock.tries = 1
    const { user } = openApp(`/?learner=${FOX}&mode=order`)
    await vi.waitFor(() => expect(score()).toEqual(['12 right', '3 wrong']))
    for (const [n, where] of [['1', 'first'], ['9', 'second'], ['4', 'third'], ['7', 'fourth']]) {
      await user.click(await screen.findByRole('button', { name: n }))
      await user.click(screen.getByRole('button', { name: `Put ${n} in ${where}` }))
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(score()).toEqual(['12 right', '4 wrong'])
  })

  it('counts an answer kept on the device while the server is away, and takes off one it refuses', async () => {
    server.use(attemptUnreachable)
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    await vi.waitFor(() => expect(score()).toEqual(['12 right', '3 wrong']))
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(await screen.findByText(/answer kept on this device/)).toBeInTheDocument()
    expect(score()).toEqual(['13 right', '3 wrong'])
    // Back, the server refuses both: the one kept while it was away (on its later try) and the one just given.
    server.use(attemptRefused)
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(await screen.findByText(/^The server refused 2\sanswers/)).toBeInTheDocument()
    expect(score()).toEqual(['12 right', '3 wrong'])
    await user.click(screen.getByRole('button', { name: 'Dismiss' }))
    expect(score()).toEqual(['12 right', '3 wrong']) // dismissed from the list, still off the score
  })

  it('starts afresh for another learner, and shows none for nobody, who is not recorded', async () => {
    mock.learners = [...mock.learners, { id: 'b'.repeat(32), nickname: 'Owl', created_at: '2026-11-23T09:00:00Z', attempts: 0, last_played: null }]
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    await vi.waitFor(() => expect(score()).toEqual(['12 right', '3 wrong']))
    const who = screen.getByRole('combobox', { name: 'Who is playing' })
    await user.selectOptions(who, 'b'.repeat(32))
    await vi.waitFor(() => expect(score()).toEqual(['0 right', '0 wrong']))
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(score()).toEqual(['1 right', '0 wrong'])
    await user.selectOptions(who, '')
    expect(screen.queryByRole('list', { name: 'Score' })).not.toBeInTheDocument()
    await user.selectOptions(who, FOX) // read again: the answer just given as Owl is not Fox's
    await vi.waitFor(() => expect(score()).toEqual(['12 right', '3 wrong']))
  })

  it('counts this visit when the total cannot be read, and says so for the grown-up', async () => {
    server.use(scoreError)
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    expect(await screen.findByText('The total score could not be read, so this counts this visit only.')).toBeInTheDocument()
    expect(score()).toEqual(['0 right', '0 wrong'])
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(score()).toEqual(['1 right', '0 wrong'])
  })

  it('waits for the total before the round, so an answer is never in it and counted again', async () => {
    server.use(scoreLoading)
    openApp(`/?mode=mixed&learner=${FOX}`)
    await screen.findByRole('combobox', { name: 'Who is playing' })
    await new Promise(r => setTimeout(r, 100))
    expect(screen.queryByRole('grid', { name: 'Choices' })).not.toBeInTheDocument()
    expect(mock.roundRequests).toBe(0)
  })

  it('shows on a round the engine chose too', async () => {
    const { user } = openApp(`/?mode=next&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('3') }))
    await vi.waitFor(() => expect(score()).toEqual(['13 right', '3 wrong']))
  })
})

describe('Play, on to the next round by itself', () => {
  const FOX = 'a'.repeat(32)
  const countdown = () => screen.getByRole('button', { name: 'Next' }).querySelector('[data-countdown]')?.textContent?.trim()

  it('counts down on Next once a round is over, then plays the next round', async () => {
    mock.settings = { ...mock.settings, next_after: 2 }
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(countdown()).toBe('2')
    await vi.waitFor(() => expect(countdown()).toBe('1'), { timeout: 1500 })
    const asked = mock.roundRequests
    await vi.waitFor(() => expect(mock.roundRequests).toBe(asked + 1), { timeout: 1500 })
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument() // the new round waits for an answer
  })

  it('waits on 1 for the answer to be said, then plays the next round', async () => {
    const speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    try {
      mock.settings = { ...mock.settings, next_after: 1 }
      const { user } = openApp('/')
      await user.click(await screen.findByRole('row', { name: tile('cow') }))
      const asked = mock.roundRequests
      await new Promise(r => setTimeout(r, 1300)) // the count has run out, but the cheer is still being said
      expect(countdown()).toBe('1')
      expect(mock.roundRequests).toBe(asked)
      const said = speech.texts().length
      act(() => speech.finish()) // the question, still being read: the cheer waits for it, and Next for the cheer
      await vi.waitFor(() => expect(speech.texts().length).toBe(said + 1))
      expect(mock.roundRequests).toBe(asked)
      act(() => speech.finish())
      await vi.waitFor(() => expect(mock.roundRequests).toBe(asked + 1))
    } finally {
      speech.uninstall()
    }
  })

  it('goes at once on a tap, and waits for one when set to 0', async () => {
    mock.settings = { ...mock.settings, next_after: 1 }
    const { user } = openApp('/')
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    const asked = mock.roundRequests
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await vi.waitFor(() => expect(mock.roundRequests).toBe(asked + 1))
    await new Promise(r => setTimeout(r, 1200)) // the count it started is gone: no second round
    expect(mock.roundRequests).toBe(asked + 1)
  })

  it('asks on a screen of its own after the count, counting longer, and goes on at a face', async () => {
    mock.settings = { ...mock.settings, next_after: 1, rate_every: 1 }
    const { user } = openApp(`/?mode=mixed&learner=${FOX}`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(countdown()).toBe('1')
    await screen.findByRole('heading', { name: 'How was the last round?' }, { timeout: 2000 })
    expect(screen.queryByRole('row', { name: tile('cow') })).not.toBeInTheDocument() // the round is replaced
    expect(countdown()).toBe('6')
    await new Promise(r => setTimeout(r, 1200))
    expect(screen.getByRole('heading', { name: 'How was the last round?' })).toBeInTheDocument() // not taken away yet
    const asked = mock.roundRequests
    await user.click(screen.getByRole('radio', { name: 'Liked it' }))
    await vi.waitFor(() => expect(mock.roundRequests).toBe(asked + 1), { timeout: 2000 })
  })
})

describe('Play, a sound on its own', () => {
  let speech: ReturnType<typeof installFakeSpeech>
  afterEach(() => speech.uninstall())
  const recorded = (lines: Record<string, string>) => {
    Object.assign(mock.voice.clips, lines)
  }

  it('plays every line from its clip when all are recorded, the sound again on the speaker, and never prints the letters', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    const find = 'api/v1/voice/clips/find.wav'
    const words = 'api/v1/voice/clips/words.wav'
    const tap = 'api/v1/voice/clips/tap.wav'
    recorded({ 'Find the sound': find, 'as in ship, shop and fish.': words, 'Tap the sound': tap })
    const sh = mock.voice.clips['/ʃ/']
    const { user } = openApp('/?mode=sounds')
    expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the letters that make the sound.' })).toBeInTheDocument()
    expect(screen.queryByText('/ʃ/')).not.toBeInTheDocument()
    await waitFor(() => expect(speech.clips()).toEqual([find]))
    for (let i = 0; i < 6; i++) speech.finish()
    expect(speech.clips()).toEqual([find, sh, sh, sh, words, tap, sh])
    speech.finish()
    // the big speaker says the sound alone, on every tap
    const speaker = screen.getByRole('button', { name: /^Hear: / })
    await user.click(speaker)
    expect(speech.clips().slice(7)).toEqual([sh])
    speech.finish()
    await user.click(speaker)
    expect(speech.clips().slice(7)).toEqual([sh, sh])
    speech.finish()
    await user.click(screen.getByRole('row', { name: tile('sh') }))
    expect(speech.said.at(-1)).toMatchObject({ text: 'Yes! sh makes that sound.', clip: null })
  })

  it('has the browser say it all, the sound described, when a line has no clip', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    openApp('/?mode=sounds')
    const said = 'Find the sound the first sound in ship. as in ship, shop and fish. Tap the sound the first sound in ship.'
    await waitFor(() => expect(speech.texts()).toEqual([said]))
    expect(speech.clips()).toEqual([])
    expect(screen.getByRole('button', { name: `Say again: ${said}` })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Hear: the first sound in ship.' })).toBeInTheDocument()
  })

  it('says nothing unasked at a break or a choice of two until the clips list is known', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    server.use(voiceLoading)
    mock.plan = ['break']
    openApp(`/?mode=next&learner=${'a'.repeat(32)}`)
    expect(await screen.findByRole('heading', { name: 'Time for a break?' })).toBeInTheDocument()
    server.use(nextChoice)
    openApp(`/?mode=next&learner=${'a'.repeat(32)}`)
    expect(await screen.findByRole('heading', { level: 1, name: 'Which one next?' })).toBeInTheDocument()
    expect(speech.said).toEqual([])
  })

  it('waits for the clips list before saying the prompt unasked', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    server.use(voiceLoading)
    openApp('/?mode=sounds')
    expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the letters that make the sound.' })).toBeInTheDocument()
    expect(speech.said).toEqual([])
  })
})

describe('Play: a story\'s question (sentences, not words)', () => {
  it('sizes each answer to its tile by its length, and steps a long prompt down', async () => {
    server.use(storyQuestionRound)
    openApp('/')
    const heading = await screen.findByRole('heading', { level: 1, name: /^Why did the spoon stay/ })
    expect(heading.closest('[data-prompt]')).toHaveAttribute('data-prompt', 'long')
    // The answers are text on their tiles, whole, and ChoiceGrid's `fitText` sizes them to one size from the longest (its own tests cover the sizing).
    expect(tiles().map(t => t.textContent)).toEqual(['The table was still', 'Goldilocks put a napkin under the short leg of the table', 'The spoon was heavy and sat in the middle'])
  })

  it('keeps a short question at the normal size and a word on its tile as it is', async () => {
    openApp('/')
    const heading = await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })
    expect(heading.closest('[data-prompt]')).toHaveAttribute('data-prompt', 'normal')
  })
})

describe('modeLabel', () => {
  it('labels legacy modes, lesson modes, unknown lessons, and DB-only template keys', () => {
    expect(modeLabel('counting')).toBe('Counting')
    expect(modeLabel('lesson_detail_science_biology_plant_parts')).toBe('Which did the lesson say')
    expect(modeLabel('lesson_unknown_kind')).toBe('lesson_unknown_kind')
    expect(modeLabel('lesson_')).toBe('lesson_')
    expect(modeLabel('science_plant_parts')).toBe('science_plant_parts')
  })
})
