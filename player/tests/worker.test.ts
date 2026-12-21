// The Worker itself, run in workerd through Miniflare with a local D1 (migrated from migrations/) and R2: what Flashtap's
// sync pushes, a learner signing in and playing through the step rule, and the activity the sync takes back.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { build } from 'esbuild'
import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { MOST_FAILURES } from '../src/auth'
import { fixture } from './journey.test'
import { sampleRelease } from './fixtures'
import type { Activity, Journey, Round } from '../src/journey'

const TOKEN = 'a test token, not a real one'
const BASE = 'http://player.test'
const [fresh] = fixture.journeys
const FOX = fresh.learner_id
const OWL = 'e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0'
const VISIT = '0a0a0a0a-0a0a-4a0a-8a0a-0a0a0a0a0a0a'

let mf: Miniflare

beforeAll(async () => {
  const out = await build({ entryPoints: [join(import.meta.dirname, '../src/worker.ts')], bundle: true, format: 'esm', write: false, platform: 'neutral', target: 'es2024' })
  mf = new Miniflare(convertV4MiniflareOptions({
    modules: true,
    script: out.outputFiles[0].text,
    compatibilityDate: '2026-07-01', // as wrangler.toml
    d1Databases: ['DB'],
    r2Buckets: ['CLIPS'],
    bindings: { ADMIN_TOKEN: TOKEN, COOKIE_SECRET: 'a test secret, not a real one' },
  }))
  const db = await mf.getD1Database('DB')
  const dir = join(import.meta.dirname, '../migrations')
  for (const f of readdirSync(dir).sort()) {
    const sql = readFileSync(join(dir, f), 'utf-8').replace(/--.*$/gm, '')
    for (const statement of sql.split(';').map(s => s.trim()).filter(Boolean)) await db.prepare(statement).run()
  }
})

afterAll(() => mf?.dispose())

type Init = { method?: string; body?: unknown; cookie?: string; token?: string | null; raw?: string | Uint8Array; headers?: Record<string, string> }

async function call(path: string, init: Init = {}) {
  const headers: Record<string, string> = { ...init.headers }
  if (init.cookie) headers.cookie = init.cookie
  if (init.token !== null && path.startsWith('/admin/')) headers.authorization = `Bearer ${init.token ?? TOKEN}`
  const res = await mf.dispatchFetch(`${BASE}${path}`, {
    method: init.method ?? (init.body === undefined && init.raw === undefined ? 'GET' : 'POST'),
    headers,
    body: init.raw ?? (init.body === undefined ? undefined : JSON.stringify(init.body)),
  })
  const text = await res.text()
  return { status: res.status, cookie: res.headers.get('set-cookie')?.split(';')[0] ?? '', body: (text ? JSON.parse(text) : null) as any } // eslint-disable-line @typescript-eslint/no-explicit-any
}

const answerTo = (round: Round, right: boolean) => {
  const wrong = round.options.find(o => !o.correct)!.id
  return { first_answer: { option: right ? round.answer : wrong }, tries: right ? 1 : 2, outcome: right ? 'right' : 'missed', presented_at: '2026-11-30T10:00:00Z', answered_at: '2026-11-30T10:00:04Z' }
}

let cookie = ''

describe('the Flashtap player', () => {
  it('takes learners, journeys and clips only from the sync, with its token', async () => {
    expect((await call('/admin/learners', { method: 'PUT', body: [], token: 'wrong' })).status).toBe(401)
    expect((await call('/admin/learners', { method: 'PUT', body: [], token: null })).status).toBe(401)
    expect((await call('/admin/learners', { method: 'PUT', body: [{ id: 'not an id', nickname: 'Fox' }] })).status).toBe(400)
    const put = await call('/admin/learners', { method: 'PUT', body: [{ id: FOX, nickname: 'Fox' }, { id: OWL, nickname: 'Owl' }] })
    expect(put).toMatchObject({ status: 200, body: { learners: 2 } })
    expect((await call(`/admin/journeys/${OWL}`, { method: 'PUT', body: fresh })).status).toBe(400) // another learner's
    expect((await call(`/admin/journeys/${'9'.repeat(32)}`, { method: 'PUT', body: fresh })).status).toBe(404)
    expect((await call(`/admin/journeys/${FOX}`, { method: 'PUT', body: { ...fresh, topics: [] } })).status).toBe(400)
    const j = await call(`/admin/journeys/${FOX}`, { method: 'PUT', body: fresh })
    expect(j.body.journey).toBe(fresh.id)
    expect(j.body.rounds).toBe(fresh.topics.reduce((n, t) => n + t.steps.reduce((m, s) => m + s.rounds.length, 0), 0))

    const clip = 'abc123de.wav'
    expect((await call('/admin/clips/missing', { body: { files: [clip, 'not a clip'] } })).body).toEqual({ missing: [clip] })
    expect((await call(`/admin/clips/${clip}`, { method: 'PUT', raw: new Uint8Array([82, 73, 70, 70]) })).status).toBe(201)
    expect((await call('/admin/clips/bad name', { method: 'PUT', raw: new Uint8Array([1]) })).status).toBe(400)
    expect((await call('/admin/clips/missing', { body: { files: [clip] } })).body).toEqual({ missing: [] })
    const res = await mf.dispatchFetch(`${BASE}/clips/${clip}`)
    expect([res.status, res.headers.get('content-type'), [...new Uint8Array(await res.arrayBuffer())]]).toEqual([200, 'audio/wav', [82, 73, 70, 70]])
    expect((await call('/clips/nothing.wav')).status).toBe(404)
    expect((await call('/clips/abcdef01.wav')).status).toBe(404)
  })

  it('lets a learner claim their name with a password, then asks for it', async () => {
    expect((await call('/api/nickname', { body: { nickname: 'Badger' } })).status).toBe(404)
    expect((await call('/api/nickname', { body: { nickname: ' fox ' } })).body).toEqual({ nickname: 'Fox', password: 'new' })
    expect((await call('/api/me')).status).toBe(401)
    expect((await call('/api/sign-in', { body: { nickname: 'fox', password: 'ab' } })).status).toBe(400) // too short
    const claimed = await call('/api/sign-in', { body: { nickname: 'fox', password: 'fox1' } })
    expect(claimed.status).toBe(200)
    cookie = claimed.cookie
    expect(cookie).toMatch(/^flashtap_player=/)
    expect((await call('/api/nickname', { body: { nickname: 'Fox' } })).body.password).toBe('set')
    expect((await call('/api/sign-in', { body: { nickname: 'Fox', password: 'nope' } })).status).toBe(401)
    expect((await call('/api/sign-in', { body: { nickname: 'Fox', password: 'fox1' } })).status).toBe(200)
    const me = await call('/api/me', { cookie })
    expect(me.body).toMatchObject({ nickname: 'Fox', ready: true, talk: { lines: fresh.talk }, clips: { sounds: [] } })
    expect((await call('/api/sign-out', { body: {} })).cookie).toBe('flashtap_player=')
  })

  it('limits wrong passwords per name', async () => {
    await call('/api/sign-in', { body: { nickname: 'Owl', password: 'owl1' } })
    for (let i = 0; i < MOST_FAILURES; i++) expect((await call('/api/sign-in', { body: { nickname: 'Owl', password: 'wrong' } })).status).toBe(401) // gitleaks:allow (a test password, not a secret)
    expect((await call('/api/sign-in', { body: { nickname: 'Owl', password: 'owl1' } })).status).toBe(429)
    expect((await call('/api/sign-in', { body: { nickname: 'Fox', password: 'fox1' } })).status).toBe(200) // another name is not held up
    expect((await call('/api/next', { cookie: (await call('/api/sign-in', { body: { nickname: 'Fox', password: 'fox1' } })).cookie, body: { visit: 'x', n: 0 } })).status).toBe(400)
  })

  it('plays the journey through the step rule and judges each answer with its key', async () => {
    const first = await call('/api/next', { cookie, body: { visit: VISIT, n: 0 } })
    expect(first.status).toBe(200)
    const t0 = fresh.topics[0]
    expect(first.body.round).toEqual(t0.steps.find(s => s.level === t0.start)!.rounds[0])
    // asked again for the same round (a read that failed), the same round comes back
    expect((await call('/api/next', { cookie, body: { visit: VISIT, n: 0 } })).body.play).toBe(first.body.play)
    expect((await call('/api/answer', { cookie, body: { play: 'f'.repeat(32), ...answerTo(first.body.round, true) } })).status).toBe(409)
    expect((await call('/api/answer', { cookie, body: { play: first.body.play, ...answerTo(first.body.round, true), tries: 2 } })).status).toBe(400)
    expect((await call('/api/answer', { cookie, body: { play: first.body.play, first_answer: { option: 'nope' }, tries: 1, outcome: 'right', presented_at: '2026-11-30T10:00:00Z', answered_at: '2026-11-30T10:00:01Z' } })).status).toBe(400)
    // a time without its offset would refuse the whole import on Flashtap, so the Worker refuses it here
    for (const answered_at of ['2026-11-30T10:00:04', 'yesterday', '2026-11-30T09:00:00Z']) {
      expect((await call('/api/answer', { cookie, body: { play: first.body.play, ...answerTo(first.body.round, true), answered_at } })).status).toBe(400)
    }
    const right = await call('/api/answer', { cookie, body: { play: first.body.play, ...answerTo(first.body.round, true) } })
    expect(right.body).toEqual({ right: true })
    // sent again (its reply was lost), it is answered as before and logged once
    expect((await call('/api/answer', { cookie, body: { play: first.body.play, ...answerTo(first.body.round, true) } })).body).toEqual({ right: true })
    // a new learner steps up after one right answer (the journey's rule), so the next round is a step harder
    expect(fresh.rule.up_after).toBe(1)
    // asked for twice at once (a retry while the first is slow, two tabs), both get the one round, logged once
    const [second, again] = await Promise.all([0, 1].map(() => call('/api/next', { cookie, body: { visit: VISIT, n: 1 } })))
    expect(second.body.round).toEqual(t0.steps.find(s => s.level === t0.start + 1)!.rounds[0])
    expect(again.body).toEqual(second.body)
    // and an answer sent twice at once is judged once, the same way for both
    const sent = { play: second.body.play, ...answerTo(second.body.round, false) }
    const verdicts = await Promise.all([0, 1].map(() => call('/api/answer', { cookie, body: sent })))
    expect(verdicts.map(v => v.body)).toEqual([{ right: false }, { right: false }])
  })

  it('keeps the activity for the sync in the shape Flashtap imports, until it is taken', async () => {
    expect((await call('/admin/activity', { token: 'wrong' })).status).toBe(401)
    const a = (await call('/admin/activity')).body as Activity
    expect(a.format).toBe('flashtap-player-activity@1')
    expect(a.attempts!.map(x => [x.learner_id, x.session_id, x.asked, x.player_correct, x.tries, x.outcome])).toEqual([
      [FOX, VISIT, 'player', true, 1, 'right'],
      [FOX, VISIT, 'player', false, 2, 'missed'],
    ])
    expect(a.events!.map(e => [e.kind, e.step_from, e.step_to, e.attempt_id, e.mode])).toEqual([
      ['step_up', 0, 1, a.attempts![0].event_id, fresh.topics[0].mode],
      ['step_down', 1, 0, a.attempts![1].event_id, fresh.topics[0].mode],
    ])
    expect(a.events![0]).toMatchObject({ journey_id: fresh.id, rule: fresh.rule })
    const taken = [a.attempts![0].event_id, a.events![0].event_id]
    expect((await call('/admin/activity/taken', { body: { taken } })).body).toEqual({ dropped: 2 })
    const left = (await call('/admin/activity')).body as Activity
    expect([left.attempts!.length, left.events!.length]).toEqual([1, 1])
    // a page at a time, from where the last ended: records kept back (refused by Flashtap) do not hide the rest
    const first = (await call('/admin/activity?limit=1')).body
    expect(first.attempts).toEqual(left.attempts)
    const rest = (await call(`/admin/activity?limit=1&attempts_after=${first.after.attempts}&events_after=${first.after.events}`)).body
    expect([rest.attempts.length, rest.events.length, rest.after]).toEqual([0, 0, first.after])
    expect((await call('/admin/activity/taken', { body: { taken: [] } })).body).toEqual({ dropped: 0 })
  })

  it('plays a journey pushed since from the next visit, and a cleared password signs every device out', async () => {
    const [, known] = fixture.journeys
    const pushed: Journey = { ...known, learner_id: FOX }
    expect((await call(`/admin/journeys/${FOX}`, { method: 'PUT', body: pushed })).status).toBe(200)
    // the visit under way carries on with the journey it started
    const same = await call('/api/next', { cookie, body: { visit: VISIT, n: 2 } })
    expect(fresh.topics.flatMap(t => t.steps.flatMap(s => s.rounds))).toContainEqual(same.body.round)
    // a request that loses the race for the walk (another moved it on between its read and its write; Miniflare serves
    // requests one at a time, so a trigger stands in for the other request) writes nothing and says so
    const db = await mf.getD1Database('DB')
    await db.prepare('CREATE TRIGGER lose BEFORE UPDATE OF walk ON learners BEGIN SELECT RAISE(IGNORE); END').run()
    const before = (await call('/admin/activity')).body as Activity
    const lost = await call('/api/answer', { cookie, body: { play: same.body.play, ...answerTo(same.body.round, true) } })
    expect(lost.status).toBe(409)
    await db.prepare('DROP TRIGGER lose').run()
    expect((await call('/admin/activity')).body).toEqual(before)
    expect((await call('/api/answer', { cookie, body: { play: same.body.play, ...answerTo(same.body.round, true) } })).body).toEqual({ right: true })
    await db.prepare('CREATE TRIGGER lose BEFORE UPDATE OF walk ON learners BEGIN SELECT RAISE(IGNORE); END').run()
    expect((await call('/api/next', { cookie, body: { visit: VISIT, n: 3 } })).status).toBe(409)
    await db.prepare('DROP TRIGGER lose').run()
    const visit = '0b0b0b0b-0b0b-4b0b-8b0b-0b0b0b0b0b0b'
    const fromNew = await call('/api/next', { cookie, body: { visit, n: 0 } })
    const k0 = known.topics[0]
    expect(fromNew.body.round).toEqual(k0.steps.find(s => s.level === k0.start)!.rounds[0])
    expect((await call('/admin/learners', { method: 'PUT', body: [{ id: FOX, nickname: 'Fox', clear_password: true }] })).status).toBe(200)
    expect((await call('/api/me', { cookie })).status).toBe(401)
    expect((await call('/api/nickname', { body: { nickname: 'Fox' } })).body.password).toBe('new')
  })

  it('says when there is nothing to play yet', async () => {
    const owl = await call('/admin/learners', { method: 'PUT', body: [{ id: OWL, nickname: 'Owl', clear_password: true }] })
    expect(owl.status).toBe(200)
    const c = (await call('/api/sign-in', { body: { nickname: 'Owl', password: 'owl2' } })).cookie
    expect(c).toBeTruthy()
    expect((await call('/api/me', { cookie: c })).body).toEqual({ nickname: 'Owl', ready: false })
    expect((await call('/api/next', { cookie: c, body: { visit: VISIT, n: 0 } })).status).toBe(409)
    expect((await call('/api/nothing', { cookie: c })).status).toBe(404)
    expect((await call('/admin/nothing')).status).toBe(404)
    expect((await call('/api/sign-in', { raw: 'not json' })).status).toBe(400)
    expect((await call('/elsewhere')).status).toBe(404) // no page built into this test's Worker
  })

  it('migrates and enforces release immutability, idempotency, activation, and indexing in D1', async () => {
    const rel1 = sampleRelease()
    const rel2 = sampleRelease({ release_id: 'flashtap-20261221T150000Z', app_version: '0.124.0' })

    // admin auth required on all release endpoints
    expect((await call(`/admin/releases/${rel1.release_id}`, { method: 'PUT', body: rel1, token: 'wrong' })).status).toBe(401)
    expect((await call(`/admin/releases/${rel1.release_id}/activate`, { method: 'POST', token: null })).status).toBe(401)
    // no active release yet
    expect((await call('/api/releases/latest')).status).toBe(404)
    expect((await call(`/api/releases/${rel1.release_id}`)).status).toBe(404)
    expect((await call('/api/releases/..%2Fbad')).status).toBe(404)
    // invalid payloads and reserved id
    expect((await call('/admin/releases/latest', { method: 'PUT', body: sampleRelease({ release_id: 'latest' }) })).status).toBe(400)
    expect((await call(`/admin/releases/${rel1.release_id}?activate=maybe`, { method: 'PUT', body: rel1 })).status).toBe(400)
    expect((await call(`/admin/releases/${rel1.release_id}`, { method: 'PUT', body: rel2 })).status).toBe(400)
    expect((await call(`/admin/releases/${rel1.release_id}`, { method: 'PUT', body: { ...rel1, created_at: '2026-12-21T14:15:00' } })).status).toBe(400)
    expect((await call(`/admin/releases/${rel1.release_id}/activate`, { method: 'POST' })).status).toBe(404)
    expect((await call('/admin/releases/latest/activate', { method: 'POST' })).status).toBe(400)

    // store release 1 without activating
    const put1 = await call(`/admin/releases/${rel1.release_id}`, { method: 'PUT', body: rel1 })
    expect(put1).toMatchObject({
      status: 201,
      body: { release_id: rel1.release_id, created: true, activated: false, templates: 2, snapshots: 2, etch_assets: 2, voice_clips: 1 },
    })
    expect((await call('/api/releases/latest')).status).toBe(404)

    // GET specific release returns immutable headers, ETag, and 304 on matching If-None-Match
    const got1 = await mf.dispatchFetch(`${BASE}/api/releases/${rel1.release_id}`)
    expect(got1.status).toBe(200)
    expect(got1.headers.get('content-type')).toBe('application/json')
    expect(got1.headers.get('cache-control')).toBe('public, max-age=31536000, immutable')
    expect(got1.headers.get('etag')).toBe(`"${rel1.release_id}"`)
    expect(await got1.json()).toEqual(rel1)
    for (const inm of [`"${rel1.release_id}"`, `W/"${rel1.release_id}"`, `"other", "${rel1.release_id}"`, '*']) {
      const notMod = await mf.dispatchFetch(`${BASE}/api/releases/${rel1.release_id}`, { headers: { 'if-none-match': inm } })
      expect(notMod.status, inm).toBe(304)
      expect(notMod.headers.get('etag')).toBe(`"${rel1.release_id}"`)
      expect(notMod.headers.get('cache-control')).toBe('public, max-age=31536000, immutable')
    }
    expect((await mf.dispatchFetch(`${BASE}/api/releases/${rel1.release_id}`, { headers: { 'if-none-match': '"other"' } })).status).toBe(200)
    expect((await mf.dispatchFetch(`${BASE}/api/releases/missing-rel`, { headers: { 'if-none-match': '*' } })).status).toBe(404)

    // indexed D1 rows created and active pointer enforces single slot
    const db = await mf.getD1Database('DB')
    const indexedTpls = await db.prepare('SELECT template_id, version, role, area FROM release_templates WHERE release_id = ? ORDER BY template_id')
      .bind(rel1.release_id).all()
    expect(indexedTpls.results).toEqual([
      { template_id: 'find_country', version: 2, role: 'transfer', area: 'geography' },
      { template_id: 'matching', version: 1, role: 'practice', area: 'words' },
    ])
    const indexedSnaps = await db.prepare('SELECT source, version_hash FROM release_snapshots WHERE release_id = ? ORDER BY source')
      .bind(rel1.release_id).all()
    expect(indexedSnaps.results).toEqual([
      { source: 'curriculum_bundle', version_hash: 'v2.0.0-abc123' },
      { source: 'etch_manifest', version_hash: '0123456789abcdef' },
    ])

    // idempotent re-upload with reordered object keys returns 200 created=false
    const reordered = { voice_manifest: rel1.voice_manifest, etch_assets: rel1.etch_assets, input_snapshots: rel1.input_snapshots, templates: rel1.templates, app_version: rel1.app_version, created_at: rel1.created_at, release_id: rel1.release_id }
    expect(await call(`/admin/releases/${rel1.release_id}`, { method: 'PUT', body: reordered })).toMatchObject({
      status: 200,
      body: { release_id: rel1.release_id, created: false, activated: false },
    })

    // mismatched content under same release_id is rejected with 409 and never activates or mutates
    const mutated = sampleRelease({ app_version: '9.9.9' })
    expect((await call(`/admin/releases/${rel1.release_id}?activate=1`, { method: 'PUT', body: mutated })).status).toBe(409)
    expect((await call('/api/releases/latest')).status).toBe(404)
    expect((await call(`/api/releases/${rel1.release_id}`)).body.app_version).toBe('0.123.1')

    // activate release 1 explicitly
    const act1 = await call(`/admin/releases/${rel1.release_id}/activate`, { method: 'POST' })
    expect(act1.status).toBe(200)
    expect(act1.body.release_id).toBe(rel1.release_id)
    const latest1 = await mf.dispatchFetch(`${BASE}/api/releases/latest`)
    expect(latest1.status).toBe(200)
    expect(latest1.headers.get('cache-control')).toBe('no-store')
    expect(latest1.headers.get('etag')).toBeNull()
    expect(await latest1.json()).toEqual(rel1)
    await expect(db.prepare('INSERT INTO active_template_release (slot, release_id, activated_at) VALUES (2, ?, ?)').bind(rel1.release_id, '2026-12-21T15:00:00Z').run()).rejects.toThrow()

    // upload & activate release 2 in one call
    expect(await call(`/admin/releases/${rel2.release_id}?activate=1`, { method: 'PUT', body: rel2 })).toMatchObject({
      status: 201,
      body: { release_id: rel2.release_id, created: true, activated: true },
    })
    expect((await call('/api/releases/latest')).body.release_id).toBe(rel2.release_id)

    // re-activating release 1 via idempotent PUT ?activate=true switches active pointer back
    expect(await call(`/admin/releases/${rel1.release_id}?activate=true`, { method: 'PUT', body: rel1 })).toMatchObject({
      status: 200,
      body: { release_id: rel1.release_id, created: false, activated: true },
    })
    expect((await call('/api/releases/latest')).body.release_id).toBe(rel1.release_id)

    // simulated concurrent race where another writer inserted different content before INSERT OR IGNORE
    const rel3 = sampleRelease({ release_id: 'flashtap-20261221T160000Z' })
    await db.prepare('CREATE TRIGGER race_rel BEFORE INSERT ON template_releases BEGIN SELECT RAISE(IGNORE); END').run()
    expect((await call(`/admin/releases/${rel3.release_id}?activate=1`, { method: 'PUT', body: rel3 })).status).toBe(409)
    await db.prepare('DROP TRIGGER race_rel').run()
    expect((await call('/api/releases/latest')).body.release_id).toBe(rel1.release_id)
  })

  it('diffs, stores, and serves R2-backed Etch assets with strict validation and security headers', async () => {
    const svgKey = 'etch/map:uk-countries.svg'
    const pngKey = 'etch/cow.png'
    const svgBody = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>'
    const pngBytes = new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10])

    // auth checks
    expect((await call('/admin/assets/missing', { body: { keys: [svgKey] }, token: 'wrong' })).status).toBe(401)
    expect((await call(`/admin/assets/${svgKey}`, { method: 'PUT', raw: svgBody, token: null })).status).toBe(401)

    // missing diffing validates type, deduplicates, and ignores invalid keys
    expect((await call('/admin/assets/missing', { body: { keys: 'not-a-list' } })).status).toBe(400)
    expect((await call('/admin/assets/missing', { body: { keys: [svgKey, svgKey, pngKey, 'clips/abc123de.wav', 'etch/../x.svg'] } })).body)
      .toEqual({ missing: [svgKey, pngKey] })

    // invalid uploads rejected
    for (const badPath of [
      '/admin/assets/cow.svg',
      '/admin/assets/clips/abc123de.wav',
      '/admin/assets/etch/%2e%2e/clips/abc123de.wav',
      '/admin/assets/etch/foo%5cbar.svg',
      '/admin/assets/etch/evil.html',
      '/admin/assets/missing',
    ]) {
      expect((await call(badPath, { method: 'PUT', raw: svgBody })).status, badPath).toBe(400)
    }
    expect((await call(`/admin/assets/${svgKey}`, { method: 'PUT', raw: new Uint8Array([]) })).status).toBe(400)
    expect((await call(`/admin/assets/${svgKey}`, { method: 'PUT', raw: svgBody, headers: { 'content-type': 'text/html' } })).status).toBe(400)
    expect((await call(`/admin/assets/${pngKey}`, { method: 'PUT', raw: pngBytes, headers: { 'content-type': 'image/svg+xml' } })).status).toBe(400)

    // upload SVG via raw path (string body defaults to text/plain) and PNG via percent-encoded key
    expect(await call(`/admin/assets/${svgKey}`, { method: 'PUT', raw: svgBody })).toMatchObject({
      status: 201,
      body: { key: svgKey, content_type: 'image/svg+xml', created: true },
    })
    // re-uploading identical bytes is idempotent (200 created=false); different bytes under the same key conflict (409)
    expect(await call(`/admin/assets/${svgKey}`, { method: 'PUT', raw: svgBody })).toMatchObject({
      status: 200,
      body: { key: svgKey, content_type: 'image/svg+xml', created: false },
    })
    expect((await call(`/admin/assets/${svgKey}`, { method: 'PUT', raw: '<svg xmlns="http://www.w3.org/2000/svg"/>' })).status).toBe(409)
    // pre-existing R2 object without customMetadata.sha256 still compares content bytes
    const r2 = await mf.getR2Bucket('CLIPS')
    const legacyKey = 'etch/legacy.svg'
    await r2.put(legacyKey, svgBody, { httpMetadata: { contentType: 'image/svg+xml' } })
    expect(await call(`/admin/assets/${legacyKey}`, { method: 'PUT', raw: svgBody })).toMatchObject({
      status: 200,
      body: { key: legacyKey, content_type: 'image/svg+xml', created: false },
    })
    expect((await call(`/admin/assets/${legacyKey}`, { method: 'PUT', raw: '<svg/>' })).status).toBe(409)
    expect(await call(`/admin/assets/${encodeURIComponent(pngKey)}`, { method: 'PUT', raw: pngBytes, headers: { 'content-type': 'image/png' } })).toMatchObject({
      status: 201,
      body: { key: pngKey, content_type: 'image/png', created: true },
    })
    expect((await call('/admin/assets/missing', { body: { keys: [svgKey, pngKey] } })).body).toEqual({ missing: [] })

    // retrieve SVG via both raw and percent-encoded paths with immutable + nosniff + sandboxed CSP
    for (const path of [`/assets/${svgKey}`, `/assets/${encodeURIComponent(svgKey)}`]) {
      const res = await mf.dispatchFetch(`${BASE}${path}`)
      expect(res.status, path).toBe(200)
      expect(res.headers.get('content-type')).toBe('image/svg+xml')
      expect(res.headers.get('cache-control')).toBe('public, max-age=31536000, immutable')
      expect(res.headers.get('x-content-type-options')).toBe('nosniff')
      expect(res.headers.get('content-security-policy')).toContain('sandbox')
      expect(res.headers.get('content-security-policy')).toContain("default-src 'none'")
      expect(await res.text()).toBe(svgBody)
    }

    // retrieve PNG with immutable + nosniff and no SVG CSP
    const pngRes = await mf.dispatchFetch(`${BASE}/assets/${pngKey}`)
    expect(pngRes.status).toBe(200)
    expect(pngRes.headers.get('content-type')).toBe('image/png')
    expect(pngRes.headers.get('cache-control')).toBe('public, max-age=31536000, immutable')
    expect(pngRes.headers.get('x-content-type-options')).toBe('nosniff')
    expect(pngRes.headers.get('content-security-policy')).toBeNull()
    expect([...new Uint8Array(await pngRes.arrayBuffer())]).toEqual([...pngBytes])

    // missing and traversal reads return 404 without touching clips
    for (const path of ['/assets/etch/missing.svg', '/assets/etch/%2e%2e/clips/abc123de.wav', '/assets/clips/abc123de.wav', '/assets/etch/x.html']) {
      expect((await call(path)).status, path).toBe(404)
    }
  })

  it('falls through to ASSETS for Vite page bundles under /assets/* without shadowing R2 guards', async () => {
    const out = await build({ entryPoints: [join(import.meta.dirname, '../src/worker.ts')], bundle: true, format: 'esm', write: false, platform: 'neutral', target: 'es2024' })
    const withAssets = new Miniflare(convertV4MiniflareOptions({
      modules: true,
      script: out.outputFiles[0].text,
      compatibilityDate: '2026-07-01',
      d1Databases: ['DB'],
      r2Buckets: ['CLIPS'],
      bindings: { ADMIN_TOKEN: TOKEN, COOKIE_SECRET: 'a test secret, not a real one' },
      serviceBindings: {
        ASSETS: async (req: Request) => new Response(`static:${new URL(req.url).pathname}`, { headers: { 'content-type': 'text/javascript' } }),
      },
    }))
    try {
      const js = await withAssets.dispatchFetch(`${BASE}/assets/index-abc123.js`)
      expect(js.status).toBe(200)
      expect(await js.text()).toBe('static:/assets/index-abc123.js')
      for (const blocked of ['/assets/etch/missing.svg', '/assets/etch/%2e%2e/clips/abc123de.wav', '/assets/clips/abc123de.wav', '/assets/etch/x.html', '/assets/%252e%252e/x']) {
        expect((await withAssets.dispatchFetch(`${BASE}${blocked}`)).status, blocked).toBe(404)
      }
    } finally {
      await withAssets.dispose()
    }
  })
})
