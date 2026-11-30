// The player's Worker as the page's tests see it (MSW), like src/mocks/handlers.ts for Flashtap's server: one learner,
// Fox, whose name is claimed on the first sign-in, and the fixtures' rounds as a journey. Tests change `playerMock` or
// `server.use(...)` one of the states below.
import { http, HttpResponse } from 'msw'
import { rounds } from '../src/mocks/fixtures'
import type { Round } from '../play/round'

type Sent = { play: string; first_answer: unknown; tries: number; outcome: string }

export const playerMock = {
  signedIn: false,
  password: null as string | null,
  ready: true,
  served: [] as { visit: string; n: number }[],
  answers: [] as Sent[],
  /** What the next round requests get, in turn (then the last again). */
  journey: [rounds.matching, rounds.colours] as Round[],
}

export function resetPlayerMock() {
  Object.assign(playerMock, { signedIn: false, password: null, ready: true, served: [], answers: [], journey: [rounds.matching, rounds.colours] })
}

const refuse = (status: number, detail: string) => HttpResponse.json({ detail }, { status })

export const playerHandlers = [
  http.get('*/api/me', () => {
    if (!playerMock.signedIn) return refuse(401, 'Sign in first.')
    if (!playerMock.ready) return HttpResponse.json({ nickname: 'Fox', ready: false })
    return HttpResponse.json({ nickname: 'Fox', ready: true, talk: { lines: { right: ['Yes!', 'Well done, Fox!'] } }, clips: { clips: {}, sounds: [] } })
  }),
  http.post('*/api/nickname', async ({ request }) => {
    const { nickname } = (await request.json()) as { nickname: string }
    if (nickname.trim().toLowerCase() !== 'fox') return refuse(404, 'No learner has that name here. A grown-up adds learners on Flashtap.')
    return HttpResponse.json({ nickname: 'Fox', password: playerMock.password === null ? 'new' : 'set' })
  }),
  http.post('*/api/sign-in', async ({ request }) => {
    const { password } = (await request.json()) as { password: string }
    if (playerMock.password === null) {
      if (password.length < 4) return refuse(400, 'Choose a password of at least 4 letters or numbers.')
      playerMock.password = password
    } else if (password !== playerMock.password) return refuse(401, 'That is not the password for this name.')
    playerMock.signedIn = true
    return HttpResponse.json({ nickname: 'Fox' })
  }),
  http.post('*/api/sign-out', () => {
    playerMock.signedIn = false
    return HttpResponse.json({})
  }),
  http.post('*/api/next', async ({ request }) => {
    const { visit, n } = (await request.json()) as { visit: string; n: number }
    playerMock.served.push({ visit, n })
    const j = playerMock.journey
    return HttpResponse.json({ play: `play-${n}`, round: j[Math.min(n, j.length - 1)] })
  }),
  http.post('*/api/answer', async ({ request }) => {
    if (!playerMock.signedIn) return refuse(401, 'Sign in first.') // an answer after the cookie is gone is lost
    const sent = (await request.json()) as Sent
    playerMock.answers.push(sent)
    return HttpResponse.json({ right: sent.outcome === 'right' && sent.tries === 1 })
  }),
]

/** The Worker cannot be reached for answers. */
export const answerUnreachable = http.post('*/api/answer', () => HttpResponse.error())
/** The Worker refuses an answer (the round is no longer being played). */
export const answerRefused = http.post('*/api/answer', () => refuse(409, 'That round is no longer being played.'))
/** The Worker cannot say who is signed in. */
export const meError = http.get('*/api/me', () => refuse(500, 'The player could not read its records.'))
/** Fox is signed in on this device and has a journey to play. */
export const signedIn = http.get('*/api/me', () => HttpResponse.json({ nickname: 'Fox', ready: true, talk: { lines: {} }, clips: { clips: {}, sounds: [] } }))
/** Fox is signed in, and Flashtap has made no journey yet. */
export const nothingYet = http.get('*/api/me', () => HttpResponse.json({ nickname: 'Fox', ready: false }))
