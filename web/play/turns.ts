// What happens when a tile is tapped, as plain functions so they are tested without a screen.

import type { Place, Round } from './round'

export interface Turn {
  /** Ids tapped so far, in order. */
  tapped: string[]
}

export type Outcome = 'playing' | 'right' | 'missed'

/** The words around a reply that vary (src/talk.ts): each is asked for only when it is said, so a pool moves on only
 * when one of its lines is used. */
export type Words = { right: () => string; retry: () => string; missed: () => string }

/** What Play said before there was talk: "Yes!", "Try again." and nothing before the answer. */
export const PLAIN: Words = { right: () => 'Yes!', retry: () => 'Try again.', missed: () => '' }

// Every right reply a round carries opens "Yes!" (src/flashtap/kinds): the talk's cheer takes its place.
const cheer = (said: string, words: Words) => (said.startsWith('Yes!') ? `${words.right()}${said.slice(4)}` : said)
const join = (...parts: string[]) => parts.filter(Boolean).join(' ')

/** Where a round stands after `turn`: right once the answer is tapped, missed once the tries run out without it. */
export function outcome(round: Pick<Round, 'answer' | 'tries' | 'experiment'>, turn: Turn): Outcome {
  if (turn.tapped.includes(round.answer)) return 'right'
  if (round.experiment && turn.tapped.length > 0) return 'missed' // a thing is dropped in the tank once: the run has been seen, so a second guess would be made after it
  if (round.tries !== null && turn.tapped.length >= round.tries) return 'missed'
  return 'playing'
}

/** What a run of timed taps says (0.102.0: Tap the beat): "steady" when at least three beats in four were hit, else "early" or
 * "late" by which way the taps lay on average, each against the beat nearest to it (a tap far off still has a direction, though
 * `scoreTaps` gives it no offset; no tap at all is late). `scored` is strata-react's `scoreTaps`, `taps` the times it scored. */
export function beatVerdict(scored: readonly { hit: boolean }[], taps: readonly number[], pulse: number): 'steady' | 'early' | 'late' {
  if (scored.filter(s => s.hit).length >= Math.ceil(scored.length * 0.75)) return 'steady'
  const mean = taps.reduce((sum, t) => sum + (t - Math.round(t / pulse) * pulse), 0) / (taps.length || 1)
  return mean < 0 ? 'early' : 'late'
}

/** What to say after the last tap: the option's own sentence, then, when the round is missed, where the answer was. */
export function feedback(round: Round, turn: Turn, words: Words = PLAIN): string {
  const last = round.options.find(o => o.id === turn.tapped.at(-1))
  if (!last) return round.say
  const state = outcome(round, turn)
  if (state === 'missed') {
    const right = round.options.find(o => o.correct)
    if (!right) return last.feedback
    // A round may say where its answer was itself (Same letter: its name and sound); else it is named by its word
    const reveal = right.reveal || `The right one was ${/^\d+$/.test(right.word) ? right.word : `the ${right.word}`}.`
    return join(last.feedback, words.missed(), reveal)
  }
  return state === 'playing' ? join(last.feedback, words.retry()) : cheer(last.feedback, words)
}

// Placing rounds (give a number, order, match, sort): the learner arranges pieces, then checks.

/** Where each piece is: piece id to place id; a piece with no entry is in the pile. */
export type Placement = Readonly<Record<string, string | undefined>>

const inside = (placement: Placement, place: string) => Object.keys(placement).filter(k => placement[k] === place)

/** Whether a place holds exactly what it should: `holds` pieces, all of them ones it takes. */
export function placeRight(place: Place, placement: Placement) {
  const here = inside(placement, place.id)
  return here.length === place.holds && here.every(k => place.takes.includes(k))
}

/** The arrangement answers the round when every place is right (src/flashtap/mechanics.py `arranged_right`). */
export function arrangedRight(round: Pick<Round, 'places'>, placement: Placement) {
  return round.places.every(p => placeRight(p, placement))
}

/** The right arrangement: each place filled with the first pieces it takes. Shown once the checks run out. */
export function solution(round: Pick<Round, 'places'>): Placement {
  return Object.fromEntries(round.places.flatMap(p => p.takes.slice(0, p.holds).map(k => [k, p.id])))
}

/** Where a placing round stands after `checks` checks, the last of which was `right` or not. */
export function placeOutcome(round: Pick<Round, 'tries'>, checks: number, right: boolean): Outcome {
  if (right) return 'right'
  if (round.tries !== null && checks >= round.tries) return 'missed'
  return 'playing'
}

/** What to say after a check. Giving a number says how many were given, the skill being stopping at the number. */
export function placeFeedback(round: Round, placement: Placement, checks: number, words: Words = PLAIN): string {
  if (arrangedRight(round, placement)) return cheer(round.done_feedback, words)
  const missed = placeOutcome(round, checks, false) === 'missed'
  let said = round.miss ? join('Not yet.', round.miss) : 'Not yet.'
  if (round.mechanic === 'give_n') {
    const basket = round.places[0]
    const given = inside(placement, basket.id).length
    said = `You put ${given} in ${basket.word}. ${given > basket.holds ? 'That’s too many.' : 'That’s not enough.'}`
  }
  return missed ? join(said, words.missed(), 'Here is the answer.') : join(said, words.retry())
}

/** Several words, as Missing day and Missing month show their run ("Friday, Saturday, ?, Monday", 0.32.0): drawn as a
 * title, as a run of words at the picture step would fill the screen. A number run ("4 5 ? 7") or one word is not. */
/** How a run's gap is said as Play reads the run (voice.py `RUN_GAP_SAID`, so the voice build makes it). */
export const RUN_GAP_SAID = 'missing'
/** A run as it is said: "4, 5, missing, 7, 8". */
export const runSaid = (run: readonly string[]) => run.map(p => (p === '?' ? RUN_GAP_SAID : p)).join(', ')

export const isWordRun = (show: string) => /\p{L}{2}/u.test(show) && show.includes(', ')
