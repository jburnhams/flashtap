// The sign and short cue beside a planned round's question, and when its board opens (play/Board.tsx `Played`).
import { stopSpeaking } from 'strata-react'
import { installFakeSpeech } from 'strata-react/testing'
import { afterEach, beforeEach, expect, it } from 'vitest'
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
