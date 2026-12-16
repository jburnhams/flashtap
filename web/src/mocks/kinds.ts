// What `GET /api/v1/kinds/status` and `GET /api/v1/kinds/{mode}` answer, for the three kinds the mock server has rounds
// for: Matching and Counting live, Give a draft with nobody having played it. Writes change what the server holds
// (`mock.kinds`), so a test can publish a kind and see it published.
import type { KindDetail, KindStatus, KindStep } from '../api'

export const kindList: KindStatus[] = [
  { mode: 'matching', name: 'Matching', status: 'live', note: '5 or more right answers', right: 25, played: 31, steps: 2, mechanic: 'select_one' },
  { mode: 'counting', name: 'Counting', status: 'live', note: '', right: 40, played: 52, steps: 3, mechanic: 'select_one' },
  { mode: 'give', name: 'Give', status: 'draft', note: 'not yet reviewed', right: 0, played: 0, steps: 1, mechanic: 'give_n' },
]

const step = (level: number, says: string, more: Partial<KindStep> = {}): KindStep => ({ level, says, choices: 3, top: null, exposure_ms: null, peeks: 0, cue: null, heard: false, unaided: false, played: 0, first_right: 0, right: 0, missed: 0, left: 0, mean_tries: null, ...more })

export const kindDetails: Record<string, KindDetail> = {
  matching: {
    mode: 'matching', name: 'Matching', description: 'Hear a word, tap its picture', status: 'live', note: '5 or more right answers', changed_at: '2026-12-16T00:30:00Z', mechanic: 'select_one', version: 2,
    skills: [{ skill: 'language.vocabulary.receptive', role: 'primary' }], held_out: false, most_choices: 8, read_aloud: false, hover: true, has_cue: false,
    steps: [step(0, '2 to pick from', { choices: 2, played: 20, first_right: 18, right: 20, mean_tries: 1.1 }), step(1, '4 to pick from', { choices: 4, played: 11, first_right: 6, right: 9, missed: 1, left: 1, mean_tries: 1.8, heard: true, unaided: true, exposure_ms: 1500, peeks: 2 })],
    played: 31, learners: 2, first_played: '2026-11-23T09:00:00Z', last_played: '2026-12-14T17:00:00Z', by_hand: 4, by_engine: 27,
  },
  counting: {
    mode: 'counting', name: 'Counting', description: 'Count the things, tap the number', status: 'live', note: '', changed_at: null, mechanic: 'select_one', version: 1,
    skills: [{ skill: 'maths.counting.objects', role: 'primary' }, { skill: 'maths.number.recognise', role: 'secondary' }], held_out: true, most_choices: 8, read_aloud: true, hover: false, has_cue: true,
    steps: [step(0, 'numbers to 3, 2 to pick from'), step(1, 'numbers to 5, 4 to pick from'), step(2, 'numbers to 10, 4 to pick from')],
    played: 0, learners: 0, first_played: null, last_played: null, by_hand: 0, by_engine: 0,
  },
  give: {
    mode: 'give', name: 'Give', description: 'Put the right number of things in the basket', status: 'draft', note: 'not yet reviewed', changed_at: null, mechanic: 'give_n', version: 1,
    skills: [{ skill: 'maths.cardinality.give_n', role: 'primary' }], held_out: false, most_choices: 8, read_aloud: false, hover: false, has_cue: false,
    steps: [step(0, 'numbers to 5')],
    played: 0, learners: 0, first_played: null, last_played: null, by_hand: 0, by_engine: 0,
  },
}
