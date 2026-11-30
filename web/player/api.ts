// The player's Worker (player/src/worker.ts), seen from its page. Every request goes through strata-react's fetchJson
// with the page's base, so a refusal carries the Worker's sentence (`HttpError.reason`).
import { fetchJson, HttpError, withBase } from 'strata-react'
import type { Clips, Pools } from '../play'
import type { FirstAnswer, Round } from '../play/round'

/** Who is signed in on this device, and what their journey says and plays; `ready` false until Flashtap made one. */
export type Me = { nickname: string; ready: false } | { nickname: string; ready: true; talk: Pools; clips: Clips }

const post = <T>(path: string, json: unknown) => fetchJson<T>(withBase(path), { method: 'POST', json })

export const keys = { me: ['me'] as const, round: (visit: string) => ['round', visit] as const }

export const api = {
  /** Who this device is signed in as, or null when it is not. */
  me: () => fetchJson<Me>(withBase('api/me')).catch((e: unknown) => {
    if (e instanceof HttpError && e.status === 401) return null
    throw e
  }),
  /** Whether a name is known here, and whether its first sign-in sets its password. */
  nickname: (nickname: string) => post<{ nickname: string; password: 'new' | 'set' }>('api/nickname', { nickname }),
  signIn: (nickname: string, password: string) => post<{ nickname: string }>('api/sign-in', { nickname, password }),
  signOut: () => post<object>('api/sign-out', {}),
  next: (visit: string, n: number) => post<{ play: string; round: Round }>('api/next', { visit, n }),
  answer: (body: { play: string; first_answer: FirstAnswer; tries: number; outcome: string; presented_at: string; answered_at: string }) =>
    post<{ right: boolean }>('api/answer', body),
}
