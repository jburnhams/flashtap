// A journey as Flashtap's sync pushes it (`flashtap-journey@1`, src/flashtap/player/journey.py), and what the Worker
// keeps of it. The shapes are Flashtap's own, generated from its OpenAPI schema into web/src/api.generated.ts (the
// journey route and the activity route there), so a change on the server is a type error here, not a surprise.
//
// The Worker splits a journey on arrival: its rounds go one to a row (so a request reads the one round it shows, not a
// few hundred kilobytes of JSON in a 10 ms CPU budget) and the rest is `Meta`.
import type { components } from '../../web/src/api.generated'
import { arrangedRight } from '../../web/play/turns'
import type { Shape } from './rule'

type S = components['schemas']
export type Journey = S['Journey']
export type Topic = S['Topic']
export type Round = S['Round']
export type FirstAnswer = S['FirstAnswer']
export type PlayerAttempt = S['PlayerAttempt']
export type PathEvent = S['PathEvent']
export type Activity = S['Activity']

/** A topic as the Worker keeps it: its kind, for the moves it logs, and its shape, for the rule. */
export type TopicMeta = { mode: Topic['mode']; shape: Shape }

/** A journey without its rounds. */
export type Meta = {
  id: string
  learner_id: string
  rule: Journey['rule']
  seed: number
  topics: TopicMeta[]
  reviews: TopicMeta[]
  talk: Journey['talk']
  clips: Journey['clips']['files']
}

/** A topic's shape, as `Topic.shape` makes it in Python: made rounds at every step from 0, none where it has no step. */
export function shapeOf(t: Topic): Shape {
  const counts = new Map(t.steps.map(s => [s.level, s.rounds.length]))
  const top = Math.max(...counts.keys())
  return { start: t.start, rounds: Array.from({ length: top + 1 }, (_, i) => counts.get(i) ?? 0) }
}

/** A row for every made round, and the rest. */
export function split(j: Journey): { meta: Meta; rounds: { review: boolean; topic: number; step: number; idx: number; body: Round }[] } {
  if (j.format !== 'flashtap-journey@1') throw new Error(`not a journey this player reads: ${String(j.format)}`)
  if (!j.topics.length) throw new Error('a journey needs at least one topic')
  const rounds = [false, true].flatMap(review =>
    (review ? j.reviews : j.topics).flatMap((t, topic) => t.steps.flatMap(s => s.rounds.map((body, idx) => ({ review, topic, step: s.level, idx, body })))),
  )
  const metaOf = (t: Topic): TopicMeta => ({ mode: t.mode, shape: shapeOf(t) })
  return {
    meta: { id: j.id, learner_id: j.learner_id, rule: j.rule, seed: j.seed, topics: j.topics.map(metaOf), reviews: j.reviews.map(metaOf), talk: j.talk, clips: j.clips.files },
    rounds,
  }
}

/** Whether `first` answers `round` rightly, as Flashtap judges it (`store.first_right`); an error for an answer the
 * round does not have, which Flashtap would refuse too. */
export function judge(round: Round, first: FirstAnswer): boolean {
  const placing = ['give_n', 'sequence', 'match_pairs', 'sort'].includes(round.mechanic)
  if (placing) {
    const placement = first.placement
    if (!placement || first.option != null) throw new Error('a placing round is answered with a placement')
    const pieces = new Set(round.pieces.map(p => p.id))
    const places = new Set(round.places.map(p => p.id))
    if (!Object.entries(placement).every(([k, at]) => pieces.has(k) && places.has(at))) throw new Error('the placement names a piece or place this round does not have')
    return arrangedRight(round, placement)
  }
  if (first.placement != null || !round.options.some(o => o.id === first.option)) throw new Error("the first answer is not one of this round's options")
  return first.option === round.answer
}
