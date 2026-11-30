// The Worker's step rule against its Python twin: every walk, draw and shuffle in tests/fixtures/step-rule.json, which
// tests/unit/test_step_rule.py writes from src/flashtap/player/rule.py.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { answer, mulberry32, next, shuffle, start, topicOf, type Rule, type Shape } from '../src/rule'

type Case = { name: string; rule: Rule; seed: number; topics: Shape[]; reviews: Shape[]; answers: boolean[]; expect: { play: unknown; moves: unknown[] }[] }
const fixture = JSON.parse(readFileSync(join(import.meta.dirname, '../../tests/fixtures/step-rule.json'), 'utf-8')) as {
  mulberry32: { seed: number; draws: number[] }[]
  shuffles: { seed: number; items: number[]; out: number[] }[]
  cases: Case[]
}

describe('the step rule walks as its Python twin does', () => {
  it.each(fixture.cases.map(c => [c.name, c] as const))('%s', (_, c) => {
    const w = start(c.topics, c.reviews, c.rule, c.seed)
    const got = c.answers.map(a => {
      const [play, before] = next(w)
      return { play, moves: [...before, ...answer(w, a)] }
    })
    expect(got).toEqual(c.expect)
  })

  it('draws and shuffles the same numbers', () => {
    for (const m of fixture.mulberry32) expect(mulberry32(m.seed, m.draws.length)).toEqual(m.draws)
    for (const s of fixture.shuffles) expect(shuffle(s.items, s.seed)).toEqual(s.out)
  })

  it('refuses what the twin refuses', () => {
    const rule = fixture.cases[0].rule
    expect(() => start([], [], rule)).toThrow('at least one topic')
    const w = start([{ start: 0, rounds: [0] }], [], rule)
    expect(() => answer(w, true)).toThrow('answer comes after next')
    expect(() => next(w)).toThrow('no rounds at step 0')
  })

  it('keeps its state as plain data, so a walk survives JSON between requests', () => {
    const rule = { ...fixture.cases[0].rule, up_after: 1, topic_rounds: 2 }
    const topics = [{ start: 0, rounds: [2, 2] }, { start: 0, rounds: [2] }]
    const w = start(topics, [], rule)
    next(w)
    answer(w, true)
    const again = { topics, reviews: [], rule, state: JSON.parse(JSON.stringify(w.state)) }
    next(again)
    expect(answer(again, true).map(m => m.kind)).toEqual(['topic_done'])
    expect(topicOf(again)).toBe(1)
  })
})
