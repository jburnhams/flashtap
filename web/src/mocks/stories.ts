// Invented stories for the Stories screen's mock server: nothing here names or describes a person. The red hen has three
// attempts (a draft, a model edit and a hand change the judge has not read) and a person's pick that is not the best one;
// the lost bag has one attempt and no pick; the blue boat is approved with the best attempt picked. The server's `chosen`,
// `auto` and `best` are attempt ids (src/flashtap/stories_api.py), so the screen finds scores in the attempts.
import type { CandidateOut, StoryDetail } from '../api'

const T = 1_765_000_000

const score = (id: number, total: number, computed: Record<string, number | null>, judged: Record<string, number | null>, judged_ok = true) => ({
  id,
  at: T + id,
  total,
  weights: 'v1',
  judge_role: 'judge-story',
  judged_ok,
  computed,
  judged,
  parts: {},
  issues: total < 0.8 ? [{ where: 'q1', severity: 'minor', type: 'answer_stated_outright', note: 'The text gives the answer away.' }] : [],
})

const text = (title: string, paragraphs: string[]) => ({
  title,
  paragraphs,
  questions: [{ id: 'q1', kind: 'detail', skill: 'detail', prompt: 'What did the hen have?', choices: ['a seed', 'a bag'], key: 'a seed', evidence: [1] }],
})

const attempt = (id: number, fields: Pick<CandidateOut, 'source' | 'parent' | 'round' | 'run'>, story: CandidateOut['story'], s: CandidateOut['score']): CandidateOut => ({ id, ...fields, patch: null, patch_errors: [], at: T + id, story, score: s })

const hen = [
  attempt(1, { source: 'draft', parent: null, round: 0, run: 1 }, text('The Red Hen', ['The hen had a seed.', 'She put it in a pot.']), score(1, 0.74, { key_facts: 1, length: 1, word_list: 0.6 }, { blind_answers: 1, level_fit: 0.5 })),
  attempt(2, { source: 'edit', parent: 1, round: 1, run: 1 }, text('The Red Hen', ['The hen had a seed.', 'She put it in a pot.', 'The pot was red.']), score(2, 0.88, { key_facts: 1, length: 1, word_list: 0.8 }, { blind_answers: 1, level_fit: 0.9 })),
  attempt(3, { source: 'manual', parent: 2, round: 0, run: null }, text('The Red Hen', ['The hen had a seed.', 'She put it in a red pot.']), score(3, 0.8, { key_facts: 1, length: 1, word_list: 0.9 }, { blind_answers: null, level_fit: null }, false)),
]
const bag = [attempt(4, { source: 'draft', parent: null, round: 0, run: 2 }, text('The Lost Bag', ['The duck lost a bag.']), score(4, 0.7, { key_facts: 1, length: 1, word_list: 0.5 }, { blind_answers: 1, level_fit: 0.4 }))]
const boat = [attempt(5, { source: 'draft', parent: null, round: 0, run: 3 }, text('The Blue Boat', ['The boat was blue.']), score(5, 0.9, { key_facts: 1, length: 1, word_list: 1 }, { blind_answers: 1, level_fit: 0.9 }))]

/** `chosen` is the person's pick, `best` the best-scoring attempt; a story needs a look when they differ or there is no pick. */
const detail = (id: string, band: string, status: string, list: CandidateOut[], chosen: number | null): StoryDetail => {
  const best = list.reduce((a, c) => (c.score!.total > a.score!.total ? c : a)).id
  return {
    id,
    title: list[0].story.title as string,
    spec: { id },
    band,
    status,
    at: T,
    updated: T + 9,
    chosen,
    auto: best,
    best,
    candidates: list.length,
    needs_review: chosen !== best,
    candidate_list: list,
    runs: [{ id: 1, at: T, n: 2, status: 'done', cost: 0 }],
  }
}

/** A story whose run has produced nothing yet (queued, or failed). */
const waiting: StoryDetail = { ...detail('long-walk', 'first_sentences', 'draft', bag, null), title: 'The Long Walk', chosen: null, auto: null, best: null, candidates: 0, needs_review: false, candidate_list: [], runs: [] }

export const storyDetails: Record<string, StoryDetail> = {
  'red-hen': detail('red-hen', 'early_words', 'review', hen, 1),
  'lost-bag': detail('lost-bag', 'first_sentences', 'draft', bag, null),
  'blue-boat': detail('blue-boat', 'early_words', 'approved', boat, 5),
  'long-walk': waiting,
}
