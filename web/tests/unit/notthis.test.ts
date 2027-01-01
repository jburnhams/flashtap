import { describe, expect, it } from 'vitest'
import type { Next } from '../../src/api'
import { decisionFor } from '../../src/mocks/handlers'
import { fromSame } from '../../src/NotThis'

// The plan the mock plays: Counting, Give a number, a break.
const [counting, give, rest] = [decisionFor(0), decisionFor(1), decisionFor(2)] as [Next, Next, Next]
const template = (id: string): Next => ({ ...counting, round: null, template_round: { template_id: id } as Next['template_round'] })

describe('the round fetched ahead, after a Not this', () => {
  it('is stepped past only when it is a round from the same kind or template', () => {
    expect(fromSame(undefined, counting)).toBe(false) // nothing fetched yet
    expect(fromSame({ ...counting, id: 'x' }, counting)).toBe(true)
    expect(fromSame(give, counting)).toBe(false)
    expect(fromSame(rest, counting)).toBe(false) // a break is not a round
    expect(fromSame(template('odd_even'), template('odd_even'))).toBe(true)
    expect(fromSame(template('odd_even'), template('number_pyramid'))).toBe(false)
    expect(fromSame(template('odd_even'), counting)).toBe(false)
    expect(fromSame({ ...counting, round: null }, { ...counting, round: null })).toBe(false) // nothing to tell them by
  })
})
