// What `GET /api/v1/stories` and `GET /api/v1/stories/{id}` answer, for two invented stories: one with three candidates (a draft, an
// edit and a hand edit, the edit the machine's best) and a pick still to make, one already chosen. Fiction only: no real person, no child.
import type { CandidateOut, StoryDetail, StoryRow } from '../api'

const score = (id: number, total: number, issues: Record<string, unknown>[] = []) => ({
  id,
  weights: 'v1',
  total,
  parts: { key_facts: 1, vocabulary: 0.8, narrative: total, distractors: 0.7 },
  computed: { key_facts: 1, vocabulary: 0.8 },
  judged: { narrative: total, distractors: 0.7 },
  judge_role: 'judge-story',
  judged_ok: true,
  issues,
  at: 1,
})

const story = (sentence: string) => ({
  title: 'The Red Hen',
  paragraphs: ['The hen had a seed.', sentence],
  questions: [{ id: 'q1', kind: 'detail', skill: 'detail', prompt: 'What did the hen have?', choices: ['a seed', 'a bag'], key: 'a seed', evidence: [1] }],
})

export const candidates: CandidateOut[] = [
  { id: 1, run: 1, round: 0, parent: null, source: 'draft', story: story('She put it in a pot.'), patch: null, patch_errors: [], score: score(1, 0.72, [{ where: 'story', severity: 'minor', type: 'hard-word', detail: 'The word pot may be new to some.', fix: 'Say tin.' }]), at: 1 },
  { id: 2, run: 1, round: 1, parent: 1, source: 'edit', story: story('She put it in a tin.'), patch: { changes: [] }, patch_errors: [], score: score(2, 0.81), at: 2 },
  { id: 3, run: null, round: 2, parent: 2, source: 'manual', story: story('She put it in a tin on the shelf.'), patch: null, patch_errors: [], score: { ...score(3, 0.6), judged_ok: false, judged: {} }, at: 3 },
]

const row = (id: string, title: string, over: Partial<StoryRow> = {}): StoryRow => ({ id, title, band: 'first-words', status: 'draft', chosen: null, auto: 2, best: 2, candidates: 3, needs_review: true, at: 1, updated: 2, ...over })

export const storyRows: StoryRow[] = [
  row('red-hen', 'The Red Hen'),
  row('bell', 'The Bell', { status: 'approved', chosen: 2, needs_review: false, candidates: 2 }),
]

export const storyDetail = (id: string): StoryDetail | undefined => {
  const r = storyRows.find(x => x.id === id)
  return r && { ...r, spec: { title: r.title, level: { id: 'start', name: 'listening only, short sentences, early words' }, language: 'en-GB' }, candidate_list: candidates.slice(0, r.candidates), runs: [{ id: 1, n: 1, status: 'done', cost: 0, at: 1 }] }
}
