// The mock server: MSW handlers for every endpoint the app calls, answering like a healthy server.
// One set serves the jsdom tests (Node, tests/utils/server.ts), Storybook (a service worker,
// .storybook/preview.tsx) and the visual suite (Node, strata-visual.config.ts), so the app's real
// fetch, query and DataView code runs in all three and nothing is a module mock.
//
// The named handlers below each replace one route to put a test, story or screenshot into another
// state: `server.use(roundError)` in a test, `msw.use(roundError)` in a story's beforeEach,
// `states: { error: [roundError] }` in the visual config.
import { delay, http, HttpResponse } from 'msw'
import { isMode, paths, type AttemptIn, type GameOut, type Made, type TalkOut, type LearnerRow, type MadeRow, Rebuild, type Next, type OverrideIn, type Round, type Score, type Settings, type TemplateRoundOut, type TemplateSummary, type TemplateVersionOut, type Told, type VerificationReport, type WithdrawnRow } from '../api'
import { content } from './content'
import { kindDetails, kindList } from './kinds'
import { appraisals, outline, overlayOf } from './pathway'
import { defaultSettings, gameOffered, gameStandings, gameStarted, modes, rounds } from './fixtures'
import { countingEvidence, foxProfile, FOX, learners, owlProfile } from './learners'
import { storyDetails } from './stories'
import { voice } from './voice'

/** A round of a kind, a break or the end. */
type Plan = Made | 'break' | 'end'
/** Fox has played before, so a score shows both colours; anyone else starts at nothing. */
const scores: Record<string, Score> = { [FOX]: { right: 12, wrong: 3 } }

/** What the night job made, as `GET /api/v1/made/rounds` sends it: the template on watch first. No learner in it. */
export const madeRounds: MadeRow[] = [
  { made: 'm1', mode: 'odd_even:maths.number.odd_even', template_id: 'odd_even', version: 2, level: 0, seed: 41, area: 'number', watch: true, negative: false, review: 'due', sets: 2, new_since: '2026-11-22T03:00:00Z' },
  { made: 'm2', mode: 'odd_even:maths.number.odd_even', template_id: 'odd_even', version: 2, level: 1, seed: 57, area: 'number', watch: true, negative: false, review: 'clean', sets: 1, new_since: '2026-11-22T03:00:00Z' },
  { made: 'm3', mode: 'counting', template_id: null, version: 3, level: 1, seed: 7, area: 'number', watch: false, negative: false, review: null, sets: 2, new_since: null },
  { made: 'm4', mode: 'odd_start', template_id: null, version: 1, level: 2, seed: 12, area: 'reading', watch: false, negative: true, review: 'minor', sets: 1, new_since: null },
  { made: 'm5', mode: 'colours', template_id: null, version: 4, level: null, seed: 3, area: 'words', watch: false, negative: false, review: 'major', sets: 1, new_since: null },
]

/** What the round review withdrew, as `GET /api/v1/made/withdrawn` sends it: one that may go back, one that may not. */
export const withdrawnRounds: WithdrawnRow[] = [
  { made: 'w1', mode: 'rhyme', template_id: null, version: 2, level: 0, seed: 19, area: 'reading', sets: 2, reviewed_at: '2026-11-22T04:20:00Z', findings: [{ severity: 'major', title: 'Two tiles rhyme with "cat"', body: 'Both "hat" and "mat" are offered, and only "hat" is keyed as right.' }, { severity: 'minor', title: 'The picture for "mat" is small', body: '' }], barred: null },
  { made: 'w2', mode: 'fair_share', template_id: 'fair_share', version: 1, level: 1, seed: 8, area: 'number', sets: 1, reviewed_at: '2026-11-22T04:12:00Z', findings: [{ severity: 'blocker', title: 'The plates hold no more than two', body: 'Six shared by two needs three on each plate.' }], barred: 'Its template has changed since.' },
]

const PLAN: Plan[] = ['counting', 'give', 'break', 'matching', 'end']

/** What src/flashtap/talk.py `pools` answers before any line is written: each moment's fixed line, no intros. */
export const talkFixed: TalkOut = {
  lines: { right: ['Yes!'], retry: ['Try again.'], missed: ['Good try.'], start: ['Let’s play.'], break: ['Time for a break?'], 'intro.counting': [], 'intro.give': [], 'intro.matching': [] },
}

/** Pools with written lines, one each, so what is said is known: Fox's name filled in, as the server fills it. */
export const talkWritten: TalkOut = {
  lines: {
    right: ['Brilliant, Fox!'],
    retry: ['Have another look.'],
    missed: ['Good try, Fox.'],
    start: ['Hello, Fox! Let’s play.'],
    pick: ['Your turn to choose.'],
    break: ['Fancy a rest?'],
    'intro.counting': ['Now for some counting.'],
    'intro.give': ['Time to fill the basket.'],
    'intro.matching': ['Let’s find some pairs.'],
  },
}

/** A night that went well, as its job tells it. */
export const lastNight: Rebuild = { id: 1, state: 'done', at: '2026-11-23T03:04:00Z', size: 'full', learners: 2, made: 31, carried: 49, dropped: 3, failed: [] }

/** What the mock server holds. Writes change it, so a test can save a setting and see it used. */
export const mock = {
  settings: { ...defaultSettings } as Settings,
  tries: null as number | null,
  /** Rounds asked for since the last reset: a test can see a round fetched afresh rather than replayed from the cache. */
  roundRequests: 0,
  /** Requests for rounds to keep on the device (GET /api/rounds), and how many each asked for. */
  keptRequests: [] as number[],
  learners: [...learners] as LearnerRow[],
  /** Each learner's running score as the server holds it (none: nothing answered yet). */
  scores: { ...scores } as Record<string, Score>,
  /** The examples a grown-up asked for on the Pathway screen (a kind at a step, by seed), in order. */
  examples: [] as { mode: string; level: number; seed: number }[],
  /** The kinds as the server holds them: each one's state and note. Publishing changes them. */
  kinds: structuredClone(kindList),
  /** DB-backed templates (`GET /api/v1/templates`). Empty by default so legacy Kinds tests stay unchanged. */
  templates: [] as TemplateSummary[],
  templateVersions: {} as Record<string, TemplateVersionOut[]>,
  templateRounds: {} as Record<string, TemplateRoundOut>,
  templateVerify: {} as Record<string, VerificationReport>,
  /** The quick reason sent with each publish and change of status, in order ('' when none was picked). */
  templateReasons: [] as string[],
  /** The learners laid over the pathway, as asked for (their ids), in order. */
  overlays: [] as string[][],
  /** The stories as the server holds them (src/mocks/stories.ts). Writes change them. */
  stories: structuredClone(storyDetails) as typeof storyDetails,
  /** Runs and re-judgements asked for on the Stories screen, in order. */
  storyWrites: [] as string[],
  /** Attempts the app sent, in order: a test reads what Play reported. */
  attempts: [] as AttemptIn[],
  /** Event ids struck out, with the reason. */
  struck: [] as { event_id: string; reason: string }[],
  /** What the engine decides, by number: a round of that kind, a break or the end; past the list, the end. */
  plan: [...PLAN] as Plan[],
  /** Decision numbers asked for, in order: a test sees a retry ask for the same number. */
  nextRequests: [] as number[],
  nextSessions: [] as string[], // the session each of those asked
  /** A game offered before a decision, by number, to a device that can draw one. Each call on it changes its state. */
  game: null as { seq: number; play: GameOut } | null,
  /** What was asked of a game, in order. */
  gameCalls: [] as string[],
  /** The learner's games, for the grown-up. */
  games: structuredClone(gameStandings),
  /** A grown-up's overrides sent, and the ids withdrawn. */
  told: [] as (OverrideIn & { learner_id: string })[],
  withdrawn: [] as string[],
  /** The recorded voice: the clips list and every sound. A kept recording changes it. */
  voice: structuredClone(voice),
  /** Recordings kept, in order: the sound and the WAV's size. */
  recordings: [] as { line: string; bytes: number }[],
  /** The talk pools for every learner: the server's with nothing written yet, the fixed lines alone. */
  talk: structuredClone(talkFixed) as TalkOut,
  /** The rounds made ahead and unplayed. "Not this" takes a template's or a kind's out. */
  madeRounds: structuredClone(madeRounds) as MadeRow[],
  withdrawnRounds: [] as WithdrawnRow[],
  withdrawnRequests: 0,
  putBack: [] as string[],
  /** The latest making of rounds (`GET /api/v1/made/rebuild`), and each one asked for. A poll moves one on a state. */
  rebuild: null as Rebuild | null,
  rebuilds: [] as { size: string; template?: string }[],
  /** How many times the list of made rounds was read. */
  madeRequests: 0,
  /** Each "Not this" sent, in order. */
  notThis: [] as { made?: string; decision?: string; note: string }[],
}

/** Back to the healthy state: call between tests and stories. */
export function resetMock() {
  mock.settings = { ...defaultSettings }
  mock.tries = null
  mock.roundRequests = 0
  mock.keptRequests = []
  mock.examples = []
  mock.kinds = structuredClone(kindList)
  mock.templates = []
  mock.templateVersions = {}
  mock.templateRounds = {}
  mock.templateVerify = {}
  mock.templateReasons = []
  mock.overlays = []
  mock.learners = [...learners]
  mock.stories = structuredClone(storyDetails)
  mock.storyWrites = []
  mock.madeRounds = structuredClone(madeRounds)
  mock.withdrawnRounds = []
  mock.withdrawnRequests = 0
  mock.putBack = []
  mock.notThis = []
  mock.madeRequests = 0
  mock.rebuild = null
  mock.rebuilds = []
  mock.scores = { ...scores }
  mock.attempts = []
  mock.struck = []
  mock.plan = [...PLAN]
  mock.nextRequests = []
  mock.nextSessions = []
  mock.game = null
  mock.gameCalls = []
  mock.games = structuredClone(gameStandings)
  mock.told = []
  mock.withdrawn = []
  mock.voice = structuredClone(voice)
  mock.recordings = []
  mock.talk = structuredClone(talkFixed)
}

/** A short silent PCM WAV (16-bit mono, 8 kHz), for every clip the mock voice serves: something real to play. */
export function silentWav(seconds = 0.2): ArrayBuffer {
  const frames = Math.round(8000 * seconds)
  const b = new DataView(new ArrayBuffer(44 + frames * 2))
  const text = (at: number, t: string) => { for (let i = 0; i < t.length; i++) b.setUint8(at + i, t.charCodeAt(i)) }
  text(0, 'RIFF'); b.setUint32(4, 36 + frames * 2, true); text(8, 'WAVE'); text(12, 'fmt ')
  b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true); b.setUint32(24, 8000, true)
  b.setUint32(28, 16000, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); text(36, 'data'); b.setUint32(40, frames * 2, true)
  return b.buffer
}

export const SESSION = 'eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee'
const titles: Record<string, string> = { counting: 'Count a set of things', give: 'Give a number of things', matching: 'Find the picture for a spoken word', listen: 'Hear a sound and find its letter' }

/** Decision `seq` of the mock session, in the server's shape (src/flashtap/engine/sessions.py `Next`). */
export function decisionFor(seq: number): Next {
  const step = mock.plan[seq] ?? 'end'
  const played = mock.plan.slice(0, seq).filter(p => p !== 'break' && p !== 'end').length
  const base = { id: `d${seq}`.padEnd(32, '0'), session_id: SESSION, seq, at: '2026-11-23T09:00:00Z', policy: 'utility@4', probability: 1, rounds_played: played, candidates: [], offers: null, picked: null, rate: false, game: null }
  if (step === 'break') return { ...base, action: 'break', round: null, skill: null, skill_title: null, rationale: ['break_due'], why: `${played} round${played === 1 ? '' : 's'} played so far.` }
  if (step === 'end') return { ...base, action: 'end', round: null, skill: null, skill_title: null, rationale: ['session_cap_rounds'], why: `A session is ${played} round${played === 1 ? '' : 's'} at most.` }
  // The engine sets a step of difficulty (src/flashtap/rounds.py `Level`), sent back with the answer; the fixtures lay
  // out 4, which is step 1 of the number kinds the tests play.
  const r = { ...roundFor(step), level: 1 }
  const skill = r.skills[0]?.skill ?? ''
  return { ...base, action: 'round', round: r, skill, skill_title: titles[step] ?? skill, rationale: ['practise'], why: `Practising: ${titles[step] ?? skill}.`, probability: 0.42 }
}

// Matched as paths, so they answer whatever origin and base the app runs under.
const at = (path: string) => `*${path}`

/** The fixed round for a mode (a transfer kind too, which only the engine plays); Mixed plays Matching, so it is the
 * same picture every time. */
export function roundFor(mode: string | null): Round {
  const wanted = mode !== null && mode in rounds ? mode : isMode(mode) ? mode : mock.settings.mode
  const m: Made = wanted in rounds ? (wanted as Made) : 'matching' // Mixed and the lesson kinds draw the matching mock
  const tries = mock.tries ?? (Number(mock.settings.tries) || null)
  return { ...rounds[m], tries }
}

export const handlers = [
  http.get(at(`${paths.made}/rounds`), () => {
    mock.madeRequests += 1
    return HttpResponse.json(mock.madeRounds)
  }),
  http.get(at(`${paths.made}/withdrawn`), () => {
    mock.withdrawnRequests += 1
    return HttpResponse.json(mock.withdrawnRounds)
  }),
  http.post(at(`${paths.made}/put-back`), async ({ request }) => {
    const { made } = (await request.json()) as { made: string }
    mock.putBack.push(made)
    const row = mock.withdrawnRounds.find(r => r.made === made)
    if (!row) return HttpResponse.json({ detail: 'That round is not one a review withdrew in the last three days, or it is back already.' }, { status: 404 })
    mock.withdrawnRounds = mock.withdrawnRounds.filter(r => r.made !== made)
    const { findings: _, barred: __, reviewed_at: ___, ...kept } = row
    mock.madeRounds = [...mock.madeRounds, { ...kept, watch: false, negative: false, review: 'clean', new_since: null }]
    return HttpResponse.json({ template_id: row.template_id, mode: row.mode, restored: row.sets, already: 0 })
  }),
  http.get(at(`${paths.made}/rebuild`), () => {
    const now = mock.rebuild
    if (now?.state === 'queued') mock.rebuild = { ...now, state: 'running' }
    if (now?.state === 'running') mock.rebuild = { ...lastNight, id: now.id, size: mock.rebuilds.at(-1)?.size ?? 'full' }
    return HttpResponse.json(now)
  }),
  http.post(at(`${paths.made}/rebuild`), async ({ request }) => {
    const body = (await request.json()) as { size: string; template?: string }
    mock.rebuilds.push(body)
    mock.rebuild = { ...lastNight, id: 2, state: 'queued', size: null, learners: 0, made: 0, carried: 0, dropped: 0 }
    return HttpResponse.json(mock.rebuild, { status: 202 })
  }),
  http.post(at(`${paths.made}/not-this`), async ({ request }) => {
    const body = (await request.json()) as { made?: string; decision?: string; note: string }
    mock.notThis.push(body)
    // From Play the round is named by its decision: the mock's made rounds stand for none of those, so nothing leaves.
    const row = mock.madeRounds.find(r => r.made === body.made)
    const before = mock.madeRounds.length
    if (row) mock.madeRounds = mock.madeRounds.filter(r => (row.template_id ? r.template_id !== row.template_id : r.mode !== row.mode))
    return HttpResponse.json({ template_id: row?.template_id ?? null, mode: row?.mode ?? 'counting', pulled: row?.watch ?? false, withdrawn: row?.watch ? 0 : before - mock.madeRounds.length, version: row?.watch ? row.version : null })
  }),
  http.post('/_events', () => new HttpResponse(null, { status: 204 })), // the client log's collector, at the site's root
  http.get(at(paths.pictureLibrary), () => HttpResponse.json({ url: '', pictures: {} })),
  http.get(at(paths.stories), ({ request }) => {
    const q = new URL(request.url).searchParams
    const rows = Object.values(mock.stories).map(({ candidate_list: _c, runs: _r, ...row }) => row)
    return HttpResponse.json(rows.filter(r => (!q.get('status') || r.status === q.get('status')) && (!q.get('band') || r.band === q.get('band'))))
  }),
  http.get(at(`${paths.stories}/:id`), ({ params }) => {
    const story = mock.stories[String(params.id)]
    return story ? HttpResponse.json(story) : HttpResponse.json({ detail: 'no such story' }, { status: 404 })
  }),
  http.put(at(`${paths.stories}/:id/chosen`), async ({ params, request }) => {
    const story = mock.stories[String(params.id)]
    const { candidate_id } = (await request.json()) as { candidate_id: number | null }
    story.chosen = candidate_id
    story.needs_review = candidate_id !== story.best
    mock.storyWrites.push(`chosen ${params.id} ${candidate_id}`)
    return HttpResponse.json(story)
  }),
  http.put(at(`${paths.stories}/:id/status`), async ({ params, request }) => {
    const story = mock.stories[String(params.id)]
    story.status = ((await request.json()) as { status: string }).status
    mock.storyWrites.push(`status ${params.id} ${story.status}`)
    return HttpResponse.json(story)
  }),
  http.post(at(`${paths.stories}/:id/edit`), async ({ params, request }) => {
    const story = mock.stories[String(params.id)]
    if (story.status === 'review') return HttpResponse.json({ detail: 'an edit is already waiting for this story' }, { status: 400 })
    story.status = 'review' // the server's job puts it back to draft when the edit is made
    mock.storyWrites.push(`edit ${params.id} ${((await request.json()) as { prompt: string }).prompt}`)
    return HttpResponse.json({ story: params.id, job: 8 }, { status: 202 })
  }),
  http.post(at(`${paths.stories}/:id/runs`), async ({ params, request }) => {
    mock.storyWrites.push(`runs ${params.id} ${((await request.json()) as { n: number }).n}`)
    return HttpResponse.json({ job: 7, story: params.id }, { status: 202 })
  }),
  http.post(at(`${paths.stories}/:id/candidates/:cid/judge`), ({ params }) => {
    const story = mock.stories[String(params.id)]
    mock.storyWrites.push(`judge ${params.id} ${params.cid}`)
    return HttpResponse.json(story.candidate_list.find(c => String(c.id) === params.cid))
  }),
  http.get(at(paths.voice), () => HttpResponse.json(mock.voice)),
  http.get(at(`${paths.voice}/clips/:name`), () => new HttpResponse(silentWav(), { headers: { 'Content-Type': 'audio/wav' } })),
  http.put(at(`${paths.voice}/recordings`), async ({ request }) => {
    const line = new URL(request.url).searchParams.get('line') ?? ''
    const row = mock.voice.sounds.find(s => s.line === line)
    if (!row) return HttpResponse.json({ detail: `${line} is not a sound of the phonics inventory: only sounds are recorded here` }, { status: 400 })
    const bytes = (await request.arrayBuffer()).byteLength
    mock.recordings.push({ line, bytes })
    Object.assign(row, { source: 'recorded', clip: `api/v1/voice/clips/kept${mock.recordings.length}.wav` })
    mock.voice.clips[line] = row.clip!
    return HttpResponse.json(row)
  }),
  http.get(at(paths.health), () => HttpResponse.json({ ok: true, version: '0.2.0' })),
  http.get(at(paths.settings), () => HttpResponse.json(mock.settings)),
  http.put(at(paths.settings), async ({ request }) => {
    const body = (await request.json()) as Partial<Settings>
    const choices = body.choices ?? mock.settings.choices
    if (!(choices >= 2 && choices <= 8)) return HttpResponse.json({ detail: 'choices: must be a whole number from 2 to 8' }, { status: 400 })
    mock.settings = { ...mock.settings, ...body }
    return HttpResponse.json(mock.settings)
  }),
  http.get(at(paths.modes), () => HttpResponse.json(modes)),
  http.get(at(paths.round), ({ request }) => {
    mock.roundRequests += 1
    const q = new URL(request.url).searchParams
    if (q.has('level')) mock.examples.push({ mode: q.get('mode') ?? '', level: Number(q.get('level')), seed: Number(q.get('seed')) })
    return HttpResponse.json(q.has('level') ? { ...roundFor(q.get('mode')), level: Number(q.get('level')) } : roundFor(q.get('mode')))
  }),
  http.get(at(paths.rounds), ({ request }) => {
    const q = new URL(request.url).searchParams
    const count = Number(q.get('count') ?? 8)
    mock.keptRequests.push(count)
    // Kept rounds differ by seed, as the server's do, so a test can tell which one is on screen.
    return HttpResponse.json(Array.from({ length: count }, (_, i) => ({ ...roundFor(q.get('mode')), seed: 9000 + i })))
  }),
  http.get(at(paths.content), () => HttpResponse.json(content)),
  http.get(at(paths.pathway), () => HttpResponse.json(outline)),
  http.get(at(`${paths.kinds}/status`), () => HttpResponse.json(mock.kinds)),
  http.put(at(`${paths.kinds}/status`), async ({ request }) => {
    const body = (await request.json()) as { modes: string[]; status: 'live' | 'draft'; note: string }
    mock.kinds = mock.kinds.map(k => (body.modes.includes(k.mode) ? { ...k, status: body.status, note: body.note } : k))
    return HttpResponse.json(mock.kinds)
  }),
  http.get(at(`${paths.kinds}/:mode`), ({ params }) => {
    const mode = String(params.mode)
    const held = mock.kinds.find(k => k.mode === mode)
    const base = kindDetails[mode]
    if (!held || !base) return HttpResponse.json({ detail: `${mode} is not a kind of round with a review of its own` }, { status: 400 })
    return HttpResponse.json({ ...base, status: held.status, note: held.note })
  }),
  http.get(at(paths.templates), () => HttpResponse.json(mock.templates)),
  http.get(at(`${paths.templates}/:id`), ({ params }) => {
    const id = String(params.id)
    const row = mock.templates.find(t => t.id === id)
    if (!row) return HttpResponse.json({ detail: `Unknown template ${id}` }, { status: 404 })
    const vers = mock.templateVersions[id] ?? []
    const live = row.live_version === null ? null : vers.find(v => v.version === row.live_version) ?? null
    const latest = vers.find(v => v.version === row.latest_version) ?? null
    return HttpResponse.json({ ...row, live, latest })
  }),
  http.put(at(`${paths.attempts}/:id/ink`), () => new HttpResponse(null, { status: 204 })),
  http.post(at(`${paths.templates}/:id/play`), async ({ request }) => {
    const { events } = (await request.json()) as { events: unknown[] }
    return HttpResponse.json({ view: { events } })
  }),
  // A take of silence is one nobody could transcribe; an unknown template is refused.
  http.post(at(`${paths.templates}/:id/hear`), async ({ params, request }) => {
    if (params.id === 'gone') return HttpResponse.json({ detail: 'Unknown template gone' }, { status: 404 })
    const silent = (await request.arrayBuffer()).byteLength === 0
    return HttpResponse.json(silent ? { text: null, confidence: 0 } : { text: 'four', confidence: 0.9 })
  }),
  http.get(at(`${paths.templates}/:id/versions`), ({ params }) => {
    const id = String(params.id)
    if (!mock.templates.some(t => t.id === id)) return HttpResponse.json({ detail: `Unknown template ${id}` }, { status: 404 })
    return HttpResponse.json(mock.templateVersions[id] ?? [])
  }),
  http.get(at(`${paths.templates}/:id/round`), ({ params, request }) => {
    const id = String(params.id)
    const base = mock.templateRounds[id]
    if (!base) return HttpResponse.json({ detail: `Unknown template ${id}` }, { status: 404 })
    const q = new URL(request.url).searchParams
    const seed = q.has('seed') ? Number(q.get('seed')) : base.seed
    const level = q.has('level') ? Number(q.get('level')) : base.level
    const version = q.has('version') ? Number(q.get('version')) : base.template_version
    return HttpResponse.json({ ...base, seed, level, template_version: version })
  }),
  http.post(at(`${paths.templates}/:id/check`), async ({ params, request }) => {
    const id = String(params.id)
    const body = (await request.json()) as { response: Record<string, unknown> }
    const vals = body.response.values
    if (id === 'number_pyramid' && Array.isArray(vals)) {
      const correct = vals.join(',') === '7,3,4'
      return HttpResponse.json({ correct, score: correct ? 1 : 0, reason: correct ? null : 'Check the sum of the two bricks below.' })
    }
    const correct = body.response.answer === 'ok'
    return HttpResponse.json({ correct, score: correct ? 1 : 0, reason: correct ? null : 'Try again.' })
  }),
  http.post(at(`${paths.templates}/:id/versions/:version/verify`), ({ params }) => {
    const id = String(params.id)
    const report = mock.templateVerify[id]
    if (report) return HttpResponse.json(report)
    return HttpResponse.json({ template_id: id, content_hash: 'abc', mode: 'publish', ok: true, duration_ms: 5, issues: [], steps: [], snapshots: {} })
  }),
  http.post(at(`${paths.templates}/:id/publish`), async ({ params, request }) => {
    const id = String(params.id)
    const body = (await request.json()) as { version: number; note?: string; sync_legacy?: boolean; verdict_reason?: string }
    mock.templateReasons.push(body.verdict_reason ?? '')
    const idx = mock.templates.findIndex(t => t.id === id)
    if (idx < 0) return HttpResponse.json({ detail: `Unknown template ${id}` }, { status: 404 })
    const report = mock.templateVerify[id] ?? { template_id: id, content_hash: 'abc', mode: 'publish', ok: true, duration_ms: 5, issues: [], steps: [], snapshots: {} }
    if (!report.ok) return HttpResponse.json(report, { status: 400 })
    const updated: TemplateSummary = { ...mock.templates[idx]!, status: 'live', live_version: body.version, note: body.note ?? '' }
    mock.templates = mock.templates.map((t, i) => (i === idx ? updated : t))
    if (body.sync_legacy) mock.kinds = mock.kinds.map(k => (k.mode === id ? { ...k, status: 'live', note: body.note ?? '' } : k))
    return HttpResponse.json({ template: updated, report })
  }),
  http.post(at(`${paths.templates}/:id/status`), async ({ params, request }) => {
    const id = String(params.id)
    const body = (await request.json()) as { status: 'draft' | 'retired'; note?: string; sync_legacy?: boolean; verdict_reason?: string }
    mock.templateReasons.push(body.verdict_reason ?? '')
    const idx = mock.templates.findIndex(t => t.id === id)
    if (idx < 0) return HttpResponse.json({ detail: `Unknown template ${id}` }, { status: 404 })
    const updated: TemplateSummary = { ...mock.templates[idx]!, status: body.status, trial_version: null, note: body.note ?? '' }
    mock.templates = mock.templates.map((t, i) => (i === idx ? updated : t))
    if (body.sync_legacy) mock.kinds = mock.kinds.map(k => (k.mode === id ? { ...k, status: 'draft', note: body.note ?? '' } : k))
    return HttpResponse.json(updated)
  }),
  http.post(at(`${paths.templates}/:id/rollback`), async ({ params, request }) => {
    const id = String(params.id)
    const body = (await request.json()) as { version?: number; note?: string }
    const idx = mock.templates.findIndex(t => t.id === id)
    const report = mock.templateVerify[id] ?? { template_id: id, content_hash: 'abc', mode: 'publish', ok: true, duration_ms: 5, issues: [], steps: [], snapshots: {} }
    if (idx < 0) return HttpResponse.json({ detail: `Unknown template ${id}` }, { status: 404 })
    if (!report.ok) return HttpResponse.json(report, { status: 400 })
    const cur = mock.templates[idx]!
    const meta = (cur.trial_meta ?? {}) as Record<string, unknown>
    const target = body.version ?? (typeof meta.prior_live_version === 'number' ? meta.prior_live_version : 1)
    const updated: TemplateSummary = { ...cur, status: 'live', live_version: target, latest_version: Math.max(cur.latest_version, target), trial_meta: { ...meta, prior_live_version: cur.live_version }, note: body.note ?? '' }
    mock.templates = mock.templates.map((t, i) => (i === idx ? updated : t))
    return HttpResponse.json({ template: updated, report })
  }),
  http.get(at(`${paths.pathway}/learners`), ({ request }) => {
    const ids = new URL(request.url).searchParams.getAll('ids')
    mock.overlays.push(ids)
    return HttpResponse.json(overlayOf(ids))
  }),
  http.get(at(`${paths.overrides}/:id/appraisal`), ({ params }) => {
    const found = appraisals[String(params.id)]
    return found ? HttpResponse.json(found) : HttpResponse.json({ detail: `No learner ${String(params.id)}: removed, or never added.` }, { status: 404 })
  }),
  http.get(at(paths.learners), () => HttpResponse.json(mock.learners)),
  http.post(at(paths.learners), async ({ request }) => {
    const { nickname } = (await request.json()) as { nickname: string }
    const name = nickname.trim()
    if (mock.learners.some(x => x.nickname.toLowerCase() === name.toLowerCase())) return HttpResponse.json({ detail: `There is already a learner called ${name}.` }, { status: 409 })
    const made = { id: String(mock.learners.length + 1).padStart(32, 'c'), nickname: name, created_at: '2026-11-23T09:00:00Z', attempts: 0, last_played: null }
    mock.learners = [...mock.learners, made]
    return HttpResponse.json(made, { status: 201 })
  }),
  http.delete(at(`${paths.learners}/:id`), ({ params }) => {
    mock.learners = mock.learners.filter(x => x.id !== params.id)
    return new HttpResponse(null, { status: 204 })
  }),
  http.get(at(`${paths.learners}/:id/profile`), ({ params }) => {
    const who = mock.learners.find(x => x.id === params.id)
    if (!who) return HttpResponse.json({ detail: `No learner ${String(params.id)}: removed, or never added.` }, { status: 404 })
    return HttpResponse.json(who.id === FOX ? foxProfile : { ...owlProfile, learner: who })
  }),
  http.get(at(`${paths.learners}/:id/score`), ({ params }) => {
    const id = String(params.id)
    if (!mock.learners.some(x => x.id === id)) return HttpResponse.json({ detail: `No learner ${id}: removed, or never added.` }, { status: 404 })
    return HttpResponse.json(mock.scores[id] ?? { right: 0, wrong: 0 })
  }),
  http.get(at(`${paths.overrides}/:id/talk`), () => HttpResponse.json(mock.talk)),
  http.get(at(`${paths.learners}/:id/skills/:skill/evidence`), ({ params }) => HttpResponse.json(params.id === FOX && params.skill === 'maths.counting.objects' ? countingEvidence : [])),
  http.post(at(paths.attempts), async ({ request }) => {
    const a = (await request.json()) as AttemptIn
    mock.attempts.push(a)
    return HttpResponse.json({ event_id: a.event_id, first_correct: 'option' in a.first_answer && a.tries === 1 && a.outcome === 'right', duplicate: false })
  }),
  http.post(at(paths.sessions), async ({ request }) => {
    const { learner_id } = (await request.json()) as { learner_id: string }
    return HttpResponse.json({ id: SESSION, learner_id, policy: 'utility@4', config: { choices: 4, tries: 0, max_rounds: 20, max_minutes: 15, break_every: 10, choice_every: 0, rate_every: 0 }, started_at: '2026-11-23T09:00:00Z' }, { status: 201 })
  }),
  http.post(at(`${paths.sessions}/:id/next`), async ({ request, params }) => {
    const { seq, games } = (await request.json()) as { seq: number; games?: boolean }
    mock.nextRequests.push(seq)
    mock.nextSessions.push(String(params.id))
    const open = games && mock.game?.seq === seq && ['offered', 'playing'].includes(mock.game.play.state)
    return HttpResponse.json({ ...decisionFor(seq), game: open ? mock.game?.play : null })
  }),
  http.get(at(`${paths.overrides}/:id/games`), () => HttpResponse.json(mock.games)),
  http.post(at(`${paths.overrides}/:id/games/:slug`), ({ params }) => {
    mock.gameCalls.push(`open ${String(params.slug)}`)
    mock.game = { seq: -1, play: gameOffered }
    return HttpResponse.json(gameOffered, { status: 201 })
  }),
  http.post(at(`${paths.games}/:id/:verb`), ({ params }) => {
    const verb = String(params.verb)
    mock.gameCalls.push(verb)
    const now: Partial<GameOut> = verb === 'start' ? gameStarted : { state: verb === 'end' ? 'over' : 'declined' }
    mock.game = { seq: mock.game?.seq ?? -1, play: { ...(mock.game?.play ?? gameOffered), ...now } }
    return HttpResponse.json(mock.game.play)
  }),
  http.post(at(`${paths.attempts}/:id/strike`), async ({ params, request }) => {
    const { reason } = (await request.json()) as { reason: string }
    mock.struck.push({ event_id: String(params.id), reason })
    return new HttpResponse(null, { status: 204 })
  }),
  http.post(at(`${paths.overrides}/:id/overrides`), async ({ params, request }) => {
    const body = (await request.json()) as OverrideIn
    mock.told.push({ ...body, learner_id: String(params.id) })
    const made: Told = { id: String(mock.told.length).padStart(32, 'f'), ...body, note: body.note ?? '', at: '2026-11-23T09:00:00Z', withdrawn_at: null }
    return HttpResponse.json(made, { status: 201 })
  }),
  http.post(at(`${paths.overrides}/:id/overrides/:override/withdraw`), ({ params }) => {
    mock.withdrawn.push(String(params.override))
    return new HttpResponse(null, { status: 204 })
  }),
]

const down = () => HttpResponse.json({ detail: 'down' }, { status: 503 })

export const talkError = http.get(at(`${paths.overrides}/:id/talk`), down)
export const voiceError = http.get(at(paths.voice), down)
export const voiceLoading = http.get(at(paths.voice), async () => { await delay('infinite'); return HttpResponse.json(null) })
/** Every sound has a clip: the voice made the rest, around the four recorded. */
export const voiceAllMade = http.get(at(paths.voice), () => {
  const sounds = voice.sounds.map(s => (s.clip ? s : { ...s, source: 'generated' as const, clip: `api/v1/voice/clips/m${s.phoneme}.wav` }))
  return HttpResponse.json({ sounds, clips: Object.fromEntries(sounds.map(s => [s.line, s.clip])) })
})
export const keepRecordingFails = http.put(at(`${paths.voice}/recordings`), down)

export const settingsLoading = http.get(at(paths.settings), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const settingsError = http.get(at(paths.settings), down)
export const saveSettingsFails = http.put(at(paths.settings), down)
export const roundLoading = http.get(at(paths.round), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const roundError = http.get(at(paths.round), down)
/** No connection at all: the request fails before any answer (a dropped wifi), as against a server that answers 503. */
const unreachable = () => HttpResponse.error()
export const roundUnreachable = http.get(at(paths.round), unreachable)
export const attemptUnreachable = http.post(at(paths.attempts), unreachable)
export const nextUnreachable = http.post(at(`${paths.sessions}/:id/next`), unreachable)
/** The server refuses every answer (a pack changed since the round was made). */
export const attemptRefused = http.post(at(paths.attempts), () => HttpResponse.json({ detail: 'counting was made from words@1; the packs are now words@2 and the earlier ones are not kept.' }, { status: 400 }))
/** A server that describes only some kinds of round (an older one): the rest keep their plain names. */
export const modesFew = http.get(at(paths.modes), () => HttpResponse.json(modes.filter(m => m.mode === 'matching' || m.mode === 'counting')))
export const modesError = http.get(at(paths.modes), down)
export const modesLoading = http.get(at(paths.modes), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const contentLoading = http.get(at(paths.content), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const storiesNone = http.get(at(paths.stories), () => HttpResponse.json([]))
export const storiesLoading = http.get(at(paths.stories), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const storiesError = http.get(at(paths.stories), down)
export const storyError = http.get(at(`${paths.stories}/:id`), down)
export const storyLoading = http.get(at(`${paths.stories}/:id`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const contentError = http.get(at(paths.content), down)
export const pathwayLoading = http.get(at(paths.pathway), async () => { await delay('infinite'); return HttpResponse.json(null) })
/** A server with no kinds to lay out. */
export const pathwayEmpty = http.get(at(paths.pathway), () => HttpResponse.json({ bands: [] }))
export const overlayLoading = http.get(at(`${paths.pathway}/learners`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const appraisalLoading = http.get(at(`${paths.overrides}/:id/appraisal`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const appraisalError = http.get(at(`${paths.overrides}/:id/appraisal`), down)
export const overlayError = http.get(at(`${paths.pathway}/learners`), down)
export const pathwayError = http.get(at(paths.pathway), down)
export const kindsEmpty = http.get(at(`${paths.kinds}/status`), () => HttpResponse.json([]))
export const kindsLoading = http.get(at(`${paths.kinds}/status`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const kindsError = http.get(at(`${paths.kinds}/status`), down)
export const kindLoading = http.get(at(`${paths.kinds}/:mode`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const kindError = http.get(at(`${paths.kinds}/:mode`), down)
/** The server refuses to draft the last live kind. */
export const kindRefused = http.put(at(`${paths.kinds}/status`), () => HttpResponse.json({ detail: 'At least one kind must stay live: a learner would have nothing to play.' }, { status: 400 }))
/** A server with no packs to show (a fresh install whose packs failed to ship). */
export const contentEmpty = http.get(at(paths.content), () => HttpResponse.json({ ...content, skills: [], objectives: [], phonics: [] }))
/** Every pack reviewed: the header's warning goes. */
export const contentReviewed = http.get(at(paths.content), () => HttpResponse.json({ ...content, packs: content.packs.map(p => ({ ...p, status: 'reviewed' })) }))
/** A quick look whose pictures go at once (a test need not wait 1.5 s), and one whose pictures stay (a screenshot of them). */
/**
 * A finish-the-picture round (0.101.0: Make it match at its later steps): the left of a 2 by 4 grid is given (a stamp in
 * the first cell), there is no mirror, and the options are every way the right half can be filled. The fixture's own round
 * is the mirror's first step, whose every grid is mirrored, so the board never meets a grid that is not an option.
 */
export const finishThePicture = http.get(at(paths.round), () => {
  const base = roundFor('make_mirror')
  const grids = Array.from({ length: 16 }, (_, n) => {
    const right = [0, 1, 2, 3].map(i => ((n >> i) & 1 ? '#' : '.'))
    return `#.${right[0]}${right[1]}/..${right[2]}${right[3]}`
  })
  const answer = '#..#/....'
  return HttpResponse.json({
    ...base,
    prompt: 'Finish the picture so it is the same each side of the line down the middle.',
    answer,
    options: grids.map(id => ({ ...base.options[0], id, picture: id, word: id, correct: id === answer, distractor: id === answer ? '' : 'random' })),
    stamps: { ...(base.stamps as NonNullable<typeof base.stamps>), mirror: null, start: ['#...', '....'], target: [] },
  })
})

export const quickLookGoes = http.get(at(paths.round), () => HttpResponse.json({ ...roundFor('quick_look'), exposure_ms: 10 }))
export const quickLookStays = http.get(at(paths.round), () => HttpResponse.json({ ...roundFor('quick_look'), exposure_ms: 3_600_000 }))
/** What time (0.33.0): a transfer kind, which Play's list does not offer, served whatever is asked for. */
export const readClock = http.get(at(paths.round), () => HttpResponse.json(roundFor('read_hours')))
/** Set a station clock (0.34.0): a transfer kind, served whatever is asked for. */
export const stationClock = http.get(at(paths.round), () => HttpResponse.json(roundFor('station_quarters')))
/** How long, the other way (0.34.0): two digital clocks, a transfer kind. */
export const howLongDigits = http.get(at(paths.round), () => HttpResponse.json(roundFor('how_long_digits')))
/** 24-hour clock in words (0.34.0): a transfer kind. */
export const twentyFourWords = http.get(at(paths.round), () => HttpResponse.json(roundFor('twenty_four_words')))
/** What part is shaded (0.35.0): a shape to name, a transfer kind. */
export const nameHalf = http.get(at(paths.round), () => HttpResponse.json(roundFor('name_half')))
/** Half of: how many (0.35.0): an amount shown, a transfer kind. */
export const halfCount = http.get(at(paths.round), () => HttpResponse.json(roundFor('half_count')))
/** More, fewer or the same (0.36.0): two kinds of thing in one picture, a transfer kind. */
export const moreOrSame = http.get(at(paths.round), () => HttpResponse.json(roundFor('more_or_same')))
/** Missing number: add (0.36.0): a number sentence with a gap, a transfer kind. */
export const addMissing = http.get(at(paths.round), () => HttpResponse.json(roundFor('add_missing')))
/** Noto game dice (one die each, so the count is the number drawn): Add, 1 + 3, a picture-only round. */
export const addGameDie = http.get(at(paths.round), () => HttpResponse.json({ ...roundFor('add'), show: 'noto:game-die + noto:game-die noto:game-die noto:game-die' }))
/** Noto light bulbs: Odd or even over five bulbs. */
export const oddEvenLightBulbs = http.get(at(paths.round), () => HttpResponse.json({ ...roundFor('odd_even'), show: 'noto:light-bulb noto:light-bulb noto:light-bulb noto:light-bulb noto:light-bulb' }))
/** Count the groups (0.37.0): groups of 2, 5 or 10 drawn apart, a transfer kind. */
export const countGroups = http.get(at(paths.round), () => HttpResponse.json(roundFor('count_groups')))
/** Word to number (0.37.0): a number word to read, a transfer kind. */
export const wordToNumber = http.get(at(paths.round), () => HttpResponse.json(roundFor('word_to_number')))
/** Robot talk (0.42.0): a picture and a robot's sounds to check, a transfer kind. */
export const robotTalk = http.get(at(paths.round), () => HttpResponse.json(roundFor('robot_talk')))
/** Odd one out (0.42.0): the picture that does not rhyme, a transfer kind. */
export const oddRhyme = http.get(at(paths.round), () => HttpResponse.json(roundFor('odd_rhyme')))
/** Sounds to picture (0.42.0): the picture with so many sounds, a transfer kind. */
export const soundsPicture = http.get(at(paths.round), () => HttpResponse.json(roundFor('sounds_picture')))
/** Word for the picture (0.42.0): written words to read, a transfer kind. */
export const wordForPicture = http.get(at(paths.round), () => HttpResponse.json(roundFor('word_for_picture')))
/** Missing word (0.42.0): a sentence with a tricky word missing, a transfer kind. */
export const missingWord = http.get(at(paths.round), () => HttpResponse.json(roundFor('missing_word')))
/** How many cubes (0.44.0): a row of cubes to count, a transfer kind. */
export const howManyCubes = http.get(at(paths.round), () => HttpResponse.json(roundFor('how_many_cubes')))
/** Which balance (0.44.0): three balances, one showing what was said, a transfer kind. */
export const whichBalance = http.get(at(paths.round), () => HttpResponse.json(roundFor('which_balance')))
/** The way-of-reading step of Parts of a book (0.68.0): the page is not highlighted, so the drawing's highlight is empty. */
export const bookWay = http.get(at(paths.round), () => {
  const round = roundFor('book_parts')
  return HttpResponse.json({ ...round, drawing: { kind: 'book', view: 'open', text: ['mip tob.', 'dax ful.'], grain: 'word', highlight: '', angle: '' } })
})
/** How full (0.44.0): a glass of water to name, a transfer kind. */
export const howFull = http.get(at(paths.round), () => HttpResponse.json(roundFor('how_full')))
/** Name the coin (0.44.0): a coin to name among its values, a transfer kind. */
export const nameCoin = http.get(at(paths.round), () => HttpResponse.json(roundFor('name_coin')))
/** More pence (0.44.0): amounts heard and the most found, a transfer kind. */
export const morePence = http.get(at(paths.round), () => HttpResponse.json(roundFor('more_pence')))
/** Name the shape (0.44.0): a 3-D shape to name, a flat face among the names, a transfer kind. */
export const nameShape3d = http.get(at(paths.round), () => HttpResponse.json(roundFor('name_shape_3d')))
/** Name the turn (0.44.0): an arrow turning, the turn to name, a transfer kind. */
export const nameTurn = http.get(at(paths.round), () => HttpResponse.json(roundFor('name_turn')))
/** Ten frame (0.53.0): counters on a ten frame to count, numerals to pick from. */
export const tenFrameCount = http.get(at(paths.round), () => HttpResponse.json(roundFor('ten_frame')))
/** Rekenrek (0.53.0): beads slid along a rekenrek to count, numerals to pick from. */
export const rekenrekCount = http.get(at(paths.round), () => HttpResponse.json(roundFor('rekenrek')))
/** Number bond (0.53.0): a whole and one part, the empty part to find among numerals. */
export const numberBond = http.get(at(paths.round), () => HttpResponse.json(roundFor('number_bond')))
/** Position and direction on a row of pictures (0.55.0): left and right, next to, a frog's hops. */
export const leftRight = http.get(at(paths.round), () => HttpResponse.json(roundFor('left_right')))
export const hopAlongRow = http.get(at(paths.round), () => HttpResponse.json(roundFor('hop')))
/** Tallies, pictograms, tens and ones, a number line and equal groups, and their held-out forms (0.57.0). */
export const tallyCountRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('tally_count')))
export const pictogramMostRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('pictogram_most')))
export const pictogramReadRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('pictogram_read')))
export const tensOnesRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('tens_ones')))
export const numberLineRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('number_line')))
/** A question a template writes under one of the board's pictures to read from (0.172.0, `authored_choice`'s `drawing`). */
const readFrom = (prompt: string, drawing: Round['drawing'], answer: string, others: string[]) =>
  http.get(at(paths.round), () => {
    const round = roundFor('number_line')
    const [right, wrong] = [round.options.find(o => o.correct)!, round.options.find(o => !o.correct)!]
    const options = [...others, answer].sort().map(word => ({ ...(word === answer ? right : wrong), id: word, picture: word, word, feedback: word === answer ? `Yes! It is ${word}.` : `That is ${word}. Look again.`, reveal: word === answer ? `It was ${word}.` : '' }))
    return HttpResponse.json({ ...round, prompt, say: prompt, drawing, options, answer, choices: options.length })
  })
const PETS = [{ label: 'Cats', value: 4, picture: 'noto:cat' }, { label: 'Dogs', value: 6, picture: 'noto:dog' }, { label: 'Fish', value: 2, picture: null }]
export const jumpsRound = readFrom('Where do the jumps end?', { kind: 'jumps', low: 0, high: 10, label_every: 1, jumps: [4, 5, 6].map(start => ({ start, end: start + 1, label: '' })) }, '7', ['6', '8'])
export const rulerRound = readFrom('How long is the ribbon?', { kind: 'ruler', length: 6, start: 0, ruler: 10, look: 'ribbon' }, '6 cm', ['5 cm', '7 cm'])
export const thermometerRound = readFrom('How warm is it?', { kind: 'thermometer', value: 20, low: 0, high: 30, step: 5, label_every: 2 }, '20', ['10', '30'])
export const blocksRound = readFrom('How many dogs?', { kind: 'blocks', rows: PETS, axis: true }, '6', ['4', '5'])
export const tableRound = readFrom('How many fish?', { kind: 'table', rows: PETS, headings: ['Pet', 'How many'] }, '2', ['4', '6'])
export const partsRound = readFrom('How many parts are coloured?', { kind: 'parts', shape: 'circle', parts: 4, shaded: [0], cut: 'strips' }, '1', ['2', '3'])
const flat = (shape: 'square' | 'circle' | 'triangle', size: number, rotate = 0) => ({ kind: 'shape' as const, shape, sides: 5, ratio: null, size, rotate })
/** The same shape in another size (`authored_choice` `drawings`). */
export const sameShapeRound = http.get(at(paths.round), () => {
  const tiles = [['small square', flat('square', 45)], ['circle', flat('circle', 90)], ['triangle', flat('triangle', 90)]] as const
  const base = roundFor('number_line').options
  return HttpResponse.json({
    ...roundFor('number_line'), prompt: 'Find the same shape.', say: 'Find the same shape.', drawing: flat('square', 100), answer: 'small square', choices: 3, say_on_hover: false,
    options: tiles.map(([word, drawing]) => ({ ...base.find(o => o.correct === (word === 'small square'))!, id: word, picture: word, word, drawing, feedback: word === 'small square' ? 'Yes! It is a square too.' : `That is a ${word}.`, reveal: word === 'small square' ? 'It was the small square.' : '' })),
  })
})
/** Drawings on the tiles that are told apart by how many: one scale for them all. */
const drawnTiles = (prompt: string, tiles: [string, Round['drawing']][]) => http.get(at(paths.round), () => {
  const base = roundFor('number_line').options
  return HttpResponse.json({
    ...roundFor('number_line'), prompt, say: prompt, drawing: null, answer: tiles[0]![0], choices: tiles.length, say_on_hover: false,
    options: tiles.map(([word, drawing], i) => ({ ...base.find(o => o.correct === (i === 0))!, id: word, picture: word, word, drawing, feedback: i ? 'Look again.' : `Yes! ${word}.`, reveal: i ? '' : `It was ${word}.` })),
  })
})
export const coinTilesRound = drawnTiles('Which makes 7p?', [['5p and 2p', { kind: 'coins', pence: [5, 2] }], ['5p', { kind: 'coins', pence: [5] }], ['three coins', { kind: 'coins', pence: [5, 1, 2] }]])
export const arrayTilesRound = drawnTiles('Which is a square?', [['two by two', { kind: 'array', rows: 2, columns: 2 }], ['two by four', { kind: 'array', rows: 2, columns: 4 }], ['three by one', { kind: 'array', rows: 3, columns: 1 }]])
const cats = (n: number) => Array.from({ length: n }, () => 'noto:cat')
/** A Number line round redrawn with other things above its tiles, for how they are laid out. */
const laidOut = (display: Round['display']) => http.get(at(paths.round), () => HttpResponse.json({ ...roundFor('number_line'), prompt: 'How many?', say: 'How many?', drawing: null, display }))
export const takeAwaySevenRound = laidOut({ kind: 'take_away', items: cats(7).map((picture, i) => ({ picture, gone: i > 4 })) })
export const emptyGroupRound = laidOut({ kind: 'groups', groups: [cats(2), cats(2), cats(2), []] })
/** Groups of two to count, in boxes. */
export const groupsOfTwoRound = http.get(at(paths.round), () => {
  const round = roundFor('number_line')
  const [right, wrong] = [round.options.find(o => o.correct)!, round.options.find(o => !o.correct)!]
  return HttpResponse.json({
    ...round, prompt: 'How many groups are there?', say: 'How many groups are there?', drawing: null, display: { kind: 'groups', groups: [cats(2), cats(2), cats(2), cats(2)] }, answer: '4', choices: 2,
    options: ['2', '4'].map(n => ({ ...(n === '4' ? right : wrong), id: n, picture: n, word: n, feedback: n === '4' ? 'Yes! Four groups.' : 'Count the boxes.', reveal: n === '4' ? 'It was 4.' : '' })),
  })
})
/** Short sums on the tiles. */
export const shortSumsRound = readFrom('Which makes 6?', { kind: 'groups', groups: 2, per_group: 3 }, '2 + 4', ['2 + 1', '5 + 2'])
/** A plan in squares to tap (`hotspot_map` `squares`). */
export const squaresRound = http.get(at(paths.round), () => {
  const names = ['A1', 'B1', 'A2', 'B2']
  const base = roundFor('find_country')
  const side = 1 / 2.6
  const box = (i: number): [number, number][] => {
    const [x, y] = [(0.5 + (i % 2)) * side, (i < 2 ? 1.1 : 0.1) * side]
    return [[x, y], [x + side, y], [x + side, y + side], [x, y + side]]
  }
  return HttpResponse.json({
    ...base, prompt: 'Tap square B2.', say: 'Tap square B2.', answer: 'B2',
    options: names.map(n => ({ ...base.options[0]!, id: n, picture: n, word: n, correct: n === 'B2', feedback: n === 'B2' ? 'Yes! B2.' : `No, that is ${n}.`, distractor: n === 'B2' ? '' : 'other_place' })),
    map: { title: 'A plan in squares', aspect: 1, image: '', compass: false, squares: { columns: 2, rows: 2 }, places: [], regions: names.map((id, i) => ({ id, label: `Square ${id}`, points: box(i) })) },
  })
})
/** Which square the tree is in: the same plan, read. */
export const whichSquareRound = http.get(at(paths.round), () => {
  const base = roundFor('number_line')
  return HttpResponse.json({
    ...base, prompt: 'Which square is the tree in?', say: 'Which square is the tree in?', answer: 'B1', drawing: null,
    options: ['A1', 'B1', 'B2'].map(n => ({ ...base.options[0]!, id: n, picture: n, word: n, correct: n === 'B1', feedback: n === 'B1' ? 'Yes! B1.' : 'No.', distractor: n === 'B1' ? '' : 'other_place' })),
    map: { title: 'A plan in squares', aspect: 1, image: '', compass: false, squares: { columns: 2, rows: 2 }, regions: [], places: [['tree', 'noto:deciduous-tree', 2, 1.6], ['house', 'noto:house', 1, 0.6], ['duck pond', 'noto:duck', 1, 1.6], ['castle', 'noto:castle', 2, 0.6]].map(([label, picture, x, y]) => ({ label, picture, x: Number(x) / 2.6, y: Number(y) / 2.6 })) },
  })
})
export const groupsOfRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('groups_of')))
/** A sentence to build from word tiles (`flashtap.sentence_build`). */
export const sentenceRound = http.get(at(paths.round), () => {
  const order = ['capital', 't1', 't0', 't2', 'stop']
  const texts: Record<string, string> = { t0: 'dog', t1: 'the', t2: 'ran', capital: 'Aa', stop: '.' }
  const piece = rounds.order.pieces[0]!
  return HttpResponse.json({
    ...roundFor('order'), prompt: 'Build the sentence you hear.', say: 'Build this sentence. The dog ran.',
    builder: { capital: true, stop: true }, ring: null, read_aloud: false, show: '',
    pieces: ['t0', 't1', 't2', 'capital', 'stop'].map(id => ({ ...piece, id, word: texts[id]!, picture: '', caption: '', drawing: null })),
    places: order.map((id, i) => ({ ...rounds.order.places[0]!, id: `slot-${i}`, word: `word ${i + 1}`, picture: '', takes: [id], holds: 1 })),
    done_feedback: 'Yes! The dog ran.',
  })
})
/** Particles in a box (`flashtap.particle_state`): a liquid. */
export const particleRound = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('groups_of'), prompt: 'Is this a solid, a liquid or a gas?', say: 'Is this a solid, a liquid or a gas?', answer: 'liquid',
  drawing: { kind: 'particles', spacing: 'close', arrangement: 'jumbled', motion: 'slide' },
  options: ['solid', 'liquid', 'gas'].map(k => ({ ...roundFor('groups_of').options[0]!, id: k, picture: k, word: k, correct: k === 'liquid', distractor: k === 'liquid' ? '' : 'same_category', feedback: k === 'liquid' ? 'Yes! It is a liquid.' : 'No, look again.' })),
}))
/** The tilted Earth (`flashtap.daylight`), at the June end of its way round. */
export const daylightRound = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('groups_of'), prompt: 'Which half of the Earth has the longer day?', say: 'Which half of the Earth has the longer day?', answer: 'north',
  drawing: { kind: 'daylight', position: 90 },
  options: ['north', 'south', 'same'].map(k => ({ ...roundFor('groups_of').options[0]!, id: k, picture: k, word: k, correct: k === 'north', distractor: k === 'north' ? '' : 'same_category', feedback: k === 'north' ? 'Yes! The north half leans towards the lamp.' : 'No, look which way the Earth leans.' })),
}))
/** A dot on the globe (`flashtap.globe`), in Africa. */
export const globeRound = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('groups_of'), prompt: 'Which continent is the dot on?', say: 'Which continent is the dot on?', answer: 'Africa',
  drawing: { kind: 'globe', lat: 10, lon: 20 },
  options: ['Africa', 'Asia', 'Europe'].map(k => ({ ...roundFor('groups_of').options[0]!, id: k, picture: k, word: k, correct: k === 'Africa', distractor: k === 'Africa' ? '' : 'same_category', feedback: k === 'Africa' ? 'Yes! That is Africa.' : 'No, look at the shapes around the dot.' })),
}))

/** A circuit (`flashtap.circuit`): a whole loop with its switch off. */
export const circuitRound = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('groups_of'), prompt: 'Will the lamp light?', say: 'Will the lamp light?', answer: 'no',
  drawing: { kind: 'circuit', on: false, wires: [['cell.a', 'switch.a'], ['switch.b', 'lamp.a'], ['lamp.b', 'cell.b']].map(w => w as [string, string]) },
  options: ['yes', 'no'].map(k => ({ ...roundFor('groups_of').options[0]!, id: k, picture: k, word: k, correct: k === 'no', distractor: k === 'no' ? '' : 'other_side', feedback: k === 'no' ? 'Yes! The switch is off.' : 'No, follow the wires.' })),
}))
/** A sorting key (`flashtap.sorting_key`): an animal with no legs and a shell. */
export const keyRound = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('groups_of'), prompt: 'It has no legs. It has a shell. Which animal is it?', say: 'It has no legs. It has a shell. Which animal is it?', answer: 'snail',
  drawing: { kind: 'key', key: { ask: 'Does it have legs?', yes: { ask: 'Does it have wings?', yes: { name: 'bee' }, no: { name: 'spider' } }, no: { ask: 'Does it have a shell?', yes: { name: 'snail' }, no: { name: 'worm' } } } },
  options: ['worm', 'snail', 'bee'].map(k => ({ ...roundFor('groups_of').options[0]!, id: k, picture: k, word: k, correct: k === 'snail', distractor: k === 'snail' ? '' : 'same_category', feedback: k === 'snail' ? 'Yes! It is the snail.' : 'No, try again.' })),
}))
/** A food web (`flashtap.food_web`): who eats the grass. */
export const foodWebRound = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('groups_of'), prompt: 'Which one eats the grass?', say: 'Which one eats the grass?', answer: 'rabbit',
  drawing: { kind: 'food_web', organisms: ['grass', 'rabbit', 'fox', 'snail'], arrows: [['grass', 'rabbit'], ['rabbit', 'fox'], ['grass', 'snail']].map(a => a as [string, string]) },
  options: ['rabbit', 'fox'].map(k => ({ ...roundFor('groups_of').options[0]!, id: k, picture: k, word: k, correct: k === 'rabbit', distractor: k === 'rabbit' ? '' : 'same_category', feedback: k === 'rabbit' ? 'Yes! The rabbit eats the grass.' : 'No, follow the arrows.' })),
}))
/** An array of dots (`flashtap.array_count`), four rows of six. */
export const arrayRound = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('groups_of'), prompt: 'How many dots are there?', say: 'How many dots are there?', answer: 'n24',
  drawing: { kind: 'array', rows: 4, columns: 6 },
  options: [10, 18, 24, 25].map(k => ({ ...roundFor('groups_of').options[0]!, id: `n${k}`, picture: String(k), word: String(k), correct: k === 24, distractor: k === 24 ? '' : k === 10 ? 'wrong_operation' : 'near_number', feedback: k === 24 ? 'Yes! 4 rows of 6 makes 24.' : `No, that's ${k}.` })),
}))
export const blocksForNumberRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('blocks_for_number')))
export const lineForNumberRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('line_for_number')))
export const groupsSumRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('groups_sum')))
export const pictogramCountRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('pictogram_count')))
export const tallyForNumberRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('tally_for_number')))

/** Signs, equals, the missing number and ten more or less, and their held-out forms (0.58.0). */
export const signRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('sign')))
export const whichTrueRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('which_true')))
export const sumGapRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('sum_gap')))
export const tenMoreRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('ten_more')))
export const signWordsRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('sign_words')))
export const makeBalanceRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('make_balance')))
export const gapFilledRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('gap_filled')))
export const tenApartRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('ten_apart')))
export const countNoneRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('count_none')))
/** None at all as an empty plate, and some things on one (`plate`). */
const onAPlate = (items: string[]) => http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('count_none'), drawing: null, display: { kind: 'plate', items }, prompt: 'How many are on the plate?', say: 'How many are on the plate?', answer: String(items.length),
  options: [0, items.length || 1, (items.length || 1) + 1].map(n => ({ ...roundFor('count_none').options[0]!, id: String(n), picture: String(n), word: String(n), correct: n === items.length, distractor: n === items.length ? '' : 'near_number', feedback: n === items.length ? 'Yes!' : 'No, count them again.' })),
}))
export const emptyPlateRound = onAPlate([])
export const fullPlateRound = onAPlate(Array.from({ length: 5 }, () => 'noto:strawberry'))
export const twoPartsRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('two_parts')))
export const fiveAndRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('five_and')))
export const sameNumberGroupRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('same_number_group')))
export const emptyFrameRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('empty_frame')))
export const whichBondRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('which_bond')))
export const fiveFrameRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('five_frame')))
export const sameOrMoreRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('same_or_more')))
export const whatNextRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('what_next')))
export const payExactlyRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('pay_exactly')))
export const missingInPatternRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('missing_in_pattern')))
export const coinsTotalRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('coins_total')))
export const oppositeOfRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('opposite_of')))
export const oppositeHeardRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('opposite_heard')))
/** Put in order by length, Sort in two and their held-out forms (0.64.0): the pieces and tiles are drawn lengths. */
export const orderSizesRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('order_sizes')))
export const sortInTwoRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('sort_in_two')))
export const nextLongerRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('next_longer')))
export const longOrShortRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('long_or_short')))
/** Same first sound (0.44.0): a question set out in two steps before its pictures show, a transfer kind. */
export const sameSound = http.get(at(paths.round), () => HttpResponse.json(roundFor('same_sound')))
/** A story's question (docs/stories.md): a sentence or two for the prompt and a sentence on each tile, not a word or a picture, to
 * check that the text is sized to its tile and the prompt to the screen. */
export const storyQuestionRound = http.get(at(paths.round), () => {
  const base = roundFor('matching')
  const choice = (id: string, text: string, correct: boolean) => ({ ...base.options[0]!, id, picture: text, word: text, caption: '', correct, feedback: correct ? 'Yes! That is what the story says.' : 'No, that is not what the story says.', distractor: correct ? '' : 'random', reveal: '' })
  return HttpResponse.json({
    ...base, mode: 'matching', choices: 3, show: '', hear: '',
    prompt: 'Why did the spoon stay on the table this time, when it fell off before?',
    say: 'Why did the spoon stay on the table this time, when it fell off before?',
    options: [choice('o0', 'The table was still', false), choice('o1', 'Goldilocks put a napkin under the short leg of the table', true), choice('o2', 'The spoon was heavy and sat in the middle', false)],
    answer: 'o1',
  })
})
/** Matching at a step that only says the word (0.64.0): a select-one round whose target is a speaker, not the picture. */
export const matchingHeard = http.get(at(paths.round), () =>
  HttpResponse.json({ ...roundFor('matching'), prompt: 'Listen, then tap the picture.', say: 'Find the cow.', show: 'noto:speaker-high-volume', level: 2 }))
/** The answers of a counting round with its right one made the number that is drawn. */
const answeredBy = (mode: 'counting' | 'quick_look', n: number) => {
  const { options } = roundFor(mode)
  const offered = options.some(o => o.word === `${n}`)
  return { answer: `n${n}`, options: options.map(o => {
    const word = !offered && o.correct ? `${n}` : o.word
    return { ...o, id: `n${word}`, word, picture: word, correct: word === `${n}`, feedback: word === `${n}` ? `Yes! There are ${n}.` : `No, that's ${word}.` }
  }) }
}
/** Counting with the pictures placed (0.127.0): scattered apples, and dots in a circle. */
const arranged = (mode: 'counting' | 'quick_look', item: string, points: [number, number][], how: object) => http.get(at(paths.round), () =>
  HttpResponse.json({ ...roundFor(mode), ...answeredBy(mode, points.length), ...(mode === 'quick_look' ? { exposure_ms: 3_600_000 } : {}), show: points.map(() => item).join(' '), display: { kind: 'arranged', items: points.map(() => item), points, dots: false, ...how } }))
// Laid out by flashtap.laidout, as the server does.
export const scatteredCount = arranged('counting', 'noto:red-apple', [[0.0605, 0.1417], [0.3185, 0.1356], [0.4319, 0.1265], [0.558, 0.1119], [0.1796, 0.3636], [0.571, 0.3882], [0.9436, 0.387], [0.9314, 0.6174], [0.065, 0.8843], [0.9446, 0.8902]], { aspect: 2, size: 0.105 })
export const lineToCount = arranged('counting', 'noto:red-apple', [[0.1, 0.5], [0.3, 0.5], [0.5, 0.5], [0.7, 0.5], [0.9, 0.5]], { aspect: 5, size: 0.168 })
export const quickLookFive = arranged('quick_look', 'noto:duck', [[0.1112, 0.2153], [0.6211, 0.2834], [0.887, 0.2712], [0.1139, 0.7529], [0.8661, 0.7238]], { aspect: 2, size: 0.21 })
export const circleOfDots = arranged('counting', '\u{1F535}', [[0.5, 0.1525], [0.8198, 0.272], [0.8174, 0.7303], [0.5, 0.8475], [0.1802, 0.728], [0.1826, 0.2697]], { aspect: 2, size: 0.1525, dots: true })
/** Which one is pink: six pictures, each with a speaker of its own once the board opens. */
export const whichIsPink = http.get(at(paths.round), () => HttpResponse.json({
  ...roundFor('matching'), choices: 6, prompt: 'Which one is pink?', say: 'Which one is pink?', show: '', say_on_hover: true, answer: 'pig',
  options: ['dress', 'key', 'leopard', 'tractor', 'star', 'pig'].map(w => ({ ...roundFor('matching').options[0]!, id: w, word: w, picture: `noto:${w}`, correct: w === 'pig', feedback: w === 'pig' ? 'Yes! The pig is pink.' : `No, that's a ${w}.` })),
}))
/** A round made before 0.163.0, as a learner's device may still hold: small things in a square, with no size given. */
export const roundMadeBefore = arranged('counting', 'noto:red-apple', [[0.2, 0.1], [0.65, 0.12], [0.4, 0.5]], {})
export const learnersLoading = http.get(at(paths.learners), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const learnersError = http.get(at(paths.learners), down)
export const learnersNone = http.get(at(paths.learners), () => HttpResponse.json([]))
/** Learners added but none has played yet. */
export const learnersUnplayed = http.get(at(paths.learners), () => HttpResponse.json(learners.map(x => ({ ...x, attempts: 0, last_played: null }))))
export const scoreLoading = http.get(at(`${paths.learners}/:id/score`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const scoreError = http.get(at(`${paths.learners}/:id/score`), down)
export const profileLoading = http.get(at(`${paths.learners}/:id/profile`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const profileError = http.get(at(`${paths.learners}/:id/profile`), down)
export const evidenceLoading = http.get(at(`${paths.learners}/:id/skills/:skill/evidence`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const attemptFails = http.post(at(paths.attempts), down)
export const strikeFails = http.post(at(`${paths.attempts}/:id/strike`), down)
export const deleteFails = http.delete(at(`${paths.learners}/:id`), down)
export const sessionError = http.post(at(paths.sessions), down)
export const nextLoading = http.post(at(`${paths.sessions}/:id/next`), async () => { await delay('infinite'); return HttpResponse.json(null) })
/** A game that does not open, and a list of games that cannot be read. */
export const gameFails = http.post(at(`${paths.games}/:id/start`), down)
export const gamesError = http.get(at(`${paths.overrides}/:id/games`), down)
export const nextError = http.post(at(`${paths.sessions}/:id/next`), down)
/** The engine offers a break first, after 10 rounds (a story shows the offer without playing them). */
export const nextBreak = http.post(at(`${paths.sessions}/:id/next`), () => HttpResponse.json({ ...decisionFor(0), action: 'break', round: null, skill: null, skill_title: null, rationale: ['break_due'], why: '10 rounds played so far.', rounds_played: 10 }))
/** The engine ends the session at once, at 20 rounds. */
export const nextEnd = http.post(at(`${paths.sessions}/:id/next`), () => HttpResponse.json({ ...decisionFor(0), action: 'end', round: null, skill: null, skill_title: null, rationale: ['session_cap_rounds'], why: 'A session is 20 rounds at most.', rounds_played: 20 }))
/** A session the engine plans as `plan` says, whatever the mock held: for a story or a screenshot that starts there. */
const planned = (plan: Plan[]) => http.post(at(`${paths.sessions}/:id/next`), async ({ request }) => {
  const { seq } = (await request.json()) as { seq: number }
  mock.nextRequests.push(seq)
  mock.plan = plan
  return HttpResponse.json(decisionFor(seq))
})
/** Rounds from the set made overnight: the ones a grown-up can withdraw from Play. */
export const nextMade = http.post(at(`${paths.sessions}/:id/next`), async ({ request }) => {
  const { seq } = (await request.json()) as { seq: number }
  mock.nextRequests.push(seq)
  const d = decisionFor(seq)
  return HttpResponse.json(d.action === 'round' ? { ...d, policy: 'picker@6', rationale: ['made_ahead'] } : d)
})
/** Every round comes with this sign and short cue (the server's `cues.py`), and with `over` in place of its own. */
export const nextWithCue = (cue: NonNullable<Next['cue']>, over: Partial<NonNullable<Next['round']>> = {}) => http.post(at(`${paths.sessions}/:id/next`), async ({ request }) => {
  const { seq } = (await request.json()) as { seq: number }
  mock.nextRequests.push(seq)
  const d = decisionFor(seq)
  return HttpResponse.json(d.action === 'round' ? { ...d, cue, round: d.round && { ...d.round, ...over } } : d)
})
/** The same, with the reply for the second round kept back until `gate` opens. */
export const nextMadeHeld = (gate: Promise<void>) => http.post(at(`${paths.sessions}/:id/next`), async ({ request }) => {
  const { seq } = (await request.json()) as { seq: number }
  mock.nextRequests.push(seq)
  if (seq === 1) await gate
  return HttpResponse.json({ ...decisionFor(seq), policy: 'picker@6', rationale: ['made_ahead'] })
})
export const withdrawnError = http.get(at(`${paths.made}/withdrawn`), down)
export const madeRoundsEmpty = http.get(at(`${paths.made}/rounds`), () => HttpResponse.json([]))
export const madeRoundsLoading = http.get(at(`${paths.made}/rounds`), async () => { await delay('infinite'); return HttpResponse.json(null) })
export const madeRoundsError = http.get(at(`${paths.made}/rounds`), down)
export const rebuildGoing = http.get(at(`${paths.made}/rebuild`), () => HttpResponse.json({ ...lastNight, state: 'running', size: null }))
export const nightDone = http.get(at(`${paths.made}/rebuild`), () => HttpResponse.json(lastNight))
export const nightFailed = http.get(at(`${paths.made}/rebuild`), () => HttpResponse.json({ ...lastNight, made: 40, carried: 0, failed: ['Only 12 of 40 rounds could be made; the set before stays in play.'] }))
export const rebuildError = http.post(at(`${paths.made}/rebuild`), down)
export const notThisError = http.post(at(`${paths.made}/not-this`), down)
/** A withdrawal whose reply takes a while: the dialog is not to be closed under it. */
export const notThisSlow = http.post(at(`${paths.made}/not-this`), async () => { await delay(150); return HttpResponse.json({ template_id: null, mode: 'counting', pulled: false, withdrawn: 2, version: null }) })
/** A round drawn from a template, chosen by the engine; its check says it is wrong until it is right. */
export const nextTemplate = (round: TemplateRoundOut, check: Record<string, unknown> = { correct: true, score: 1 }) => [
  http.post(at(`${paths.sessions}/:id/next`), () => HttpResponse.json({ ...decisionFor(0), action: 'round', round: null, template_round: round, rationale: ['practise'], why: 'Practising.' })),
  http.post('*/templates/:id/check', () => HttpResponse.json(check)),
]
export const tellFails = http.post(at(`${paths.overrides}/:id/overrides`), down)
export const withdrawFails = http.post(at(`${paths.overrides}/:id/overrides/:override/withdraw`), down)
/** Fox with nothing in how they play that stands out. */
export const profileQuiet = http.get(at(`${paths.learners}/:id/profile`), () => HttpResponse.json({ ...foxProfile, engagement: { ...foxProfile.engagement, hypotheses: [] } }))
/** Fox with a mix-up that could be luck and that no kind of round can offer yet, so nothing checks it but a grown-up. */
export const profileUnchecked = http.get(at(`${paths.learners}/:id/profile`), () =>
  HttpResponse.json({ ...foxProfile, misconceptions: foxProfile.misconceptions.map(m => (m.status === 'unclear' ? { ...m, checks: false } : m)) }),
)
/** Numerals and quantities, and the ten frame that makes five or ten, and their held-out forms (0.74.0). */
export const matchNumberRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('match_number')))
export const framesAndNumbersRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('frames_and_numbers')))
export const howManyMoreRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('how_many_more')))
export const frameForNumberRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('frame_for_number')))
export const frameNeedsRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('frame_needs')))
/** Odd one out by start, Long or short oo and their held-out forms (0.75.0). */
export const oddStartRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('odd_start')))
export const ooSoundRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('oo_sound')))
export const sameStartRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('same_start')))
export const sameOoRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('same_oo')))
export const whichGroupRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('which_group')))
/** Read the er word and its held-out form (0.76.0). */
export const readErRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('read_er')))
/** Breathy or voiced th and its held-out form (0.77.0). */
export const thSoundRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('th_sound')))
export const sameThRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('same_th')))
/** Hear a story and answer and its held-out form (0.88.0). */
export const storyAnswerRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_answer')))
export const storyHeardRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_heard')))
/** The story-structure kinds (0.90.0). */
export const storyFirstRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_first')))
export const storyWhoRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_who')))
export const storyTrueFalseRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_truefalse')))
export const storyCountRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_count')))
export const storyOrderRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_order')))
export const storyRouteRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_route')))
/** The four text kinds from a story's reading (0.95.0). */
export const storyGapRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_gap')))
export const storyOrdinalRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('story_ordinal')))
export const erWordForPictureRound = http.get(at(paths.round), () => HttpResponse.json(roundFor('er_word_for_picture')))

