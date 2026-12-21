// The Flashtap player's Worker (docs/player.md "Player"): sign-in, the next round the step rule picks from a learner's
// journey, judging each answer with the round's own key, the clips, and the activity until Flashtap's sync takes it.
// It has no engine and makes no rounds: Flashtap plans and makes them each night and pushes them here (`/admin/*`).
//
// The learner's page is the play UI Flashtap draws its own rounds with (web/play/), so it gets each round as Flashtap's
// page does, answers and all, to say at once whether a tap was right. The Worker judges again from its own copy and
// logs that, as Flashtap's server does; Flashtap judges a third time on import, and its verdict stands.
//
// A Worker's module may export only its handlers, so its numbers live beside the code they belong to (./auth.ts).
import { checkPassword, cookieFor, cookieLearner, hashPassword, MIN_PASSWORD, MOST_FAILURES, nickKey, signedOut, WINDOW_MS } from './auth'
import { judge, split, type Activity, type FirstAnswer, type Journey, type Meta, type PathEvent, type PlayerAttempt, type Round } from './journey'
import { AWARE, assetContentType, assetHeaders, canonicalJson, decodeAssetKey, isValidAssetKey, isValidReleaseId, parseRelease, resolveUploadContentType } from './releases'
import { answer as answerRule, next as nextRule, start, type Moved, type Walk, type WalkState } from './rule'

export type Env = {
  DB: D1Database
  CLIPS: R2Bucket
  ASSETS?: Fetcher
  ADMIN_TOKEN: string
  COOKIE_SECRET: string
}

type LearnerRow = { id: string; nickname: string; password: string | null; journey_id: string | null; next_journey_id: string | null; walk: string | null }

/** The step rule's state on a journey, and the round on screen: which visit and which of its rounds asked for it. */
type Kept = { journey_id: string; visit: string; n: number; play_id: string | null; state: WalkState; rev?: string }

// Two requests for one learner can overlap (a slow one and its retry, two tabs). Each writes the learner's walk only if
// it is still the one it read (`walk IS ?`), with a fresh `rev`, so the walk it wrote is its own; the rows that go with
// it (an attempt, the moves) are inserted only if the walk is the one it wrote, in the same batch, which D1 runs as one
// transaction. The request that lost reads again and answers with what the winner kept (Codex on #87).
const IF_OURS = 'WHERE (SELECT walk FROM learners WHERE id = ?) = ?'

const ID = /^[0-9a-fA-F-]{8,36}$/ // an id as Flashtap takes one (store.IdText)
const CLIP = /^[0-9a-f]{8,64}\.wav$/ // a clip as the voice store names it: the hash of its sound

class Refused extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json', ...headers } })

async function body<T>(req: Request): Promise<T> {
  try {
    return (await req.json()) as T
  } catch {
    throw new Refused(400, 'The request is not JSON.')
  }
}

const hex = () => crypto.randomUUID().replaceAll('-', '')
const now = () => new Date().toISOString()

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const url = new URL(req.url)
    try {
      if (url.pathname.startsWith('/admin/')) return await admin(req, env, url)
      if (url.pathname.startsWith('/api/')) return await api(req, env, url)
      const clip = /^\/clips\/([^/]+)$/.exec(url.pathname)
      if (clip && req.method === 'GET') return await getClip(env, clip[1])
      if (url.pathname.startsWith('/assets/') && req.method === 'GET') return await getAsset(req, env, url.pathname.slice('/assets/'.length))
      return env.ASSETS ? env.ASSETS.fetch(req) : json({ detail: 'Not found.' }, 404)
    } catch (e) {
      if (e instanceof Refused) return json({ detail: e.message }, e.status)
      throw e
    }
  },
} satisfies ExportedHandler<Env>

// --- the learner's page ---

async function api(req: Request, env: Env, url: URL): Promise<Response> {
  const route = `${req.method} ${url.pathname}`
  if (route === 'POST /api/nickname') return nickname(env, await body<{ nickname?: string }>(req))
  if (route === 'POST /api/sign-in') return signIn(env, await body<{ nickname?: string; password?: string }>(req))
  if (route === 'POST /api/sign-out') return json({}, 200, { 'set-cookie': signedOut })
  if (route === 'GET /api/releases/latest') return getLatestRelease(env)
  const release = /^\/api\/releases\/([^/]+)$/.exec(url.pathname)
  if (release && req.method === 'GET') return getRelease(req, env, release[1])
  const learner = await signedIn(req, env)
  if (route === 'GET /api/me') return me(env, learner)
  if (route === 'POST /api/next') return next(env, learner, await body<{ visit?: string; n?: number }>(req))
  if (route === 'POST /api/answer') return answer(env, learner, await body<AnswerIn>(req))
  throw new Refused(404, 'Not found.')
}

async function learnerByNick(env: Env, nickname: string | undefined): Promise<LearnerRow> {
  const row = await env.DB.prepare('SELECT * FROM learners WHERE nick_key = ?').bind(nickKey(nickname ?? '')).first<LearnerRow>()
  if (!row) throw new Refused(404, 'No learner has that name here. A grown-up adds learners on Flashtap.')
  return row
}

/** Whether a nickname is known, and whether its first sign-in will set its password (`new`) or check it. */
async function nickname(env: Env, b: { nickname?: string }): Promise<Response> {
  const row = await learnerByNick(env, b.nickname)
  return json({ nickname: row.nickname, password: row.password === null ? 'new' : 'set' })
}

async function signIn(env: Env, b: { nickname?: string; password?: string }): Promise<Response> {
  const row = await learnerByNick(env, b.nickname)
  const password = b.password ?? ''
  const key = nickKey(row.nickname)
  const since = new Date(Date.now() - WINDOW_MS).toISOString()
  const failures = await env.DB.prepare('SELECT COUNT(*) AS n FROM sign_in_failures WHERE nick_key = ? AND at > ?').bind(key, since).first<number>('n')
  if ((failures ?? 0) >= MOST_FAILURES) throw new Refused(429, 'Too many wrong passwords. Wait a quarter of an hour, then try again.')
  let kept = row.password
  if (kept === null) {
    // first claim: this sign-in sets the password, unless another device set it a moment ago
    if (password.length < MIN_PASSWORD) throw new Refused(400, `Choose a password of at least ${MIN_PASSWORD} letters or numbers.`)
    kept = await hashPassword(password)
    const set = await env.DB.prepare('UPDATE learners SET password = ? WHERE id = ? AND password IS NULL').bind(kept, row.id).run()
    if (!set.meta.changes) throw new Refused(409, 'That name was claimed a moment ago. Sign in with its password.')
  } else if (!(await checkPassword(password, kept))) {
    await env.DB.prepare('INSERT INTO sign_in_failures (nick_key, at) VALUES (?, ?)').bind(key, now()).run()
    throw new Refused(401, 'That is not the password for this name.')
  }
  await env.DB.prepare('DELETE FROM sign_in_failures WHERE nick_key = ?').bind(key).run()
  return json({ nickname: row.nickname }, 200, { 'set-cookie': await cookieFor(env.COOKIE_SECRET, row.id, kept) })
}

async function signedIn(req: Request, env: Env): Promise<LearnerRow> {
  let row: LearnerRow | null = null
  const id = await cookieLearner(env.COOKIE_SECRET, req.headers.get('cookie'), async id => {
    row = await env.DB.prepare('SELECT * FROM learners WHERE id = ?').bind(id).first<LearnerRow>()
    return row?.password ?? null
  })
  if (!id || !row) throw new Refused(401, 'Sign in first.')
  return row
}

async function metaOf(env: Env, id: string | null): Promise<Meta | null> {
  if (!id) return null
  const m = await env.DB.prepare('SELECT meta FROM journeys WHERE id = ?').bind(id).first<string>('meta')
  return m ? (JSON.parse(m) as Meta) : null
}

/** The learner's name, and the talk and clips of the journey they will play (the next one, if one was pushed). */
async function me(env: Env, row: LearnerRow): Promise<Response> {
  const meta = await metaOf(env, row.next_journey_id ?? row.journey_id)
  if (!meta) return json({ nickname: row.nickname, ready: false })
  const clips = Object.fromEntries(Object.entries(meta.clips).map(([line, file]) => [line, `clips/${file}`]))
  return json({ nickname: row.nickname, ready: true, talk: { lines: meta.talk }, clips: { clips, sounds: [] } })
}

const walkOf = (meta: Meta, state: WalkState): Walk => ({
  topics: meta.topics.map(t => t.shape),
  reviews: meta.reviews.map(t => t.shape),
  rule: meta.rule,
  state,
})

async function roundAt(env: Env, journey: string, p: { review: boolean; topic: number; step: number; index: number }): Promise<Round> {
  const b = await env.DB.prepare('SELECT body FROM rounds WHERE journey_id = ? AND review = ? AND topic = ? AND step = ? AND idx = ?')
    .bind(journey, p.review ? 1 : 0, p.topic, p.step, p.index)
    .first<string>('body')
  if (!b) throw new Error(`journey ${journey} has no round ${JSON.stringify(p)}`)
  return JSON.parse(b) as Round
}

function moveRecords(meta: Meta, learner: string, visit: string, moves: Moved[], attempt: string | null, at: string): PathEvent[] {
  return moves.map(m => ({
    event_id: hex(),
    learner_id: learner,
    session_id: visit,
    journey_id: meta.id,
    kind: m.kind,
    mode: m.topic < 0 ? null : meta.topics[m.topic].mode,
    step_from: m.step_from,
    step_to: m.step_to,
    attempt_id: attempt,
    rule: meta.rule,
    detail: {},
    at,
  }))
}

const insertEvent = (env: Env, e: PathEvent, walk: string) =>
  env.DB.prepare(`INSERT INTO events (event_id, learner_id, record) SELECT ?, ?, ? ${IF_OURS}`).bind(e.event_id, e.learner_id, JSON.stringify(e), e.learner_id, walk)

/** Round `n` of visit `visit`: the one the rule picks, or the same one again when the page asks twice. A new visit
 * starts the journey pushed since the last, from its beginning. */
async function next(env: Env, row: LearnerRow, b: { visit?: string; n?: number }): Promise<Response> {
  const { visit, n } = b
  if (!visit || !ID.test(visit) || !Number.isInteger(n) || n! < 0) throw new Refused(400, 'next needs a visit id and a round number.')
  let kept = row.walk ? (JSON.parse(row.walk) as Kept) : null
  let journeyId = row.journey_id
  let nextJourney = row.next_journey_id
  if (kept && kept.visit === visit && kept.n === n && kept.play_id && kept.state.pending) {
    const meta = (await metaOf(env, kept.journey_id))!
    return json({ play: kept.play_id, round: await roundAt(env, meta.id, kept.state.pending) })
  }
  if (kept?.visit !== visit && nextJourney) {
    journeyId = nextJourney
    nextJourney = null
    kept = null
  }
  const meta = await metaOf(env, journeyId)
  if (!meta) throw new Refused(409, 'Nothing to play yet: Flashtap has not made a journey for this learner.')
  const walk = kept && kept.journey_id === meta.id ? walkOf(meta, kept.state) : start(meta.topics.map(t => t.shape), meta.reviews.map(t => t.shape), meta.rule, meta.seed)
  const [play, moves] = nextRule(walk)
  const id = hex()
  const at = now()
  const stored = JSON.stringify({ journey_id: meta.id, visit, n: n!, play_id: id, state: walk.state, rev: id } satisfies Kept)
  const events = moveRecords(meta, row.id, visit, moves, null, at).map(e => (play.review ? { ...e, mode: meta.reviews[play.topic].mode } : e))
  const [saved] = await env.DB.batch([
    env.DB.prepare('UPDATE learners SET journey_id = ?, next_journey_id = ?, walk = ? WHERE id = ? AND walk IS ?').bind(meta.id, nextJourney, stored, row.id, row.walk),
    ...events.map(e => insertEvent(env, e, stored)),
  ])
  if (!saved.meta.changes) {
    // another request moved the walk on first: if it served this same round, this one gets it too
    const now = await env.DB.prepare('SELECT * FROM learners WHERE id = ?').bind(row.id).first<LearnerRow>()
    const theirs = now?.walk ? (JSON.parse(now.walk) as Kept) : null
    if (theirs?.visit === visit && theirs.n === n && theirs.play_id && theirs.state.pending) {
      return json({ play: theirs.play_id, round: await roundAt(env, theirs.journey_id, theirs.state.pending) })
    }
    throw new Refused(409, 'This round was asked for twice at once. Ask again.')
  }
  return json({ play: id, round: await roundAt(env, meta.id, play) })
}

type AnswerIn = { play?: string; first_answer?: FirstAnswer; tries?: number; outcome?: string; presented_at?: string; answered_at?: string }

/** The first answer to the round on screen, judged with its key and logged, and the rule's moves after it. Sent
 * again (a lost reply), it is answered as before and logged once. */
async function answer(env: Env, row: LearnerRow, b: AnswerIn): Promise<Response> {
  const done = b.play && (await env.DB.prepare('SELECT record FROM attempts WHERE event_id = ?').bind(b.play).first<string>('record'))
  if (done) return json({ right: (JSON.parse(done) as PlayerAttempt).player_correct })
  const kept = row.walk ? (JSON.parse(row.walk) as Kept) : null
  const play = kept?.state.pending
  if (!kept || !play || kept.play_id !== b.play) throw new Refused(409, 'That round is no longer being played.')
  const meta = (await metaOf(env, kept.journey_id))!
  const round = await roundAt(env, meta.id, play)
  const { first_answer, tries, outcome, presented_at, answered_at } = b
  if (!first_answer || !Number.isInteger(tries) || tries! < 1 || tries! > 100 || !['right', 'missed', 'left'].includes(outcome ?? '')) {
    throw new Refused(400, 'An answer needs its first answer, tries and outcome.')
  }
  const times = [presented_at, answered_at]
  if (!times.every(t => typeof t === 'string' && AWARE.test(t) && !Number.isNaN(Date.parse(t))) || Date.parse(answered_at!) < Date.parse(presented_at!)) {
    throw new Refused(400, 'An answer needs when its round was shown and answered, in that order.')
  }
  let right: boolean
  try {
    right = judge(round, first_answer)
  } catch (e) {
    throw new Refused(400, (e as Error).message)
  }
  if (right && (tries !== 1 || outcome !== 'right')) throw new Refused(400, 'The first answer was right, so the round ended there.')
  const attempt: PlayerAttempt = {
    event_id: kept.play_id!,
    learner_id: row.id,
    session_id: kept.visit,
    mode: round.mode,
    version: round.version,
    choices: round.choices,
    seed: round.seed,
    level: round.level,
    content: round.content,
    asked: 'player',
    presented_at: presented_at!,
    answered_at: answered_at!,
    first_answer,
    tries: tries!,
    outcome: outcome as PlayerAttempt['outcome'],
    player_correct: right,
  }
  const walk = walkOf(meta, kept.state)
  const moves = answerRule(walk, right)
  const events = moveRecords(meta, row.id, kept.visit, moves, attempt.event_id, attempt.answered_at)
  const after = JSON.stringify({ ...kept, state: walk.state, rev: hex() } satisfies Kept)
  const [saved] = await env.DB.batch([
    env.DB.prepare('UPDATE learners SET walk = ? WHERE id = ? AND walk IS ?').bind(after, row.id, row.walk),
    env.DB.prepare(`INSERT INTO attempts (event_id, learner_id, record) SELECT ?, ?, ? ${IF_OURS}`).bind(attempt.event_id, row.id, JSON.stringify(attempt), row.id, after),
    ...events.map(e => insertEvent(env, e, after)),
  ])
  if (!saved.meta.changes) {
    // the same answer sent twice at once: the one that landed says how it went
    const theirs = await env.DB.prepare('SELECT record FROM attempts WHERE event_id = ?').bind(attempt.event_id).first<string>('record')
    if (theirs) return json({ right: (JSON.parse(theirs) as PlayerAttempt).player_correct })
    throw new Refused(409, 'That round is no longer being played.')
  }
  return json({ right })
}

async function getClip(env: Env, file: string): Promise<Response> {
  if (!CLIP.test(file)) throw new Refused(404, 'Not found.')
  const o = await env.CLIPS.get(`clips/${file}`)
  if (!o) throw new Refused(404, 'Not found.')
  // a clip is named by the hash of its sound, so it never changes under its name
  return new Response(o.body, { headers: { 'content-type': 'audio/wav', 'cache-control': 'public, max-age=31536000, immutable' } })
}

async function getAsset(req: Request, env: Env, rawTail: string): Promise<Response> {
  const key = decodeAssetKey(rawTail)
  if (!key) {
    // Vite emits the player page's JS/CSS into player/public/assets/, so non-etch paths fall through to ASSETS unless
    // they target R2 namespaces or look like traversal/encoding probes.
    let decoded: string | null = null
    try {
      decoded = rawTail ? decodeURIComponent(rawTail) : null
    } catch {
      decoded = null
    }
    if (
      decoded === null ||
      decoded.startsWith('etch/') ||
      decoded.startsWith('clips/') ||
      decoded.includes('..') ||
      decoded.includes('\\') ||
      decoded.includes('%')
    ) {
      throw new Refused(404, 'Not found.')
    }
    return env.ASSETS ? env.ASSETS.fetch(req) : json({ detail: 'Not found.' }, 404)
  }
  const o = await env.CLIPS.get(key)
  if (!o) throw new Refused(404, 'Not found.')
  return new Response(o.body, { headers: assetHeaders(assetContentType(key)!) })
}

function etagMatches(header: string | null, tag: string): boolean {
  if (!header) return false
  return header.split(',').some(part => {
    const candidate = part.trim()
    return candidate === '*' || candidate === tag || candidate === `W/${tag}`
  })
}

async function getLatestRelease(env: Env): Promise<Response> {
  const manifest = await env.DB.prepare(
    `SELECT r.manifest_json
     FROM active_template_release a
     JOIN template_releases r ON r.release_id = a.release_id
     WHERE a.slot = 1`,
  ).first<string>('manifest_json')
  if (!manifest) throw new Refused(404, 'No active release yet.')
  return new Response(manifest, {
    headers: { 'content-type': 'application/json', 'cache-control': 'no-store' },
  })
}

async function getRelease(req: Request, env: Env, releaseId: string): Promise<Response> {
  if (!isValidReleaseId(releaseId)) throw new Refused(404, 'Not found.')
  const manifest = await env.DB.prepare('SELECT manifest_json FROM template_releases WHERE release_id = ?')
    .bind(releaseId)
    .first<string>('manifest_json')
  if (!manifest) throw new Refused(404, 'Not found.')
  const etag = `"${releaseId}"`
  const cacheControl = 'public, max-age=31536000, immutable'
  if (etagMatches(req.headers.get('if-none-match'), etag)) {
    return new Response(null, { status: 304, headers: { 'cache-control': cacheControl, etag } })
  }
  return new Response(manifest, {
    headers: { 'content-type': 'application/json', 'cache-control': cacheControl, etag },
  })
}

// --- Flashtap's sync (bearer token) ---

type LearnerIn = { id: string; nickname: string; clear_password?: boolean }

async function admin(req: Request, env: Env, url: URL): Promise<Response> {
  const token = req.headers.get('authorization')
  if (!env.ADMIN_TOKEN || token !== `Bearer ${env.ADMIN_TOKEN}`) throw new Refused(401, 'The sync signs in with its token.')
  const route = `${req.method} ${url.pathname}`
  if (route === 'PUT /admin/learners') return putLearners(env, await body<LearnerIn[]>(req))
  const journey = /^\/admin\/journeys\/([^/]+)$/.exec(url.pathname)
  if (journey && req.method === 'PUT') return putJourney(env, journey[1], await body<Journey>(req))
  if (route === 'POST /admin/clips/missing') return missingClips(env, await body<{ files?: string[] }>(req))
  const clip = /^\/admin\/clips\/([^/]+)$/.exec(url.pathname)
  if (clip && req.method === 'PUT') return putClip(env, clip[1], req)
  const activateReleaseRoute = /^\/admin\/releases\/([^/]+)\/activate$/.exec(url.pathname)
  if (activateReleaseRoute && req.method === 'POST') return activateRelease(env, activateReleaseRoute[1])
  const release = /^\/admin\/releases\/([^/]+)$/.exec(url.pathname)
  if (release && req.method === 'PUT') return putRelease(env, release[1], url.searchParams.get('activate'), await body<unknown>(req))
  if (route === 'POST /admin/assets/missing') return missingAssets(env, await body<{ keys?: unknown }>(req))
  if (url.pathname.startsWith('/admin/assets/') && req.method === 'PUT') return putAsset(env, url.pathname.slice('/admin/assets/'.length), req)
  if (route === 'GET /admin/activity') {
    const q = url.searchParams
    return activity(env, Number(q.get('limit') ?? 500), Number(q.get('attempts_after') ?? 0), Number(q.get('events_after') ?? 0))
  }
  if (route === 'POST /admin/activity/taken') return taken(env, await body<{ taken?: string[] }>(req))
  throw new Refused(404, 'Not found.')
}

/** Adds or renames learners; `clear_password` lets the next sign-in claim the name again (a grown-up cleared it). */
async function putLearners(env: Env, learners: LearnerIn[]): Promise<Response> {
  if (!Array.isArray(learners) || !learners.every(l => ID.test(l.id) && nickKey(l.nickname ?? ''))) throw new Refused(400, 'Learners are a list of ids and nicknames.')
  const cleared = learners.filter(l => l.clear_password)
  await env.DB.batch([
    // a cleared name can be claimed again at once, whatever was tried against it before
    ...cleared.map(l => env.DB.prepare('DELETE FROM sign_in_failures WHERE nick_key = ?').bind(nickKey(l.nickname))),
    ...learners.map(l =>
      env.DB.prepare(
        `INSERT INTO learners (id, nickname, nick_key) VALUES (?1, ?2, ?3)
         ON CONFLICT (id) DO UPDATE SET nickname = ?2, nick_key = ?3, password = CASE WHEN ?4 THEN NULL ELSE password END`,
      ).bind(l.id, l.nickname, nickKey(l.nickname), l.clear_password ? 1 : 0),
    ),
  ])
  return json({ learners: learners.length })
}

/** Keeps a learner's next journey: played from their next visit, the one being played left alone till then. */
async function putJourney(env: Env, learner: string, j: Journey): Promise<Response> {
  const row = await env.DB.prepare('SELECT * FROM learners WHERE id = ?').bind(learner).first<LearnerRow>()
  if (!row) throw new Refused(404, 'No such learner: push the learners first.')
  if (j.learner_id !== learner || !ID.test(j.id)) throw new Refused(400, 'That journey is for another learner.')
  let parts: ReturnType<typeof split>
  try {
    parts = split(j)
  } catch (e) {
    throw new Refused(400, (e as Error).message)
  }
  const stale = [row.next_journey_id].filter((x): x is string => !!x && x !== j.id && x !== row.journey_id)
  await env.DB.batch([
    ...stale.flatMap(id => [env.DB.prepare('DELETE FROM rounds WHERE journey_id = ?').bind(id), env.DB.prepare('DELETE FROM journeys WHERE id = ?').bind(id)]),
    env.DB.prepare('INSERT OR REPLACE INTO journeys (id, learner_id, meta) VALUES (?, ?, ?)').bind(j.id, learner, JSON.stringify(parts.meta)),
    env.DB.prepare('DELETE FROM rounds WHERE journey_id = ?').bind(j.id),
    ...parts.rounds.map(r =>
      env.DB.prepare('INSERT INTO rounds (journey_id, review, topic, step, idx, body) VALUES (?, ?, ?, ?, ?, ?)').bind(j.id, r.review ? 1 : 0, r.topic, r.step, r.idx, JSON.stringify(r.body)),
    ),
    env.DB.prepare('UPDATE learners SET next_journey_id = ? WHERE id = ?').bind(j.id, learner),
  ])
  return json({ journey: j.id, rounds: parts.rounds.length })
}

async function missingClips(env: Env, b: { files?: string[] }): Promise<Response> {
  const files = (b.files ?? []).filter(f => CLIP.test(f))
  const missing: string[] = []
  for (const f of files) if (!(await env.CLIPS.head(`clips/${f}`))) missing.push(f)
  return json({ missing })
}

async function putClip(env: Env, file: string, req: Request): Promise<Response> {
  if (!CLIP.test(file)) throw new Refused(400, 'A clip is named by its hash, as the voice store names it.')
  await env.CLIPS.put(`clips/${file}`, await req.arrayBuffer(), { httpMetadata: { contentType: 'audio/wav' } })
  return json({ clip: file }, 201)
}

function parseActivateParam(param: string | null): boolean {
  if (param === null || param === '0' || param === 'false') return false
  if (param === '1' || param === 'true') return true
  throw new Refused(400, 'activate must be 1, 0, true or false.')
}

/** Stores an immutable template release bundle idempotently; returns 409 if release_id already holds different content. */
async function putRelease(env: Env, releaseId: string, activateParam: string | null, raw: unknown): Promise<Response> {
  const activate = parseActivateParam(activateParam)
  let release: ReturnType<typeof parseRelease>
  try {
    release = parseRelease(releaseId, raw)
  } catch (e) {
    throw new Refused(400, (e as Error).message)
  }
  const manifest = canonicalJson(release)
  const at = now()
  const statements: D1PreparedStatement[] = [
    env.DB.prepare(
      'INSERT OR IGNORE INTO template_releases (release_id, created_at, app_version, manifest_json) VALUES (?, ?, ?, ?)',
    ).bind(release.release_id, release.created_at, release.app_version, manifest),
    ...release.templates.map(t =>
      env.DB.prepare(
        `INSERT OR IGNORE INTO release_templates (release_id, template_id, version, content_hash, role, area, spec_json)
         SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7
         WHERE (SELECT manifest_json FROM template_releases WHERE release_id = ?1) = ?8`,
      ).bind(
        release.release_id,
        t.template_id,
        t.version,
        t.content_hash,
        typeof t.spec.role === 'string' ? t.spec.role : null,
        typeof t.spec.area === 'string' ? t.spec.area : null,
        canonicalJson(t.spec),
        manifest,
      ),
    ),
    ...Object.entries(release.input_snapshots).map(([source, snap]) =>
      env.DB.prepare(
        `INSERT OR IGNORE INTO release_snapshots (release_id, source, version_hash, meta_json)
         SELECT ?1, ?2, ?3, ?4
         WHERE (SELECT manifest_json FROM template_releases WHERE release_id = ?1) = ?5`,
      ).bind(release.release_id, source, snap.version_hash, canonicalJson(snap.meta), manifest),
    ),
  ]
  if (activate) {
    statements.push(
      env.DB.prepare(
        `INSERT INTO active_template_release (slot, release_id, activated_at)
         SELECT 1, ?1, ?2
         WHERE (SELECT manifest_json FROM template_releases WHERE release_id = ?1) = ?3
         ON CONFLICT (slot) DO UPDATE SET release_id = excluded.release_id, activated_at = excluded.activated_at`,
      ).bind(release.release_id, at, manifest),
    )
  }
  const results = await env.DB.batch(statements)
  const created = (results[0].meta.changes ?? 0) > 0
  if (!created) {
    const existing = await env.DB.prepare('SELECT manifest_json FROM template_releases WHERE release_id = ?')
      .bind(release.release_id)
      .first<string>('manifest_json')
    if (existing !== manifest) throw new Refused(409, 'That release already exists with different content.')
  }
  return json(
    {
      release_id: release.release_id,
      created,
      activated: activate,
      templates: release.templates.length,
      snapshots: Object.keys(release.input_snapshots).length,
      etch_assets: release.etch_assets.length,
      voice_clips: Object.keys(release.voice_manifest).length,
    },
    created ? 201 : 200,
  )
}

async function activateRelease(env: Env, releaseId: string): Promise<Response> {
  if (!isValidReleaseId(releaseId)) throw new Refused(400, 'release_id is invalid.')
  const exists = await env.DB.prepare('SELECT release_id FROM template_releases WHERE release_id = ?').bind(releaseId).first<string>('release_id')
  if (!exists) throw new Refused(404, 'No such release.')
  const at = now()
  await env.DB.prepare(
    `INSERT INTO active_template_release (slot, release_id, activated_at) VALUES (1, ?, ?)
     ON CONFLICT (slot) DO UPDATE SET release_id = excluded.release_id, activated_at = excluded.activated_at`,
  )
    .bind(releaseId, at)
    .run()
  return json({ release_id: releaseId, activated_at: at })
}

async function missingAssets(env: Env, b: { keys?: unknown }): Promise<Response> {
  if (b.keys !== undefined && (!Array.isArray(b.keys) || !b.keys.every(k => typeof k === 'string'))) {
    throw new Refused(400, 'keys must be a list of asset keys.')
  }
  const seen = new Set<string>()
  const missing: string[] = []
  for (const key of (b.keys as string[] | undefined) ?? []) {
    if (!isValidAssetKey(key) || seen.has(key)) continue
    seen.add(key)
    if (!(await env.CLIPS.head(key))) missing.push(key)
  }
  return json({ missing })
}

async function sha256Hex(bytes: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('')
}

/** Stores an immutable Etch asset in R2; idempotent (200) for identical bytes, 409 for conflicting content. */
async function putAsset(env: Env, rawTail: string, req: Request): Promise<Response> {
  const key = decodeAssetKey(rawTail)
  if (!key) throw new Refused(400, 'An asset key must be a safe etch/*.svg or etch/*.png path.')
  let contentType: ReturnType<typeof resolveUploadContentType>
  try {
    contentType = resolveUploadContentType(key, req.headers.get('content-type'))
  } catch (e) {
    throw new Refused(400, (e as Error).message)
  }
  const bytes = await req.arrayBuffer()
  if (bytes.byteLength === 0) throw new Refused(400, 'An asset body cannot be empty.')
  const sha256 = await sha256Hex(bytes)
  // Atomic create-if-absent keeps immutable Cache-Control honest: existing keys are never overwritten.
  const created = await env.CLIPS.put(key, bytes, {
    onlyIf: { etagDoesNotMatch: '*' },
    httpMetadata: { contentType },
    customMetadata: { sha256 },
  })
  if (created !== null) return json({ key, content_type: contentType, created: true, sha256 }, 201)
  const existing = await env.CLIPS.head(key)
  let existingSha = existing?.customMetadata?.sha256
  if (!existingSha && existing) {
    const obj = await env.CLIPS.get(key)
    if (obj) existingSha = await sha256Hex(await obj.arrayBuffer())
  }
  if (existingSha === sha256) return json({ key, content_type: contentType, created: false, sha256 }, 200)
  throw new Refused(409, 'That asset already exists with different content.')
}

/** What the player recorded and Flashtap has not taken yet, as `flashtap player import` reads it, a page at a time.
 * `after` says where the next page starts in each table: a record Flashtap refused stays here (a person looks at it),
 * so without it a page full of refused records would hide every record behind them (Codex on #88). */
async function activity(env: Env, limit: number, attemptsAfter: number, eventsAfter: number): Promise<Response> {
  const most = Math.min(Math.max(Number.isFinite(limit) ? limit : 500, 1), 5000)
  const from = (n: number) => (Number.isInteger(n) && n > 0 ? n : 0)
  type Row = { at: number; record: string }
  const a = await env.DB.prepare('SELECT rowid AS at, record FROM attempts WHERE rowid > ? ORDER BY rowid LIMIT ?').bind(from(attemptsAfter), most).all<Row>()
  const e = await env.DB.prepare('SELECT rowid AS at, record FROM events WHERE rowid > ? ORDER BY rowid LIMIT ?').bind(from(eventsAfter), most).all<Row>()
  const out: Activity & { after: { attempts: number; events: number } } = {
    format: 'flashtap-player-activity@1',
    attempts: a.results.map(r => JSON.parse(r.record) as PlayerAttempt),
    events: e.results.map(r => JSON.parse(r.record) as PathEvent),
    after: { attempts: a.results.at(-1)?.at ?? from(attemptsAfter), events: e.results.at(-1)?.at ?? from(eventsAfter) },
  }
  return json(out)
}

/** Drops what Flashtap has logged (its import's `taken`). */
async function taken(env: Env, b: { taken?: string[] }): Promise<Response> {
  const ids = (b.taken ?? []).filter(id => ID.test(id))
  if (ids.length) await env.DB.batch(
    ids.flatMap(id => [env.DB.prepare('DELETE FROM attempts WHERE event_id = ?').bind(id), env.DB.prepare('DELETE FROM events WHERE event_id = ?').bind(id)]),
  )
  return json({ dropped: ids.length })
}
