// The Worker reads journeys and judges answers as Flashtap does: tests/fixtures/player-journey.json holds journeys
// Flashtap made and its verdicts on answers to a round of every mechanic (tests/unit/test_journey.py writes it).
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { judge, shapeOf, split, type FirstAnswer, type Journey, type Round } from '../src/journey'

export const fixture = JSON.parse(readFileSync(join(import.meta.dirname, '../../tests/fixtures/player-journey.json'), 'utf-8')) as {
  journeys: Journey[]
  judged: { round: Round; answers: { first_answer: FirstAnswer; right: boolean | null }[] }[]
}

describe('journeys', () => {
  it('judges a first answer as Flashtap does, for every mechanic', () => {
    for (const { round, answers } of fixture.judged) {
      for (const a of answers) {
        if (a.right === null) expect(() => judge(round, a.first_answer), round.mechanic).toThrow()
        else expect(judge(round, a.first_answer), round.mechanic).toBe(a.right)
      }
    }
    const tap = fixture.judged.find(j => j.round.mechanic === 'select_one')!.round
    expect(() => judge(tap, { placement: {} })).toThrow()
    const place = fixture.judged.find(j => j.round.mechanic === 'sort')!.round
    expect(() => judge(place, { option: 'x' })).toThrow('placement')
  })

  it('splits a journey into its rounds and the rest, with each topic shaped as the Python twin shapes it', () => {
    const [fresh, known] = fixture.journeys
    const { meta, rounds } = split(fresh)
    expect(meta.topics.map(t => t.mode)).toEqual(fresh.topics.map(t => t.mode))
    expect(rounds.length).toBe(fresh.topics.reduce((n, t) => n + t.steps.reduce((m, s) => m + s.rounds.length, 0), 0))
    expect(meta.topics[0].shape).toEqual({ start: fresh.topics[0].start, rounds: fresh.topics[0].steps.map(s => s.rounds.length) })
    // a review topic has rounds at its own step only, so the steps below it have none
    const review = known.reviews.find(t => t.start > 0)!
    expect(shapeOf(review).rounds).toEqual([...Array(review.start).fill(0), review.steps[0].rounds.length])
    expect(split(known).rounds.some(r => r.review)).toBe(true)
    expect(() => split({ ...fresh, format: 'other' as Journey['format'] })).toThrow('not a journey')
    expect(() => split({ ...fresh, topics: [] })).toThrow('at least one topic')
  })
})
