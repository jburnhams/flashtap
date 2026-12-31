// What `GET /api/v1/pathway` answers, cut down from the real outline to two bands and a few kinds the mock server has
// rounds for, so the Pathway screen's stories and screenshots stay short. The jsdom tests and the server's own tests
// (tests/unit/test_teacher.py) read the same fields.
import type { Appraisal, Outline, Overlay, Placed } from '../api'
import { FOX, HARE, OWL } from './learners'

const steps = (...says: string[]) => says.map((s, level) => ({ level, says: s }))

export const outline: Outline = {
  bands: [
    {
      index: 0,
      title: 'First steps',
      opens: 'From the start',
      stops: [
        { mode: 'matching', name: 'Matching', description: 'Hear a word, tap its picture', mechanic: 'select_one', skill: 'language.vocabulary.receptive', title: 'Find the picture for a spoken word', needs: [], steps: steps('2 to pick from', '4 to pick from'), check: 'hear_find', check_name: 'Hear and find' },
      ],
    },
    {
      index: 1,
      title: 'First words and counting',
      opens: 'Opens once 67% of “First steps” is shown',
      stops: [
        { mode: 'counting', name: 'Counting', description: 'Count the things, tap the number', mechanic: 'select_one', skill: 'maths.counting.objects', title: 'Count a set of things', needs: [{ mode: 'matching', name: 'Matching', skill: 'language.vocabulary.receptive', title: 'Find the picture for a spoken word' }], steps: steps('numbers to 3, 2 to pick from', 'numbers to 5, 4 to pick from', 'numbers to 10, 4 to pick from'), check: 'which_group', check_name: 'Which group' },
        { mode: 'give', name: 'Give', description: 'Put the right number of things in the basket', mechanic: 'give_n', skill: 'maths.cardinality.give_n', title: 'Give a number of things', needs: [{ mode: 'counting', name: 'Counting', skill: 'maths.counting.objects', title: 'Count a set of things' }], steps: steps('numbers to 5'), check: null, check_name: null },
      ],
    },
  ],
}

const foxStanding: Placed['standing'] = { band: 1, band_title: 'First words and counting', shown: 3, taught: 64, steady: 'slowing', week: 18, recent_right: 14, recent_of: 20 }
const owlStanding: Placed['standing'] = { band: 0, band_title: 'First steps', shown: 0, taught: 64, steady: 'steady', week: 0, recent_right: 0, recent_of: 0 }

/** Where each mock learner stands, as `GET /api/v1/pathway/learners` answers: Fox has the first words shown and is
 * working at counting; Owl has not started. */
export const placed: Record<string, Placed> = {
  [FOX]: {
    learner_id: FOX,
    nickname: 'Fox',
    band: 1,
    marks: [
      { skill: 'language.vocabulary.receptive', state: 'independent', shown: true },
      { skill: 'maths.counting.objects', state: 'emerging', shown: false },
    ],
    steps: { matching: 1, counting: 0 },
    standing: foxStanding,
    looks: 1,
  },
  [OWL]: { learner_id: OWL, nickname: 'Owl', band: 0, marks: [], steps: {}, standing: owlStanding, looks: 0 },
  [HARE]: { learner_id: HARE, nickname: 'Hare', band: 0, marks: [], steps: {}, standing: { ...owlStanding, recent_right: 1, recent_of: 1 }, looks: 0 },
}

export const overlayOf = (ids: string[]): Overlay => ({ learners: ids.flatMap(id => (id in placed ? [placed[id]] : [])) })

/** `GET /api/v1/learners/{id}/appraisal`: Fox has played lately and has a mix-up to look at; Owl has not started. */
export const appraisals: Record<string, Appraisal> = {
  [FOX]: {
    learner_id: FOX,
    nickname: 'Fox',
    standing: foxStanding,
    items: [
      { tone: 'strength', skill: 'language.vocabulary.receptive', title: 'Find the picture for a spoken word', mode: 'matching', text: 'Right first time 10 of 10 on their own answers.' },
      { tone: 'working', skill: 'maths.counting.objects', title: 'Count a set of things', mode: 'counting', text: 'Seen 6 times and not yet steady: 4 of 6 right first time.' },
      { tone: 'gap', skill: 'maths.counting.objects', title: 'Count a set of things', mode: 'counting', text: 'May be counting one too many: 3 wrong answers were one more than the number shown. A hypothesis to check.' },
      { tone: 'watch', skill: 'language.vocabulary.receptive', title: 'Find the picture for a spoken word', mode: 'matching', text: 'Recent answers are slower than their own earlier ones. Speed is not a mark of the skill.' },
      { tone: 'next', skill: 'maths.cardinality.give_n', title: 'Give a number of things', mode: 'give', text: 'Open to them now.' },
    ],
    recent: [
      { event_id: 'e2', at: '2026-11-11T09:23:00Z', mode: 'counting', name: 'Counting', level: 1, right: false, tries: 2, seconds: 7.5, struck: false },
      { event_id: 'e1', at: '2026-11-11T09:22:00Z', mode: 'matching', name: 'Matching', level: 1, right: true, tries: 1, seconds: 2.1, struck: true },
    ],
    days: [
      { date: '2026-11-11', rounds: 12, right: 9, rushed: 1 },
      { date: '2026-11-10', rounds: 6, right: 5, rushed: 0 },
    ],
  },
  [OWL]: { learner_id: OWL, nickname: 'Owl', standing: owlStanding, items: [{ tone: 'next', skill: 'language.vocabulary.receptive', title: 'Find the picture for a spoken word', mode: 'matching', text: 'Open to them now.' }], recent: [], days: [] },
  // Played only long ago, in a round kind with no steps: nothing in the last two weeks, and no step to show.
  [HARE]: { learner_id: HARE, nickname: 'Hare', standing: { ...owlStanding, steady: 'steady', recent_right: 1, recent_of: 1 }, items: [], recent: [{ event_id: 'h1', at: '2026-11-04T16:10:00Z', mode: 'counting', name: 'Counting', level: null, right: true, tries: 1, seconds: 3, struck: false }], days: [] },
}
