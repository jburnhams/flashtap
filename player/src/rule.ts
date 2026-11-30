// The step rule (docs/player.md "The step rule"): the Worker's copy of src/flashtap/player/rule.py, step for step, so
// what Flashtap's rehearsal and tests say the player will do is what it does. Both are walked through
// tests/fixtures/step-rule.json (player/tests/rule.test.ts here, tests/unit/test_step_rule.py there); a change to one
// is a change to both, and the fixture is rewritten from the Python with UPDATE_FIXTURES=1.
//
// A Walk is plain data (`WalkState`), kept in D1 between requests as JSON, so every function here takes the state and
// changes it in place: no class to rebuild from a row.

/** The rule's numbers, set per learner each night and carried in the journey (`Rule` in rule.py). */
export type Rule = {
  up_after: number
  down_after: number
  topic_rounds: number
  top_right: number
  skip_wrong: number
  skip_window: number
  review_every: number
  order: 'in_order' | 'shuffled'
}

/** A topic as the rule sees it: where it starts and how many rounds each step has (`Shape`). */
export type Shape = { start: number; rounds: readonly number[] }

/** The next round to show (`Play`). */
export type Play = { topic: number; review: boolean; step: number; index: number; repeat: boolean }

export type MoveKind = 'step_up' | 'step_down' | 'topic_done' | 'skip' | 'restart' | 'repeat'

/** A move on the path (`Moved`); topic -1 for a restart, which concerns them all. */
export type Moved = { kind: MoveKind; topic: number; step_from: number | null; step_to: number | null }

/** Everything the Worker keeps between rounds (`Walk`'s fields). */
export type WalkState = {
  seed: number
  order: number[]
  at: number
  passes: number
  step: number
  right_run: number
  wrong_run: number
  rounds: number
  top_right: number
  lowest: boolean[]
  since_review: number
  next_review: number
  ended: Record<string, number>
  skipped: number[]
  shown: Record<string, number>
  pending: Play | null
}

export type Walk = { topics: readonly Shape[]; reviews: readonly Shape[]; rule: Rule; state: WalkState }

const top = (s: Shape) => s.rounds.length - 1

/** `n` draws in [0, 1) from mulberry32 seeded with `seed`: the numbers `_mulberry32` gives in Python. */
export function mulberry32(seed: number, n: number): number[] {
  const out: number[] = []
  let a = seed >>> 0
  for (let i = 0; i < n; i++) {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    out.push(((t ^ (t >>> 14)) >>> 0) / 4294967296)
  }
  return out
}

/** Fisher-Yates over `items` with mulberry32(`seed`), from the last place down (`shuffle`). */
export function shuffle(items: readonly number[], seed: number): number[] {
  const out = [...items]
  const draws = mulberry32(seed, out.length)
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(draws[out.length - 1 - i] * (i + 1))
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

/** A walk at the start of a journey: its first topic entered. */
export function start(topics: readonly Shape[], reviews: readonly Shape[], rule: Rule, seed = 0): Walk {
  if (!topics.length) throw new Error('a journey needs at least one topic')
  const state: WalkState = {
    seed, order: topics.map((_, i) => i), at: 0, passes: 0, step: 0, right_run: 0, wrong_run: 0, rounds: 0, top_right: 0,
    lowest: [], since_review: 0, next_review: 0, ended: {}, skipped: [], shown: {}, pending: null,
  }
  const w = { topics, reviews, rule, state }
  enter(w)
  return w
}

/** The topic being played. */
export const topicOf = (w: Walk) => w.state.order[w.state.at]

function enter(w: Walk) {
  const s = w.state
  const topic = topicOf(w)
  const t = w.topics[topic]
  const ended = s.ended[topic]
  if (s.passes === 0 || ended === undefined) s.step = t.start
  else if (s.skipped.includes(topic)) s.step = ended
  else s.step = Math.min(top(t), ended + 1)
  s.right_run = s.wrong_run = s.rounds = s.top_right = 0
  s.lowest = []
}

/** The next round to show, and the moves showing it makes (a `repeat`). */
export function next(w: Walk): [Play, Moved[]] {
  const s = w.state
  const review = w.rule.review_every > 0 && w.reviews.length > 0 && s.since_review >= w.rule.review_every
  let topic: number, step: number, made: number
  if (review) {
    topic = s.next_review % w.reviews.length
    step = w.reviews[topic].start
    made = w.reviews[topic].rounds[step]
  } else {
    topic = topicOf(w)
    step = s.step
    made = w.topics[topic].rounds[step]
  }
  if (!(made >= 1)) throw new Error(`${review ? 'review ' : ''}topic ${topic} has no rounds at step ${step}`)
  const key = `${review ? 1 : 0}:${topic}:${step}`
  const n = s.shown[key] ?? 0
  s.shown[key] = n + 1
  const play: Play = { topic, review, step, index: n % made, repeat: n >= made }
  s.pending = play
  return [play, play.repeat ? [{ kind: 'repeat', topic: review ? -1 : topic, step_from: step, step_to: step }] : []]
}

/** Takes the first answer to the round `next` gave, and returns the moves it leads to, in order. */
export function answer(w: Walk, right: boolean): Moved[] {
  const s = w.state
  const play = s.pending
  if (play === null) throw new Error('answer comes after next')
  s.pending = null
  if (play.review) {
    s.since_review = 0
    s.next_review += 1
    return []
  }
  s.since_review += 1
  s.rounds += 1
  const moves: Moved[] = []
  const topic = topicOf(w)
  const t = w.topics[topic]
  const was = s.step
  if (right) {
    s.right_run += 1
    s.wrong_run = 0
    if (was === top(t)) s.top_right += 1
  } else {
    s.right_run = 0
    s.wrong_run += 1
  }
  if (was === 0) s.lowest = [...s.lowest, right].slice(-w.rule.skip_window)
  if (s.right_run >= w.rule.up_after && s.step < top(t)) s.step += 1
  else if (s.wrong_run >= w.rule.down_after && s.step > 0) s.step -= 1
  if (s.step !== was) {
    moves.push({ kind: s.step > was ? 'step_up' : 'step_down', topic, step_from: was, step_to: s.step })
    s.right_run = s.wrong_run = 0
    s.lowest = []
  }
  if (was === 0 && s.step === 0 && s.lowest.filter(x => !x).length >= w.rule.skip_wrong) {
    moves.push({ kind: 'skip', topic, step_from: 0, step_to: 0 })
    if (!s.skipped.includes(topic)) s.skipped.push(topic)
    moves.push(...leave(w))
  } else if (s.rounds >= w.rule.topic_rounds || s.top_right >= w.rule.top_right) {
    moves.push({ kind: 'topic_done', topic, step_from: s.step, step_to: s.step })
    s.skipped = s.skipped.filter(x => x !== topic)
    moves.push(...leave(w))
  }
  return moves
}

function leave(w: Walk): Moved[] {
  const s = w.state
  s.ended[topicOf(w)] = s.step
  s.at += 1
  const moves: Moved[] = []
  if (s.at >= s.order.length) {
    s.passes += 1
    s.at = 0
    const ordered = w.topics.map((_, i) => i)
    s.order = w.rule.order === 'shuffled' ? shuffle(ordered, s.seed + s.passes) : ordered
    moves.push({ kind: 'restart', topic: -1, step_from: null, step_to: null })
  }
  enter(w)
  return moves
}
