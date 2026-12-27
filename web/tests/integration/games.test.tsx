import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { stopSpeaking } from 'strata-react'
import { installFakeSpeech } from 'strata-react/testing'
import { http, HttpResponse } from 'msw'
import { canDraw } from '../../src/games'
import { gameOffered, gameStarted } from '../../src/mocks/fixtures'
import { gameFails, gamesError } from '../../src/mocks/handlers'
import { act, fireEvent, openApp, screen, waitFor, within } from '../utils/render'
import { mock, server } from '../utils/server'

const FOX = 'a'.repeat(32)
const PLAY = `/?mode=next&learner=${FOX}`

/** This device's graphics: an adapter, none, or no WebGPU at all. */
const graphics = (gpu: unknown) => Object.defineProperty(navigator, 'gpu', { configurable: true, value: gpu })
const drawing = { requestAdapter: () => Promise.resolve({}) }
const frame = () => screen.findByTitle<HTMLIFrameElement>('Post Island')
const say = (data: unknown, source: Window | null) => act(() => { window.dispatchEvent(new MessageEvent('message', { data, source })) })
const firstRound = () => screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })

beforeEach(() => { graphics(drawing) })
afterEach(() => { graphics(undefined); vi.useRealTimers(); stopSpeaking() })

describe('A game offered before a round', () => {
  beforeEach(() => { mock.game = { seq: 0, play: gameOffered } })

  it('asks aloud, plays the game in a frame, and goes on to the round when the game says it is over', async () => {
    const speech = installFakeSpeech()
    const { user } = openApp(PLAY)
    expect(await screen.findByRole('heading', { level: 1, name: 'Shall we play Post Island?' })).toBeInTheDocument()
    await waitFor(() => expect(speech.texts().join(' ')).toContain('Shall we play Post Island, or do more of these?'))
    await user.click(screen.getByRole('row', { name: 'Post Island' }))
    const game = await frame()
    expect(game).toHaveAttribute('src', gameStarted.url)
    fireEvent.load(game)
    expect(game).toHaveFocus() // so the keyboard plays the game
    say({ type: 'strata-game:finished', run: gameStarted.run }, window) // from another window
    say({ type: 'strata-game:finished', run: 99 }, game.contentWindow) // of another run
    say(null, game.contentWindow)
    expect(game).toBeInTheDocument()
    expect(mock.gameCalls).toEqual(['start'])
    const { contentWindow } = game
    act(() => { // said twice at once: over once
      for (let i = 0; i < 2; i++) window.dispatchEvent(new MessageEvent('message', { data: { type: 'strata-game:finished', run: gameStarted.run }, source: contentWindow }))
    })
    expect(await firstRound()).toBeInTheDocument()
    await waitFor(() => expect(mock.gameCalls).toEqual(['start', 'end']))
  })

  it('goes straight to the round when they say no', async () => {
    const { user } = openApp(PLAY)
    await user.click(await screen.findByRole('row', { name: 'More of these' }))
    expect(await firstRound()).toBeInTheDocument()
    await waitFor(() => expect(mock.gameCalls).toEqual(['decline']))
  })

  it('goes back to the game after a reload, and to rounds whenever they like, even if the server is not told', async () => {
    mock.game = { seq: 0, play: { ...gameOffered, ...gameStarted } }
    server.use(http.post('*/api/v1/games/:id/end', () => HttpResponse.json({ detail: 'away' }, { status: 503 })))
    const { user } = openApp(PLAY)
    await frame()
    await user.click(screen.getByRole('button', { name: 'Back to rounds' }))
    expect(await firstRound()).toBeInTheDocument()
    expect(screen.queryByTitle('Post Island')).not.toBeInTheDocument()
  })

  it('says so when the game does not open, and carries on with rounds', async () => {
    server.use(gameFails, http.post('*/api/v1/games/:id/decline', () => HttpResponse.json({ detail: 'away' }, { status: 503 })))
    const { user } = openApp(PLAY)
    await user.click(await screen.findByRole('row', { name: 'Post Island' }))
    await user.click(await screen.findByRole('button', { name: 'More rounds' }))
    expect(await firstRound()).toBeInTheDocument()
  })

  it('is not offered on a device that cannot draw it, nor inside another app', async () => {
    graphics(undefined)
    openApp(PLAY).unmount()
    openApp(PLAY)
    expect(await firstRound()).toBeInTheDocument()
    graphics(drawing)
    openApp(`/break?learner=${FOX}`)
    await waitFor(() => expect(screen.getAllByRole('heading', { level: 1, name: 'How many apples are there?' })).toHaveLength(2))
  })
})

describe('Whether a device can draw games', () => {
  it('needs an adapter that answers in time', async () => {
    expect(await canDraw()).toBe(true)
    graphics({ requestAdapter: () => Promise.resolve(null) })
    expect(await canDraw()).toBe(false)
    graphics({ requestAdapter: () => Promise.reject(new Error('lost')) })
    expect(await canDraw()).toBe(false)
    vi.useFakeTimers()
    graphics({ requestAdapter: () => new Promise(() => undefined) })
    const slow = canDraw()
    await vi.runAllTimersAsync()
    expect(await slow).toBe(false)
  })
})

describe('Games, on a learner’s page', () => {
  it('shows the level and the last score, and opens one now', async () => {
    const { user } = openApp(`/learners/${FOX}?show=games`)
    const row = within(await screen.findByRole('grid', { name: 'Games' })).getByRole('row', { name: /Post Island/ })
    expect(row).toHaveTextContent('4 of 38')
    expect(row).toHaveTextContent('60%')
    await user.click(within(row).getByRole('button', { name: 'Play Post Island' }))
    await frame()
    await user.click(screen.getByRole('button', { name: 'Back to rounds' }))
    await waitFor(() => expect(screen.queryByTitle('Post Island')).not.toBeInTheDocument())
    await waitFor(() => expect(mock.gameCalls).toEqual(['open post-island', 'start', 'end']))
  })

  it('shows one not played yet, and says when there are none or they cannot be read', async () => {
    mock.games = [{ ...mock.games[0]!, level: 1, levels: null, plays: 0, last_score: null, last_played: null }]
    const first = openApp(`/learners/${FOX}?show=games`)
    expect(await screen.findByText('Never')).toBeInTheDocument()
    first.unmount()
    mock.games = []
    const second = openApp(`/learners/${FOX}?show=games`)
    expect(await screen.findByText('No games here')).toBeInTheDocument()
    second.unmount()
    server.use(gamesError)
    openApp(`/learners/${FOX}?show=games`)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})
