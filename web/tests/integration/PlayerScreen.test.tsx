// The Flashtap player's page (web/player/): signing in with a name and its password, and playing the journey through
// the shared board, against its Worker as player/mocks.ts serves it.
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { expectOneFilledButton, renderRoutes } from 'strata-react/testing'
import { answerRefused, answerUnreachable, meError, playerHandlers, playerMock, resetPlayerMock } from '../../player/mocks'
import { routes } from '../../player/routes'
import { rounds } from '../../src/mocks/fixtures'
import { screen, waitFor } from '../utils/render'
import { server } from '../utils/server'

const open = () => ({ user: userEvent.setup(), ...renderRoutes(routes, { route: '/' }) })
const tile = (word: string) => new RegExp(`^${word}(,|$)`)

beforeEach(() => {
  resetPlayerMock()
  server.use(...playerHandlers)
})

describe('the player', () => {
  it('lets a name be claimed with a password the first time, then plays its journey', async () => {
    const { user } = open()
    expect(await screen.findByRole('heading', { level: 1, name: 'Who is playing?' })).toBeInTheDocument()
    expectOneFilledButton()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText('Type your name first.')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Your name'), 'Badger')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findAllByText(/No learner has that name here/)).not.toHaveLength(0)
    await user.clear(screen.getByLabelText('Your name'))
    await user.type(screen.getByLabelText('Your name'), 'fox')
    await user.click(screen.getByRole('button', { name: /Next|Try again/ }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Hello, Fox' })).toBeInTheDocument()
    expect(screen.getByText(/first time here/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Play' }))
    expect(await screen.findByText('Type your password first.')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Choose a password'), 'ab')
    await user.click(screen.getByRole('button', { name: /Play|Try again/ }))
    expect(await screen.findAllByText(/at least 4 letters/)).not.toHaveLength(0)
    await user.type(screen.getByLabelText('Choose a password'), 'cd')
    await user.click(screen.getByRole('button', { name: /Play|Try again/ }))

    expect(await screen.findByText('Playing as Fox')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })).toBeInTheDocument()
    expect(playerMock.password).toBe('abcd')
    const [first] = playerMock.served
    expect(first.n).toBe(0)
    await user.click(screen.getByRole('row', { name: tile('cow') }))
    await waitFor(() => expect(playerMock.answers).toHaveLength(1))
    expect(playerMock.answers[0]).toMatchObject({ play: 'play-0', first_answer: { option: rounds.matching.answer }, tries: 1, outcome: 'right' })
    expect(playerMock.answers[0]).not.toHaveProperty('taps') // how it was tapped never goes to the player's copy
    await user.click(screen.getByRole('button', { name: /^Next/ }))
    expect(await screen.findByRole('heading', { level: 1, name: rounds.colours.prompt })).toBeInTheDocument()
    expect(playerMock.served).toEqual([first, { visit: first.visit, n: 1 }]) // one visit, each round asked for once
  })

  it('asks a claimed name for its password and says when it is wrong; Not Fox goes back', async () => {
    playerMock.password = 'fox1'
    const { user } = open()
    await user.type(await screen.findByLabelText('Your name'), 'Fox')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    await user.type(await screen.findByLabelText('Password'), 'nope')
    await user.click(screen.getByRole('button', { name: 'Play' }))
    expect(await screen.findAllByText(/That is not the password for this name/)).not.toHaveLength(0)
    await user.click(screen.getByRole('button', { name: 'Not Fox?' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Who is playing?' })).toBeInTheDocument()
  })

  it('says when there is nothing to play yet, and signs out', async () => {
    Object.assign(playerMock, { signedIn: true, ready: false })
    const { user } = open()
    expect(await screen.findByText('Nothing to play yet')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Who is playing?' })).toBeInTheDocument()
    expect(playerMock.signedIn).toBe(false)
  })

  it('sends a round left half done before signing out', async () => {
    playerMock.signedIn = true
    const { user } = open()
    await user.click(await screen.findByRole('row', { name: tile('pig') })) // wrong: the round goes on
    expect(playerMock.answers).toHaveLength(0)
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Who is playing?' })).toBeInTheDocument()
    expect(playerMock.answers).toEqual([expect.objectContaining({ play: 'play-0', first_answer: { option: 'pig' }, tries: 1, outcome: 'left' })])
    expect(playerMock.signedIn).toBe(false)
  })

  it('stays signed in while an answer cannot be sent, and sends it before signing out', async () => {
    playerMock.signedIn = true
    server.use(answerUnreachable)
    const { user } = open()
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findAllByText(/have not reached Flashtap yet/)).not.toHaveLength(0)
    expect(playerMock.signedIn).toBe(true)
    expect(await screen.findByRole('heading', { level: 1, name: 'Find the cow.' })).toBeInTheDocument() // back to play
    server.use(...playerHandlers)
    await user.click(screen.getByRole('button', { name: /Sign out|Try again/ }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Who is playing?' })).toBeInTheDocument()
    expect(playerMock.answers).toEqual([expect.objectContaining({ play: 'play-0', outcome: 'right' })])
  })

  it('sends an answer that did not get through again before asking for the next round', async () => {
    playerMock.signedIn = true
    server.use(answerUnreachable)
    const { user } = open()
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: /^Next/ }))
    // the next round waits for the answer: its read fails while the Worker cannot be reached
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(playerMock.served).toHaveLength(1)
    server.use(...playerHandlers)
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { level: 1, name: rounds.colours.prompt })).toBeInTheDocument()
    expect(playerMock.answers).toHaveLength(1)
    expect(playerMock.served.map(s => s.n)).toEqual([0, 1])
  })

  it('lets go of an answer the Worker refuses, and plays on', async () => {
    playerMock.signedIn = true
    server.use(answerRefused)
    const { user } = open()
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: /^Next/ }))
    expect(await screen.findByRole('heading', { level: 1, name: rounds.colours.prompt })).toBeInTheDocument()
  })

  it('says so when it cannot tell who is signed in', async () => {
    server.use(meError)
    open()
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(/could not answer/)
  })
})
