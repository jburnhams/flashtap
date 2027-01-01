// The FastAPI server's endpoints (src/flashtap/server/app.py) and their shapes. Reads go through
// strata-react's useLoad with the typed client below, which throws HttpError on a non-2xx answer; the
// screens never call fetch themselves. Every URL is built here, with the app's base in front, so the app
// works at the server's root and behind a reverse proxy at /<prefix>/.
import { createOutbox, createTypedApi, fetchJson, withBase, type Delivery } from 'strata-react'

// The shapes are generated from the server's OpenAPI schema (`api.generated.ts`, by strata-react's
// strata-api-types from `web/openapi.json`, which `flashtap openapi` writes), so they follow the Python
// models instead of being written again here. CI fails when either file is stale. What stays here is
// what the schema cannot say: the kinds of round as a list in their order, and the reporting states as
// a list ranked lowest first.
import type { paths as ApiPaths, Schema } from './api.generated'
// A round's own shapes are the shared play UI's (../play/round.ts), which both players draw from.
import type { Answered, Face, FirstAnswer, Listed, Made, Mechanic, Mode, Option, Piece, Place, Round, RoundDisplay, TakeAwayItem, TemplateRoundOut, TileGroup } from '../play/round'
export { isLesson, PLACE_MECHANICS } from '../play/round'
export type { Face, FirstAnswer, Listed, Made, Mechanic, Mode, Option, Piece, Place, Round, RoundDisplay, TakeAwayItem, TemplateRoundOut, TileGroup }

/** The kinds of round, as the server lists them (src/flashtap/mechanics.py `Mode`), Mixed last. */
// The kinds a grown-up picks from: the transfer kinds are left out, being held out of practice (0.13.0).
export const MODES = ['same_picture', 'same_colour', 'same_shape', 'same_letter', 'same_number', 'matching', 'colours', 'shapes', 'letters', 'counting', 'find_number', 'match_number', 'frames_and_numbers', 'how_many_more', 'odd_start', 'oo_sound', 'read_er', 'th_sound', 'story_answer', 'story_first', 'story_who', 'story_truefalse', 'story_gap', 'story_fix', 'story_clue', 'story_ordinal', 'story_feelings', 'story_notin', 'story_next', 'story_problem_fix', 'story_change', 'find_country', 'find_continent', 'seasons_ring', 'life_ring', 'make_tally', 'make_pictogram', 'steer_robot', 'robot_ends', 'make_mirror', 'mix_colours', 'predict_float', 'hear_higher', 'hear_louder', 'copy_rhythm', 'story_count', 'story_compare', 'story_order', 'story_route', 'story_cause', 'story_scene', 'story_sum', 'story_difference', 'missing', 'quick_look', 'listen', 'give', 'order', 'capitals', 'sort_sounds', 'sounds', 'days', 'missing_day', 'tomorrow', 'months', 'missing_month', 'clock_hours', 'clock_quarters', 'clock_fives', 'set_hours', 'set_quarters', 'set_fives', 'clock_digits', 'clock_minutes', 'later', 'how_long', 'time_facts', 'day_parts', 'day_order', 'twenty_four', 'roman_clock', 'halves', 'quarters', 'half_of', 'quarter_of', 'fair_share', 'more_fewer', 'bonds_5', 'bonds_10', 'doubles', 'odd_even', 'add', 'take_away', 'count_on', 'count_steps', 'number_words', 'sound_talk', 'blend_continuous', 'onset_rime', 'which_word', 'sound_position', 'beats', 'change_sound', 'capital_sound', 'double_letters', 'letter_name', 'next_letter', 'digraph_sounds', 'long_vowel_sounds', 'r_vowel_sounds', 'diphthong_sounds', 'centring_sounds', 'word_with_letters', 'two_sounds_letters', 'rhyme', 'count_sounds', 'read_word', 'tricky_words', 'longer', 'heavier', 'fuller', 'find_coin', 'worth_more', 'shapes_3d', 'turns', 'order_sizes', 'sort_in_two', 'ten_frame', 'rekenrek', 'number_bond', 'next_to', 'left_right', 'hop', 'tally_count', 'pictogram_most', 'pictogram_read', 'tens_ones', 'number_line', 'groups_of', 'sign', 'which_true', 'sum_gap', 'ten_more', 'count_none', 'two_parts', 'five_and', 'same_number_group', 'what_next', 'pay_exactly', 'opposite_of', 'read_cluster', 'count_cluster_sounds', 'read_long_word', 'spell_word', 'book_parts', 'lesson_detail_science_biology_animal_food_water', 'lesson_truefalse_science_biology_animal_food_water', 'lesson_gap_science_biology_animal_food_water', 'lesson_detail_science_biology_common_plants_and_structure', 'lesson_truefalse_science_biology_common_plants_and_structure', 'lesson_gap_science_biology_common_plants_and_structure', 'lesson_detail_science_biology_explore_senses', 'lesson_truefalse_science_biology_explore_senses', 'lesson_gap_science_biology_explore_senses', 'lesson_detail_science_biology_human_body_and_senses', 'lesson_truefalse_science_biology_human_body_and_senses', 'lesson_gap_science_biology_human_body_and_senses', 'lesson_detail_science_biology_living_dead_never_alive', 'lesson_truefalse_science_biology_living_dead_never_alive', 'lesson_gap_science_biology_living_dead_never_alive', 'lesson_detail_science_biology_plant_parts', 'lesson_truefalse_science_biology_plant_parts', 'lesson_gap_science_biology_plant_parts', 'lesson_detail_science_biology_plants_need_water_light', 'lesson_truefalse_science_biology_plants_need_water_light', 'lesson_gap_science_biology_plants_need_water_light', 'lesson_detail_science_earth_seasons', 'lesson_truefalse_science_earth_seasons', 'lesson_gap_science_earth_seasons', 'lesson_detail_science_earth_weather_observation', 'lesson_truefalse_science_earth_weather_observation', 'lesson_gap_science_earth_weather_observation', 'lesson_detail_science_eyfs_contrasting_environments_changes', 'lesson_truefalse_science_eyfs_contrasting_environments_changes', 'lesson_gap_science_eyfs_contrasting_environments_changes', 'lesson_detail_science_forces_early_push_pull', 'lesson_truefalse_science_forces_early_push_pull', 'lesson_gap_science_forces_early_push_pull', 'lesson_detail_science_forces_light_and_sound_early', 'lesson_truefalse_science_forces_light_and_sound_early', 'lesson_gap_science_forces_light_and_sound_early', 'lesson_detail_science_materials_name_everyday_materials', 'lesson_truefalse_science_materials_name_everyday_materials', 'lesson_gap_science_materials_name_everyday_materials', 'lesson_detail_science_materials_properties', 'lesson_truefalse_science_materials_properties', 'lesson_gap_science_materials_properties', 'mixed'] as const satisfies readonly Mode[]
// Every practice kind the server offers is playable. `rounds.DISABLED` holds the story kinds no story can build yet (scene, compare, cause): they are in the generated Mode type but not here, and not in the server's mode list.
export const PLAYABLE_MODES: readonly Mode[] = MODES
/** A saved default that is not a kind a grown-up can pick (a held-out kind set by `FLASHTAP_MODE`) plays as Mixed. */
export const activeMode = (m: Mode): Mode => (PLAYABLE_MODES.includes(m) ? m : 'mixed')
export const isMode = (v: string | null): v is Mode => (MODES as readonly (string | null)[]).includes(v)

/** `GET /api/settings`: the kind of round, and how many choices and tries, as numbers. */
export type PictureLibrary = Schema<'PictureLibrary'>
export type Settings = Schema<'FlashtapSettings'>
/** `GET /api/v1/kinds/status`: every kind with whether it is live or a draft, and how much it has been played. */
export type KindStatus = Schema<'KindStatus'>
/** `GET /api/v1/kinds/{mode}`: one kind for review, with how each step of it has gone. */
export type KindDetail = Schema<'KindDetail'>
export type KindStep = Schema<'KindStep'>
/** `GET /api/modes`: a kind of round and how it is answered. */
export type ModeInfo = Schema<'ModeInfo'>

/** An edge into or out of a skill, named by the other skill's title. */
export type EdgeRow = Schema<'EdgeRow'>
/** A skill from the content packs. `stages` are curriculum labels only: nothing is gated on them. */
export type SkillRow = Schema<'SkillRow'>
/** A curriculum statement from the bundle, with the titles of the skills it maps to. */
export type ObjectiveRow = Schema<'ObjectiveRow'>
export type PhonicsSetRow = Schema<'PhonicsSetRow'>
/** `GET /api/content`: the content packs flattened into rows (src/flashtap/content/summary.py). */
export type ContentSummary = Schema<'ContentSummary'>

/** A learner: a random id and a nickname, nothing else (AGENTS.md rule 8). */
export type LearnerRow = Schema<'LearnerRow'>
/** A learner's running score, all time: rounds whose first answer was right, and wrong. */
export type Score = Schema<'RunningScore'>
export type SkillState = Schema<'State'>
/** Derived reporting states (src/flashtap/learners/report.py), lowest first. Unobserved is not "not mastered". */
export const SKILL_STATES = ['unobserved', 'introduced', 'emerging', 'independent', 'generalised', 'retained'] as const satisfies readonly SkillState[]
/** One estimator's number for a skill: `bkt@3` P(known), or `rule@1` the share right of the last five. */
export type Estimate = Schema<'Estimate'>
export type SkillReport = Schema<'SkillReport'>
/** `GET /api/learners/{id}/profile`. */
export type Profile = Schema<'Profile'>
/** How quickly right first answers come on a skill (src/flashtap/learners/fluency.py); never part of its state. */
export type Fluency = Schema<'Fluency'>
/** A misconception as the learner's wrong taps stand (src/flashtap/learners/misconceptions.py): a hypothesis. */
export type MisconceptionReport = Schema<'MisconceptionReport'>
export type MisconceptionStatus = Schema<'MisconceptionStatus'>
/** `GET /api/learners/{id}/skills/{skill}/evidence`: one attempt as it bears on one skill, newest first. */
export type EvidenceRow = Schema<'EvidenceRow'>
/** `POST /api/attempts`: one round answered. The server rebuilds the round and judges `first_answer` itself. */
export type AttemptIn = Omit<Schema<'AttemptIn'>, 'first_answer'> & { first_answer: FirstAnswer }

/** What Play is asked for: a kind of round, or `next`, the adaptive engine choosing each one for the learner. */
export type PlayChoice = Mode | 'next'
export const isPlayChoice = (v: string | null): v is PlayChoice => v === 'next' || isMode(v)
/** `POST /api/v1/sessions`: a session the engine plans, with the settings it runs with. */
export type SessionInfo = Omit<Schema<'SessionInfo'>, 'resume'> & { resume?: (Omit<Schema<'Resume'>, 'next'> & { next: Next }) | null }
/** One of the two rounds a choice offers, with its picture and name for the learner. */
export type OfferOut = Omit<Schema<'OfferOut'>, 'round' | 'template_round'> & { round: Round | null; template_round?: TemplateRoundOut | null }
/** `POST /api/v1/sessions/{id}/next`: a round, a choice of two, an offered break or the end, with why
 * (src/flashtap/engine/policy.py). A choice's `round` is the picked offer's once it is picked. */
export type Next = Omit<Schema<'Next'>, 'round' | 'offers' | 'template_round'> & { round: Round | null; offers: OfferOut[] | null; template_round?: TemplateRoundOut | null }
/** A game offered before a decision's round, and where it is up to (src/flashtap/games.py). */
/** One round made ahead and still unplayed (src/flashtap/engine/tomorrow.py). */
export type MadeRow = Schema<'MadeRow'>
export type Rebuild = Schema<'RebuildOut'>
export type GameOut = Schema<'GameOut'>
/** `GET /api/v1/learners/{id}/games`: where a learner is in one game. */
export type GameStanding = Schema<'GameStanding'>
/** The three faces after a round: liked it, all right, did not. */
/** A grown-up's observation of one skill, labelled with who said it (src/flashtap/learners/evidence.py `Told`). */
export type Told = Schema<'Told'>
export type OverrideIn = Schema<'OverrideIn'>
/** How a learner engages, as hypotheses (src/flashtap/learners/engagement.py). */
export type Engagement = Schema<'Engagement'>
export type KindRow = Schema<'KindRow'>
export type Hypothesis = Schema<'Hypothesis'>

/** `GET /api/v1/learners/{id}/talk`: what may be said at each moment around a round, the learner's nickname filled in (src/talk.ts). */
export type TalkOut = Schema<'TalkOut'>
/** `GET /api/v1/voice`: the clip of each line that has one (line -> URL under the app's base), and every phonics sound. */
export type VoiceOut = Schema<'VoiceOut'>
/** A phonics sound: its letters, how the browser describes it, and its clip (made from IPA for a vowel, recorded for a consonant). */
export type SoundRow = Schema<'SoundRow'>

/** `GET /api/v1/pathway`: the bands in order, each kind of round on them with what it waits on and its steps (src/flashtap/engine/outline.py). */
export type Outline = Schema<'Outline'>
export type Band = Schema<'Band'>
export type Stop = Schema<'Stop'>
/** `GET /api/v1/pathway/learners?ids=`: each chosen learner's band, step per kind and skill states, to lay over the pathway (src/flashtap/engine/appraisal.py). */
export type Overlay = Schema<'Overlay'>
export type Placed = Schema<'Placed'>
/** `GET /api/v1/learners/{id}/appraisal`: where a learner is on the pathway, how play has gone lately, and a worded appraisal of their skills (src/flashtap/engine/appraisal.py). */
export type Appraisal = Schema<'Appraisal'>
export type AppraisalItem = Schema<'Item'>
export type Seen = Schema<'Seen'>

/** A story in the list (src/flashtap/stories_api.py): its band, status and best and chosen totals. */
export type StoryRow = Schema<'StoryRow'>
/** One story with every candidate and its latest score. */
export type StoryDetail = Schema<'StoryDetail'>
export type CandidateOut = Schema<'CandidateOut'>
export type StoryScore = Schema<'ScoreOut'>

/** A DB-backed round template and its immutable revisions (src/flashtap/templates/api.py). */
export type TemplateSummary = Schema<'TemplateSummary'>
/** Why a person edited or turned down a draft strata-agent wrote (src/flashtap/verdicts.py). */
export type VerdictReason = NonNullable<Schema<'PromoteTrialIn'>['verdict_reason']>
export type TemplateDetail = Schema<'TemplateDetail'>
export type TemplateVersionOut = Schema<'TemplateVersionOut'>
export type TemplateCheckIn = Schema<'TemplateCheckIn'>
export type TemplatePlayIn = Schema<'TemplatePlayIn'>
export type TemplateCheckOut = Schema<'TemplateCheckOut'>
export type TrialQueueOut = Schema<'TrialQueueOut'>
export type ActiveTrialOut = Schema<'ActiveTrialOut'>
export type QueuedTrialOut = Schema<'QueuedTrialOut'>
export type RefinementBriefOut = Schema<'RefinementBriefOut'>
export type VerificationReport = Schema<'VerificationReport'>
export type VerificationIssue = Schema<'VerificationIssue'>

/** A random 32-hex-digit id for an event or a session. Not `crypto.randomUUID`: that needs a secure context, and the
 * app is often served over plain http on a home network; `getRandomValues` works anywhere. */
export function newId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')
}

/** The endpoints, as paths under the server's root. Mock handlers (src/mocks/handlers.ts) match the same paths. */
export const paths = {
  pictureLibrary: '/api/pictures/library',
  health: '/api/health',
  settings: '/api/settings',
  modes: '/api/modes',
  round: '/api/round',
  rounds: '/api/rounds',
  content: '/api/content',
  learners: '/api/learners',
  attempts: '/api/attempts',
  sessions: '/api/v1/sessions',
  overrides: '/api/v1/learners',
  voice: '/api/v1/voice',
  pathway: '/api/v1/pathway',
  kinds: '/api/v1/kinds',
  templates: '/api/v1/templates',
  stories: '/api/v1/stories',
  games: '/api/v1/games',
  made: '/api/v1/made',
} as const

/** The query keys the screens share, so a write can invalidate every read it changes. */
export const keys = {
  settings: ['settings'],
  pictures: ['pictures'],
  modes: ['modes'],
  content: ['content'],
  round: (mode: Mode, visit: string) => ['round', mode, visit], // and the round's number in the visit (play/Rounds.tsx)
  session: (learner: string, visit: string) => ['session', learner, visit],
  next: (session: string, seq: number) => ['next', session, seq],
  learners: ['learners'],
  profile: (id: string) => ['learners', id, 'profile'],
  // Not under ['learners']: the shell refreshes those on every answer sent, and Play adds this visit's answers to the
  // score it read when the learner sat down (src/score.tsx), so reading it again mid-visit would count them twice.
  score: (id: string, visit: string) => ['score', id, visit],
  evidence: (id: string, skill: string) => ['learners', id, 'evidence', skill],
  voice: ['voice'],
  pathway: ['pathway'],
  kinds: ['kinds'],
  kind: (mode: string) => ['kinds', mode],
  templates: ['templates'],
  templateTrials: ['templates', 'trials'],
  template: (id: string) => ['templates', id],
  templateVersions: (id: string) => ['templates', id, 'versions'],
  templateRound: (id: string, version: number | null, level: number | null, seed: number) => ['templates', id, 'round', version, level, seed],
  // A teacher's example: a kind at a step, by seed (screens/PathwayScreen.tsx).
  example: (mode: Mode, level: number, seed: number) => ['example', mode, level, seed],
  overlay: (ids: string[]) => ['pathway', 'learners', ids],
  // Under ['learners'], so every answer sent refreshes it with the other reports.
  appraisal: (id: string) => ['learners', id, 'appraisal'],
  games: (id: string) => ['learners', id, 'games'],
  talk: (id: string) => ['learners', id, 'talk'],
  madeRounds: ['made', 'rounds'],
  rebuild: ['made', 'rebuild'],
  stories: ['stories'],
  story: (id: string) => ['stories', id],
} as const

// Every request goes through strata-react's typed client over the generated `paths`: it puts the app's base
// in front (the page's <base href>, which the server gives every page, so one build works at the root and
// behind a reverse proxy), sends JSON bodies, fills and escapes `{learner_id}`, and checks each path, body and
// answer against the schema. `fetchJson` underneath throws HttpError with the server's reason.
const http = createTypedApi<ApiPaths>()

export const api = {
  settings: () => http.get('/api/settings'),
  pictureLibrary: () => http.get('/api/pictures/library'),
  saveSettings: (s: Partial<Settings>) => http.put('/api/settings', { json: s }),
  modes: () => http.get('/api/modes'),
  // The server answers the kind actually played (never Mixed), which the schema's whole-enum `mode` cannot say.
  /** One exact round (a kind, a seed and a step), as the review kit's screenshots draw it (`/review/round`). */
  roundAt: (mode: Mode, seed: number, level: number | null, signal?: AbortSignal) =>
    http.get('/api/round', { query: level === null ? { mode, seed } : { mode, seed, level }, signal }) as Promise<Round>,
  round: (mode: Mode, signal?: AbortSignal) => http.get('/api/round', { query: { mode }, signal }) as Promise<Round>,
  /** Fresh rounds for the device to keep for when it cannot reach the server (src/reserve.ts). */
  rounds: (mode: Mode, count: number) => http.get('/api/rounds', { query: { mode, count } }) as Promise<Round[]>,
  content: () => http.get('/api/content'),
  pathway: () => http.get('/api/v1/pathway'),
  overlay: (ids: string[]) => http.get('/api/v1/pathway/learners', { query: { ids } }),
  appraisal: (id: string) => http.get('/api/v1/learners/{learner_id}/appraisal', { path: { learner_id: id } }),
  /** A round of a kind at a step of its difficulty, for a grown-up to see (the same round the engine would make). */
  example: (mode: Mode, level: number, seed: number, signal?: AbortSignal) => http.get('/api/round', { query: { mode, level, seed }, signal }) as Promise<Round>,
  kinds: () => http.get('/api/v1/kinds/status'),
  kind: (mode: Mode) => http.get('/api/v1/kinds/{mode}', { path: { mode } }),
  /** Publishes kinds (`live`) or takes them back to drafts, with a note on why. */
  setKinds: (modes: Mode[], status: 'live' | 'draft', note: string) => http.put('/api/v1/kinds/status', { json: { modes, status, note } }),
  /** DB-backed round templates (src/flashtap/templates/api.py). */
  templates: () => http.get('/api/v1/templates'),
  template: (id: string) => http.get('/api/v1/templates/{template_id}', { path: { template_id: id } }),
  templateVersions: (id: string) => http.get('/api/v1/templates/{template_id}/versions', { path: { template_id: id } }),
  templateRound: (id: string, query: { version?: number | null; level?: number | null; seed?: number }, signal?: AbortSignal) =>
    http.get('/api/v1/templates/{template_id}/round', { path: { template_id: id }, query, signal }),
  templateCheck: (id: string, body: TemplateCheckIn) => http.post('/api/v1/templates/{template_id}/check', { path: { template_id: id }, json: body }),
  templatePlay: (id: string, body: TemplatePlayIn) => http.post('/api/v1/templates/{template_id}/play', { path: { template_id: id }, json: body }),
  verifyTemplateVersion: (id: string, version: number, mode: 'draft' | 'publish') =>
    http.post('/api/v1/templates/{template_id}/versions/{version}/verify', { path: { template_id: id, version }, json: { mode } }),
  publishTemplate: (id: string, version: number, note = '', syncLegacy = false, reason: VerdictReason = '') =>
    http.post('/api/v1/templates/{template_id}/publish', { path: { template_id: id }, json: { version, note, sync_legacy: syncLegacy, verdict_reason: reason } }),
  setTemplateStatus: (id: string, status: 'draft' | 'retired', note = '', syncLegacy = false, reason: VerdictReason = '') =>
    http.post('/api/v1/templates/{template_id}/status', { path: { template_id: id }, json: { status, note, sync_legacy: syncLegacy, verdict_reason: reason } }),
  templateTrials: () => http.get('/api/v1/templates/trials'),
  startTemplateTrial: (id: string, version: number, note = '') =>
    http.post('/api/v1/templates/{template_id}/trial', { path: { template_id: id }, json: { version, note } }),
  promoteTemplateTrial: (id: string, note = '', expectedVersion?: number | null, verdict: VerdictReason = '') =>
    http.post('/api/v1/templates/{template_id}/trial/promote', {
      path: { template_id: id },
      json: { note, verdict_reason: verdict, ...(expectedVersion != null ? { expected_version: expectedVersion } : {}) },
    }),
  quarantineTemplateTrial: (id: string, reason: string, note = '', expectedVersion?: number | null, verdict: VerdictReason = '') =>
    http.post('/api/v1/templates/{template_id}/trial/quarantine', {
      path: { template_id: id },
      json: { reason, note, verdict_reason: verdict, ...(expectedVersion != null ? { expected_version: expectedVersion } : {}) },
    }),
  rollbackTemplateLive: (id: string, version?: number | null, note = '', expectedLiveVersion?: number | null, verdict: VerdictReason = '') =>
    http.post('/api/v1/templates/{template_id}/rollback', {
      path: { template_id: id },
      json: {
        ...(version != null ? { version } : {}),
        ...(expectedLiveVersion != null ? { expected_live_version: expectedLiveVersion } : {}),
        note,
        verdict_reason: verdict,
      },
    }),
  madeRounds: () => http.get('/api/v1/made/rounds'),
  /** The latest making of rounds, by the night or by hand; null before the first. */
  lastRebuild: () => http.get('/api/v1/made/rebuild'),
  /** The night job by hand: `quick` for what changed (or one kind), `full` for all of it. */
  rebuild: (size: 'quick' | 'full', template?: string) => http.post('/api/v1/made/rebuild', { json: { size, template } }),
  // A grown-up's "Not this": by the made round's id (the Rounds page) or the decision that showed it (Play).
  notThis: (which: { made: string } | { decision: string }, note = '') => http.post('/api/v1/made/not-this', { json: { ...which, note } }),
  voice: () => http.get('/api/v1/voice'),
  stories: () => http.get('/api/v1/stories'),
  story: (id: string) => http.get('/api/v1/stories/{story_id}', { path: { story_id: id } }),
  chooseCandidate: (id: string, candidate: number | null) => http.put('/api/v1/stories/{story_id}/chosen', { path: { story_id: id }, json: { candidate_id: candidate } }),
  setStoryStatus: (id: string, status: string) => http.put('/api/v1/stories/{story_id}/status', { path: { story_id: id }, json: { status } }),
  moreAttempts: (id: string, n: number) => http.post('/api/v1/stories/{story_id}/runs', { path: { story_id: id }, json: { n } }),
  suggestEdit: (id: string, prompt: string) => http.post('/api/v1/stories/{story_id}/edit', { path: { story_id: id }, json: { prompt } }),
  judgeAgain: (id: string, candidate: number) => http.post('/api/v1/stories/{story_id}/candidates/{candidate_id}/judge', { path: { story_id: id, candidate_id: candidate } }),
  talk: (id: string) => http.get('/api/v1/learners/{learner_id}/talk', { path: { learner_id: id } }),
  // A recording is a WAV body, not JSON, which the typed client only sends: fetchJson with the same base and errors.
  keepRecording: (line: string, wav: Blob) =>
    fetchJson<SoundRow>(withBase(`${paths.voice}/recordings?line=${encodeURIComponent(line)}`), { method: 'PUT', body: wav, headers: { 'Content-Type': 'audio/wav' } }),
  learners: () => http.get('/api/learners'),
  addLearner: (nickname: string) => http.post('/api/learners', { json: { nickname } }),
  deleteLearner: (id: string) => http.delete('/api/learners/{learner_id}', { path: { learner_id: id } }),
  profile: (id: string) => http.get('/api/learners/{learner_id}/profile', { path: { learner_id: id } }),
  score: (id: string) => http.get('/api/learners/{learner_id}/score', { path: { learner_id: id } }),
  evidence: (id: string, skill: string) => http.get('/api/learners/{learner_id}/skills/{skill}/evidence', { path: { learner_id: id, skill } }),
  startSession: (learnerId: string) => http.post('/api/v1/sessions', { json: { learner_id: learnerId } }) as Promise<SessionInfo>,
  // The server answers a round's played kind (never Mixed), as for `round` above.
  // `games`: this device can draw one, so the server may offer one before the round.
  next: (sessionId: string, seq: number, games = false) => http.post('/api/v1/sessions/{session_id}/next', { path: { session_id: sessionId }, json: { seq, games } }) as Promise<Next>,
  games: (learnerId: string) => http.get('/api/v1/learners/{learner_id}/games', { path: { learner_id: learnerId } }),
  openGame: (learnerId: string, slug: string) => http.post('/api/v1/learners/{learner_id}/games/{slug}', { path: { learner_id: learnerId, slug } }),
  startGame: (id: string) => http.post('/api/v1/games/{play_id}/start', { path: { play_id: id } }),
  declineGame: (id: string) => http.post('/api/v1/games/{play_id}/decline', { path: { play_id: id } }),
  endGame: (id: string) => http.post('/api/v1/games/{play_id}/end', { path: { play_id: id } }),
  tell: (learnerId: string, body: OverrideIn) => http.post('/api/v1/learners/{learner_id}/overrides', { path: { learner_id: learnerId }, json: body }),
  withdraw: (learnerId: string, overrideId: string) => http.post('/api/v1/learners/{learner_id}/overrides/{override_id}/withdraw', { path: { learner_id: learnerId, override_id: overrideId } }),
  strike: (eventId: string, reason: string) => http.post('/api/attempts/{event_id}/strike', { path: { event_id: eventId }, json: { reason } }),
}

/** The export download: a plain link, so the browser saves the file the server names. */
export const exportUrl = (id: string) => withBase(`${paths.learners}/${encodeURIComponent(id)}/export`)

// The server's own limits (src/flashtap/rounds.py), checked here too so the field says why before sending.
export const limits = { minChoices: 2, maxChoices: 8, maxNextAfter: 10 } as const

// Answers and faces wait on the device until the server takes them (spec §14: "queue events offline; server
// reconciles idempotently"). Every attempt carries its own event id, which the server dedupes on, so an answer sent
// twice (its acknowledgement lost) is logged once; a face names the answer it follows, so it is sent after it and is
// not sent at all if the answer was refused. The queue outlives the page: what a closed tab left is sent the next time
// the app opens (Layout starts it). STAND-IN: src/outbox.tsx until strata-react's release.
export const answers = createOutbox({ name: 'flashtap-answers' })

/** Keeps an answered round to send; `delivered` says how its first try went, so Play goes on without the server.
 * `after` is the pick its round came from, which the server must have first. */
export function keepAttempt(a: AttemptIn, label: string, after?: string): Promise<Delivery> {
  return answers.add({ method: 'POST', path: paths.attempts, json: a, id: a.event_id, label, after }).delivered
}

/** Keeps a learner's pick from a choice of two to send, so the picked round is played without waiting for the server
 * (the choice came with both rounds). */
export function keepPick(session: string, seq: number, offer: number, id: string, label: string): Promise<Delivery> {
  return answers.add({ method: 'POST', path: `${paths.sessions}/${encodeURIComponent(session)}/decisions/${seq}/pick`, json: { offer }, id, label }).delivered
}

/** The most a recording may take of the device's queue (it shares a few MB of storage with the answers); a bigger one
 * is not kept. */
export const MAX_INK_CHARS = 500_000

/** Keeps a pen recording to send after the answer it belongs to. */
export function keepInk(eventId: string, ink: NonNullable<Answered['ink']>, label: string): void {
  if (!ink.events.length || JSON.stringify(ink).length > MAX_INK_CHARS) return
  void answers.add({ method: 'PUT', path: `${paths.attempts}/${encodeURIComponent(eventId)}/ink`, json: ink, after: eventId, label })
}

/** Keeps a face to send after the answer it rates. */
export function keepRating(eventId: string, value: Face, label: string): Promise<Delivery> {
  return answers.add({ method: 'POST', path: `${paths.attempts}/${encodeURIComponent(eventId)}/rating`, json: { value, scale: 'enjoyment' }, after: eventId, label }).delivered
}

/** The `onHear` of a `TemplateBoard`: the words of one take (POST /api/v1/templates/{id}/hear), null when it could not
 * be transcribed. */
export const hearTake = (r: { template_id: string; template_version: number; level: number | null; seed: number }) =>
  async ({ wav }: { wav: Blob }) => {
    const query = new URLSearchParams({ seed: String(r.seed), version: String(r.template_version) })
    if (r.level !== null) query.set('level', String(r.level))
    const res = await fetch(http.url(`/api/v1/templates/${encodeURIComponent(r.template_id)}/hear?${query}`), { method: 'POST', body: wav, headers: { 'Content-Type': 'audio/wav' } })
    // The board asks a grown-up when this throws, as it does for null; the error still says the server refused.
    if (!res.ok) throw new Error(`hear: HTTP ${res.status}`)
    const heard = (await res.json()) as { text: string | null; confidence: number }
    return heard.text === null ? null : { text: heard.text, confidence: heard.confidence }
  }

/** The `onPlay` of a `TemplateBoard`: one step of this round's game (POST /api/v1/templates/{id}/play). */
export const playStep = (r: { template_id: string; template_version: number; level: number | null; seed: number }) =>
  (events: readonly object[], action: object) =>
    api.templatePlay(r.template_id, { version: r.template_version, level: r.level, seed: r.seed, events: events as Record<string, unknown>[], action: action as Record<string, unknown> })
