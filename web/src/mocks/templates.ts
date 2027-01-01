// Sample DB-backed template fixtures for tests (`number_pyramid` draft with 2 versions and `science_plant_parts` live).
// Not loaded into `mock.templates` by default so existing legacy Kinds tests keep their exact counts and snapshots.
import type { TemplateRoundOut, TemplateSummary, TemplateVersionOut, VerificationReport } from '../api'

export const samplePyramidVersions: TemplateVersionOut[] = [
  {
    template_id: 'number_pyramid',
    version: 2,
    content_hash: '720583787ac4442e96ace26e441dbb21f7de42039fa40e2fbbfa60f86a9a544f',
    author: 'strata-agent',
    author_run_id: 'run-42',
    created_at: '2026-12-20T12:00:00Z',
    review_summary: {
      ok: true,
      mode: 'draft',
      content_hash: '720583787ac4442e96ace26e441dbb21f7de42039fa40e2fbbfa60f86a9a544f',
      snapshots: { curriculum_bundle: 'c4f19af5146541f4' },
      errors: 0,
      warnings: 1,
      issue_codes: ['small_range'],
    },
    spec: {
      id: 'number_pyramid',
      title: 'Number pyramid',
      description: 'Fill in each missing brick so it equals the two bricks below.',
      mechanics: { interaction: 'encode_compose', scoring: 'verifier_check' },
      curriculum: { skills: [{ skill: 'maths.number.add_sub.add_within_20', role: 'primary' }] },
      steps: [
        { id: 'step_0', label: 'Three rows up to 10', choices: 2, params: {} },
        { id: 'step_1', label: 'Three rows up to 20', choices: 2, params: {} },
      ],
    },
  },
  {
    template_id: 'number_pyramid',
    version: 1,
    content_hash: '1111111111111111111111111111111111111111111111111111111111111111',
    author: 'human',
    author_run_id: null,
    created_at: '2026-12-19T10:00:00Z',
    review_summary: null,
    spec: {
      id: 'number_pyramid',
      title: 'Number pyramid',
      description: 'Fill in each missing brick so it equals the two bricks below.',
      mechanics: { interaction: 'encode_compose', scoring: 'verifier_check' },
      curriculum: { skills: [{ skill: 'maths.number.add_sub.add_within_20', role: 'primary' }] },
      steps: [{ id: 'step_0', label: 'Three rows up to 10', choices: 2, params: {} }],
    },
  },
]

export const sampleScienceVersions: TemplateVersionOut[] = [
  {
    template_id: 'science_plant_parts',
    version: 1,
    content_hash: '2222222222222222222222222222222222222222222222222222222222222222',
    author: 'human',
    author_run_id: null,
    created_at: '2026-12-18T09:00:00Z',
    review_summary: {
      ok: true,
      mode: 'publish',
      errors: 0,
      warnings: 0,
      issue_codes: [],
      snapshots: { curriculum_bundle: 'c4f19af5146541f4' },
    },
    spec: {
      id: 'science_plant_parts',
      title: 'Plant parts',
      description: 'Match each part of a plant to what it does.',
      mechanics: { interaction: 'select_one', scoring: 'option_match' },
      curriculum: { skills: [{ skill: 'science.biology.plant_parts', role: 'primary' }] },
      steps: [{ id: 'step_0', label: 'Common plant parts', choices: 3, params: {} }],
    },
  },
]

export const sampleTemplates: TemplateSummary[] = [
  {
    id: 'number_pyramid',
    status: 'draft',
    live_version: null,
    latest_version: 2,
    trial_version: null,
    trial_meta: null,
    note: 'awaiting publish check',
    updated_at: '2026-12-20T12:00:00Z',
  },
  {
    id: 'science_plant_parts',
    status: 'live',
    live_version: 1,
    latest_version: 1,
    trial_version: null,
    trial_meta: null,
    note: 'live science check',
    updated_at: '2026-12-18T09:00:00Z',
  },
]

export const samplePyramidRound: TemplateRoundOut = {
  template_id: 'number_pyramid',
  template_version: 2,
  candidate_key: 'number_pyramid',
  content_hash: '720583787ac4442e96ace26e441dbb21f7de42039fa40e2fbbfa60f86a9a544f',
  snapshots: { curriculum_bundle: 'c4f19af5146541f4' },
  seed: 7,
  level: 0,
  choices: 2,
  scoring: 'verifier_check',
  interaction: 'encode_compose',
  option_renderer: null,
  skills: [{ skill: 'maths.number.add_sub.add_within_20', role: 'primary' }],
  prompt: 'Fill in the missing numbers. Each brick is the two bricks below added together.',
  say: 'Fill in the missing numbers.',
  lead: [],
  hear: '',
  pictures: [],
  options: [],
  answer: '7,3,4',
  pieces: [],
  places: [],
  done_feedback: '',
  stimulus: {
    kind: 'number_pyramid',
    rows: [[null], [null, null], [2, 1, 3]],
    hidden: [[0, 0], [1, 0], [1, 1]],
  },
  read_aloud: false,
  say_on_hover: false,
  tries: 2,
}

export const sampleScienceRound: TemplateRoundOut = {
  template_id: 'science_plant_parts',
  template_version: 1,
  candidate_key: 'science_plant_parts',
  content_hash: '2222222222222222222222222222222222222222222222222222222222222222',
  snapshots: { curriculum_bundle: 'c4f19af5146541f4' },
  seed: 11,
  level: 0,
  choices: 3,
  scoring: 'option_match',
  interaction: 'select_one',
  option_renderer: null,
  skills: [{ skill: 'science.biology.plant_parts', role: 'primary' }],
  prompt: 'Which part of a plant drinks up water?',
  say: 'Which part of a plant drinks up water?',
  lead: [],
  hear: '',
  pictures: [],
  options: [
    { id: 'roots', label: 'roots', word: 'roots', picture: 'roots', correct: true, feedback: 'Yes! Roots drink water.', distractor: null, reveal: 'roots', caption: '', clock: null, fraction: null, drawing: null },
    { id: 'petal', label: 'petal', word: 'petal', picture: 'petal', correct: false, feedback: 'No, that is a petal.', distractor: 'other_part', reveal: null, caption: '', clock: null, fraction: null, drawing: null },
    { id: 'seed', label: 'seed', word: 'seed', picture: null, correct: false, feedback: 'No, that is a seed.', distractor: 'other_part', reveal: null, caption: '', clock: null, fraction: null, drawing: null },
  ],
  answer: 'roots',
  pieces: [],
  places: [],
  done_feedback: '',
  stimulus: {},
  read_aloud: false,
  say_on_hover: false,
  tries: null,
}

export const sampleVerifyPass: VerificationReport = {
  template_id: 'number_pyramid',
  content_hash: '720583787ac4442e96ace26e441dbb21f7de42039fa40e2fbbfa60f86a9a544f',
  mode: 'publish',
  ok: true,
  duration_ms: 12,
  issues: [],
  steps: [],
  snapshots: { curriculum_bundle: 'c4f19af5146541f4' },
  snapshot_pins: {},
}

export const sampleVerifyFail: VerificationReport = {
  template_id: 'number_pyramid',
  content_hash: '720583787ac4442e96ace26e441dbb21f7de42039fa40e2fbbfa60f86a9a544f',
  mode: 'publish',
  ok: false,
  duration_ms: 10,
  issues: [
    {
      code: 'missing_audio',
      severity: 'error',
      stage: 'assets',
      path: 'wording.prompt',
      message: 'No voice clip recorded for prompt.',
      hint: 'Record or generate the clip.',
      step: 0,
      seed: 3,
    },
  ],
  steps: [],
  snapshots: { curriculum_bundle: 'c4f19af5146541f4' },
  snapshot_pins: {},
}

/** One of strata-react's exercise boards, its row a phone's two lines: eight shapes shown and three to put in. */
export const samplePatternRound: TemplateRoundOut = {
  ...samplePyramidRound,
  template_id: 'pattern_continue',
  candidate_key: 'pattern_continue',
  skills: [{ skill: 'maths.algebra.patterns.repeating', role: 'primary' }],
  prompt: 'What comes next?',
  say: 'What comes next?',
  answer: 'pebble,triangle,triangle',
  stimulus: {
    kind: 'pattern_continue',
    mode: 'repeat',
    input: 'bank',
    instruction: 'What comes next?',
    rows: [{ shown: ['triangle', 'triangle', 'circle', 'triangle', 'triangle', 'circle', 'triangle', 'triangle'].map(shape => ({ token: shape, shape, colour: shape === 'circle' ? 'blue' : 'yellow' })), ask: 3 }],
    bank: [{ token: 'triangle', shape: 'triangle', colour: 'yellow' }, { token: 'circle', shape: 'circle', colour: 'blue' }],
  },
}

/** Another: two groups to compare, with a button for each answer. */
export const sampleCompareRound: TemplateRoundOut = {
  ...samplePyramidRound,
  template_id: 'comparison_count',
  candidate_key: 'comparison_count',
  skills: [{ skill: 'maths.counting.compare', role: 'primary' }],
  prompt: 'Which has more?',
  say: 'Which has more?',
  answer: '',
  stimulus: {
    kind: 'comparison_count', op: 'compare', direction: 'more', prompt: 'Which has more?', dimension: null, ids: [['a'], ['b']], difference: null, signs: [], require_all: false, where: null, target: null, choose: false,
    scene: [{ id: 'a', label: 'ducks', items: 3, magnitude: null, attributes: {} }, { id: 'b', label: 'fish', items: 5, magnitude: null, attributes: {} }],
  },
}
