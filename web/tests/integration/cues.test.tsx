// The sign and short cue beside a planned round's question, and when its board opens (play/Board.tsx `Played`).
import { stopSpeaking } from 'strata-react'
import { installFakeSpeech } from 'strata-react/testing'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { SAID_AT_MOST } from '../../play/Board'
import { decisionFor, nextWithCue } from '../../src/mocks/handlers'
import { openApp, screen, waitFor } from '../utils/render'
import { mock, server } from '../utils/server'

const FOX = 'a'.repeat(32)
const cue = { sign: 'count', label: 'Count', say: 'How many?', known: false, explain: false } as const
let speech: ReturnType<typeof installFakeSpeech>
beforeEach(() => { speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }]) })
afterEach(() => { stopSpeaking(); speech.uninstall() })

const board = async () => (await screen.findByRole('grid', { name: 'Choices' })).closest('[inert]')
const said = () => speech.said.map(s => s.text)

function play(over: { say?: string; known?: boolean; explain?: boolean }) {
  mock.plan = ['counting', 'counting', 'end']
  server.use(nextWithCue({ ...cue, ...over }))
  return openApp(`/?mode=next&learner=${FOX}`)
}

it('opens a known kind at once and says only its short cue', async () => {
  play({ known: true })
  await waitFor(() => expect(said()).toHaveLength(1))
  expect(said()[0]).toMatch(/How many\?$/)
  expect(await board()).toBeNull()
  expect(screen.getByRole('img', { name: 'Count' })).toBeVisible()
  speech.finish()
  await new Promise(r => setTimeout(r, 20))
  expect(said()).toHaveLength(1)
})

it('opens a new kind when the short cue ends and says the whole sentence over the open board', async () => {
  const { user } = play({ explain: true })
  await waitFor(() => expect(said()).toHaveLength(1))
  expect(await board()).toHaveAttribute('inert')
  speech.finish()
  await waitFor(() => expect(said()).toHaveLength(2))
  expect(await board()).toBeNull()
  const sentence = said()[1]!
  // the right tile, while the sentence is being said: it ends before the cheer, and is not cut
  const right = decisionFor(0).round!.options.find(o => o.correct)!
  await user.click(screen.getByRole('row', { name: new RegExp(`^${right.word}(,|$)`) }))
  expect(speech.said.find(s => s.text === sentence)?.cancelled).toBe(false)
  speech.finish()
  await waitFor(() => expect(said()).toHaveLength(3))
  expect(said()[2]).toMatch(/^Yes|!/)
})

it('says the whole sentence and then opens where the answer is in the words', async () => {
  play({ say: '', known: true })
  await waitFor(() => expect(said()).toHaveLength(1))
  expect(said()[0]).not.toMatch(/^How many\?$/)
  expect(await board()).toHaveAttribute('inert')
  speech.finish()
  await waitFor(async () => expect(await board()).toBeNull())
  expect(screen.getByRole('img', { name: 'Count' })).toBeVisible()
})

it('says no more of the sentence after a wrong tap that leaves the round open', async () => {
  mock.plan = ['counting', 'counting', 'end']
  server.use(nextWithCue({ ...cue, explain: true }, { say: 'How many ducks are there? Tap the number.', tries: 2 }))
  const { user } = openApp(`/?mode=next&learner=${FOX}`)
  await waitFor(() => expect(said()).toHaveLength(1))
  speech.finish()
  await waitFor(() => expect(said().at(-1)).toBe('How many ducks are there?'))
  const wrong = decisionFor(0).round!.options.find(o => !o.correct)!
  await user.click(screen.getByRole('row', { name: new RegExp(`^${wrong.word}(,|$)`) }))
  await new Promise(r => setTimeout(r, 30))
  expect(said()).not.toContain('Tap the number.')
  expect(speech.said.at(-1)?.cancelled).toBe(false) // the words about the tap are left to finish
})

it('starts no other sentence once the learner has left the round', async () => {
  mock.plan = ['counting', 'counting', 'end']
  server.use(nextWithCue({ ...cue, explain: true }, { say: 'How many ducks are there? Tap the number.' }))
  const { unmount } = openApp(`/?mode=next&learner=${FOX}`)
  await waitFor(() => expect(said()).toHaveLength(1))
  speech.finish()
  await waitFor(() => expect(said().at(-1)).toBe('How many ducks are there?'))
  unmount()
  speech.finish()
  await new Promise(r => setTimeout(r, 30))
  expect(said()).not.toContain('Tap the number.')
})

it('opens the board at once where nothing can be said', async () => {
  speech.uninstall()
  play({ explain: true })
  await waitFor(async () => expect(await board()).toBeNull())
})

it('reads the tiles out in the end where a voice starts and never finishes', async () => {
  // as PlayScreen's own test of the board's escape: only the one wait is shortened, every other timer runs as it does
  const real = globalThis.setTimeout
  const spy = vi.spyOn(globalThis, 'setTimeout').mockImplementation(((fn: () => void, ms?: number, ...args: unknown[]) => real(fn, ms === SAID_AT_MOST ? 50 : ms, ...args)) as typeof setTimeout)
  try {
    mock.plan = ['counting', 'counting', 'end']
    server.use(nextWithCue({ ...cue, known: true }, { read_aloud: true }))
    openApp(`/?mode=next&learner=${FOX}`)
    await waitFor(() => expect(said().length).toBeGreaterThan(1)) // the cue has not ended, and the first tile is said
    expect(said()[1]).toBe(decisionFor(0).round!.options[0]!.word)
  } finally {
    spy.mockRestore()
  }
})
