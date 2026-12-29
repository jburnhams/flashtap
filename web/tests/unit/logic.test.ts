import { readFileSync } from 'node:fs'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { colorSchemeScript } from 'strata-react'
import { exportUrl, isMode, PLACE_MECHANICS } from '../../src/api'
import { rounds } from '../../src/mocks/fixtures'
import { roundFor } from '../../src/mocks/handlers'
import { foxProfile } from '../../src/mocks/learners'
import { transferNote } from '../../src/transfer'
import type { SkillReport } from '../../src/api'
import { arrangedRight, feedback, isWordRun, outcome, placeFeedback, placeOutcome, placeRight, solution } from '../../play/turns'

describe('api helpers', () => {
  it('builds the export link under the base and knows the modes', () => {
    expect(exportUrl('ab12')).toBe('/api/learners/ab12/export')
    expect(isMode('letters')).toBe(true)
    expect(isMode('spelling')).toBe(false)
    expect(isMode(null)).toBe(false)
  })
})

describe('a round in play', () => {
  const cow = rounds.matching

  it('is right once the answer is tapped, and says so', () => {
    const turn = { tapped: ['pig', 'cow'] }
    expect(outcome(cow, turn)).toBe('right')
    expect(feedback(cow, turn)).toBe('Yes! You found the cow.')
  })

  it('asks to try again after a wrong tap while tries remain', () => {
    expect(outcome(cow, { tapped: ['pig'] })).toBe('playing')
    expect(feedback(cow, { tapped: ['pig'] })).toBe('No, that’s a pig. Try again.')
    expect(outcome({ ...cow, tries: 2 }, { tapped: ['pig'] })).toBe('playing')
  })

  it('is missed when the tries run out, and names the answer', () => {
    const one = { ...cow, tries: 1 }
    expect(outcome(one, { tapped: ['duck'] })).toBe('missed')
    expect(feedback(one, { tapped: ['duck'] })).toBe('No, that’s a duck. The right one was the cow.')
    expect(feedback({ ...rounds.counting, tries: 1 }, { tapped: ['n5'] })).toBe('No, that’s 5. The right one was 3.')
  })

  it('says the answer as the round says it, where it says one: Same letter names the letter', () => {
    const letter = { ...rounds.same_letter, tries: 1 }
    expect(feedback(letter, { tapped: ['letter_m'] })).toBe("No, that's m. The right one was d.")
    expect(feedback(letter, { tapped: ['letter_d'] })).toBe("Yes! That's d.")
    expect(feedback(letter, { tapped: [] })).toBe('Find the same letter: d.')
  })

  it('says what the round says before any tap, which may not be what it prints', () => {
    expect(feedback(cow, { tapped: [] })).toBe('Find the cow.')
    expect(feedback(rounds.listen, { tapped: [] })).toBe('dog. Which letter does dog start with?')
  })

  it('says only the tap on a malformed round with no right option', () => {
    const none = { ...cow, tries: 1, options: cow.options.map(o => ({ ...o, correct: false })) }
    expect(feedback(none, { tapped: ['pig'] })).toBe('No, that\u2019s a pig.')
  })
})

describe('an arrangement in play', () => {
  const give = rounds.give // 3 ducks from a pile of 5
  const sort = rounds.sort_sounds // bus and bell to b, dog and duck to d

  it('is right when every place holds exactly what it takes', () => {
    expect(arrangedRight(sort, { bus: 'sound_b', bell: 'sound_b', dog: 'sound_d', duck: 'sound_d' })).toBe(true)
    expect(arrangedRight(sort, { bus: 'sound_b', bell: 'sound_d', dog: 'sound_d', duck: 'sound_b' })).toBe(false)
    expect(arrangedRight(sort, { bus: 'sound_b', bell: 'sound_b', dog: 'sound_d' })).toBe(false) // duck still in the pile
    expect(placeRight(sort.places[0], { bus: 'sound_b', bell: 'sound_b' })).toBe(true)
  })

  it('takes any three ducks for three, and says how many were given when it is not', () => {
    expect(arrangedRight(give, { duck1: 'basket', duck4: 'basket', duck5: 'basket' })).toBe(true)
    const four = { duck1: 'basket', duck2: 'basket', duck3: 'basket', duck4: 'basket' }
    expect(placeFeedback(give, four, 1)).toBe('You put 4 in the basket. That’s too many. Try again.')
    expect(placeFeedback(give, { duck1: 'basket' }, 1)).toBe('You put 1 in the basket. That’s not enough. Try again.')
    expect(placeFeedback(give, solution(give), 1)).toBe('Yes! There are 3 ducks in the basket.')
  })

  it('is missed when the checks run out, and then the answer is shown', () => {
    const once = { ...sort, tries: 1 }
    expect(placeOutcome(once, 1, false)).toBe('missed')
    expect(placeOutcome(once, 1, true)).toBe('right')
    expect(placeOutcome(sort, 9, false)).toBe('playing')
    expect(placeFeedback(once, {}, 1)).toBe('Not yet. Here is the answer.')
    expect(placeFeedback(sort, {}, 1)).toBe('Not yet. Try again.')
    expect(placeFeedback({ ...sort, miss: 'It starts like cup.' }, {}, 1)).toBe('Not yet. It starts like cup. Try again.')
    expect(placeFeedback({ ...once, miss: 'It starts like cup.' }, {}, 1)).toBe('Not yet. It starts like cup. Here is the answer.')
    expect(solution(sort)).toEqual({ bus: 'sound_b', bell: 'sound_b', dog: 'sound_d', duck: 'sound_d' })
  })
})

describe('the mock server', () => {
  it('answers each mode with its fixed round, and Mixed with Matching', () => {
    expect(roundFor('letters').prompt).toBe('What starts with the letter D?')
    expect(roundFor('mixed')).toEqual(rounds.matching)
    expect(roundFor(null)).toEqual(rounds.matching)
  })

  it('keeps exactly one right option in every one-tap fixture and a solvable arrangement in every placing one', () => {
    for (const r of Object.values(rounds)) {
      if (PLACE_MECHANICS.includes(r.mechanic)) expect(arrangedRight(r, solution(r))).toBe(true)
      else expect(r.options.filter(o => o.correct).map(o => o.id)).toEqual([r.answer])
    }
  })
})

describe('index.html', () => {
  it('inlines Strata’s colour-scheme script, so a dark page does not flash light', () => {
    const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8')
    expect(html).toContain(colorSchemeScript())
  })
})

describe('transferNote', () => {
  const skill = (state: SkillReport['state'], transfer: SkillReport['transfer']) => ({ ...foxProfile.skills[0], state, transfer }) as SkillReport
  const t = { mode: 'which_group', name: 'Which group', tried: 0, right: 0, passed: false } as const
  it('says how the skill has done in its transfer kind, and nothing when there is nothing to say', () => {
    expect(transferNote(skill('independent', null))).toBe('')
    expect(transferNote(skill('independent', t))).toBe('Not yet checked in Which group')
    expect(transferNote(skill('emerging', t))).toBe('')
    expect(transferNote(skill('independent', { ...t, tried: 3, right: 2 }))).toBe('Which group: 2 of 3 right')
    expect(transferNote(skill('generalised', { ...t, tried: 2, right: 2, passed: true }))).toBe('Carries over: right in Which group')
  })
})

describe('isWordRun', () => {
  it('is a run of words, never one word or a run of numbers', () => {
    expect(isWordRun('Friday, Saturday, ?, Monday')).toBe(true)
    expect(isWordRun('?, February, March, April')).toBe(true)
    expect(isWordRun('Sunday')).toBe(false)
    expect(isWordRun('YELLOW')).toBe(false)
    expect(isWordRun('4 5 ? 7 8')).toBe(false)
  })
})

describe('index.html before the app draws', () => {
  const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8')

  /** Runs the inline reporter against a page that has or has not drawn, and gives what it sends. */
  function run(drawn: () => boolean) {
    const script = html.slice(0, html.indexOf('/src/main.tsx')).match(/<script>(\(function\(\)\{var sent[\s\S]*?)<\/script>/)![1]!
    const sent: Blob[] = []
    const on: Record<string, (e?: unknown) => void> = {}
    const capture: Record<string, unknown> = {}
    new Function('document', 'navigator', 'addEventListener', 'innerWidth', 'innerHeight', 'devicePixelRatio', 'location', script)(
      { querySelector: (s: string) => (s === '[data-starting]' && !drawn() ? {} : null) },
      { userAgent: 'test', sendBeacon: (url: string, body: Blob) => url === '/_events' && sent.push(body) },
      (type: string, fn: (e?: unknown) => void, c?: boolean) => { on[type] = fn; capture[type] = c }, 3840, 2160, 1, { pathname: '/flashtap/' },
    )
    const messages = () => Promise.all(sent.map(async b => JSON.parse(await b.text()).events[0].message as string))
    return { on, capture, messages }
  }

  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('says it is starting', () => expect(html).toContain('data-starting'))

  it('reports once, with the file that failed, a page not drawn after 15 s', async () => {
    const page = run(() => false)
    expect(page.capture.error).toBe(true)   // a script's load error does not bubble
    page.on.error!({ target: { src: 'http://x/assets/index-abc.js' } })
    vi.advanceTimersByTime(15000)
    page.on.pagehide!()
    expect(await page.messages()).toEqual(['page never drew (after 15 s, failed to load index-abc.js) at 3840x2160 @1'])
  })

  it('reports a page left after 3 s of waiting, not sooner', async () => {
    const page = run(() => false)
    page.on.pagehide!()
    expect(await page.messages()).toEqual([])
    vi.advanceTimersByTime(4000)
    page.on.pagehide!()
    expect((await page.messages())[0]).toContain('left while waiting')
  })

  it('sends nothing for a page that drew', async () => {
    const page = run(() => true)
    vi.advanceTimersByTime(15000)
    expect(await page.messages()).toEqual([])
  })
})
