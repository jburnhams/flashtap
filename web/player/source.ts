// The player's round source (web/play/Rounds.tsx `RoundSource`): each round from the Worker, which picks it with the
// step rule, and each answer sent back to it. The rule picks the next round from the answers before it, so a round is
// asked for only once every answer before it has arrived; an answer whose request fails is sent again before the next
// round is asked for (the Worker logs a resent answer once), and the round's read fails until it gets through, which
// the board shows with Try again. An answer the Worker refuses can never get through and is let go.
import { HttpError } from 'strata-react'
import type { RoundSource } from '../play'
import type { Round } from '../play/round'
import { api } from './api'

type Sent = Parameters<typeof api.answer>[0]

const roundKey = (r: Round) => `${r.mode}:${r.level ?? ''}:${r.seed}`

/** A round source that can also be told to send every answer it holds now, as signing out must before the cookie goes. */
export type PlayerSource = RoundSource & { flush: () => Promise<void> }

/** A source for one visit: `visit` names it to the Worker, which starts a journey pushed since at a new visit. */
export function playerSource(visit: string, send: typeof api = api): PlayerSource {
  const unsent: Sent[] = []
  const plays = new Map<string, string>() // round -> the Worker's id for it being played
  let flushing: Promise<void> | null = null
  const drain = async () => {
    while (unsent.length) {
      try {
        await send.answer(unsent[0])
      } catch (e) {
        if (!(e instanceof HttpError) || e.status >= 500 || e.status === 401) throw e
      }
      unsent.shift()
    }
  }
  // One drain at a time; `finally` runs after the assignment, so a drain with nothing to send does not leave itself behind.
  const flush = () => (flushing ??= drain().finally(() => { flushing = null }))
  return {
    next: async n => {
      await flush()
      const { play, round } = await send.next(visit, n)
      plays.set(roundKey(round), play)
      return { round }
    },
    answer: (round, a) => {
      const play = plays.get(roundKey(round))! // every round on the board came from next
      // How the round was tapped stays on Flashtap's own server (docs/data-protection.md): the player's copy gets none.
      const { taps: _, ...sent } = a
      unsent.push({ play, ...sent })
      flush().catch(() => undefined) // tried again before the next round
      return play
    },
    rateEvery: 0, // the player keeps no faces yet: the activity it sends Flashtap has answers and moves only
    flush,
  }
}
