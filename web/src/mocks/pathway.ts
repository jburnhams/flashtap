// What `GET /api/v1/pathway` answers, cut down from the real outline to two bands and a few kinds the mock server has
// rounds for, so the Pathway screen's stories and screenshots stay short. The jsdom tests and the server's own tests
// (tests/unit/test_teacher.py) read the same fields.
import type { Outline } from '../api'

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
