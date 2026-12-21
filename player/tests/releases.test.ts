import { describe, expect, it } from 'vitest'
import {
  assetContentType,
  assetHeaders,
  canonicalJson,
  decodeAssetKey,
  isValidAssetKey,
  isValidReleaseId,
  parseRelease,
  resolveUploadContentType,
} from '../src/releases'

const HASH_A = 'a'.repeat(64)
const HASH_B = 'b'.repeat(64)

export function sampleRelease(overrides: Record<string, unknown> = {}) {
  return {
    release_id: 'flashtap-20261221T141500Z',
    created_at: '2026-12-21T14:15:00+00:00',
    app_version: '0.123.1',
    templates: [
      {
        template_id: 'matching',
        version: 1,
        content_hash: HASH_A,
        spec: { schema_version: 1, id: 'matching', role: 'practice', area: 'words', title: 'Matching' },
      },
      {
        template_id: 'find_country',
        version: 2,
        content_hash: HASH_B,
        spec: { schema_version: 1, id: 'find_country', role: 'transfer', area: 'geography', title: 'Find country' },
      },
    ],
    input_snapshots: {
      curriculum_bundle: { version_hash: 'v2.0.0-abc123', meta: { skills: 486 }, payload: { skills: [] } },
      etch_manifest: { version_hash: '0123456789abcdef', meta: { count: 902 }, payload: { assets: [] } },
    },
    etch_assets: [
      { name: 'cow', look: 'early', svg_sha256: '', r2_key: 'etch/cow.svg' },
      { name: 'map:uk-countries', look: 'early', svg_sha256: HASH_A, r2_key: 'etch/map:uk-countries.svg' },
    ],
    voice_manifest: { hi: 'voice/clips/abc123de.wav' },
    ...overrides,
  }
}

describe('release validation', () => {
  it('accepts a release bundle matching export.py and canonicalises object key order', () => {
    const a = parseRelease('flashtap-20261221T141500Z', sampleRelease())
    const b = parseRelease('flashtap-20261221T141500Z', {
      voice_manifest: { hi: 'voice/clips/abc123de.wav' },
      etch_assets: [
        { r2_key: 'etch/cow.svg', svg_sha256: '', look: 'early', name: 'cow' },
        { r2_key: 'etch/map:uk-countries.svg', svg_sha256: HASH_A.toUpperCase(), look: 'early', name: 'map:uk-countries' },
      ],
      input_snapshots: {
        etch_manifest: { payload: { assets: [] }, meta: { count: 902 }, version_hash: '0123456789abcdef' },
        curriculum_bundle: { payload: { skills: [] }, meta: { skills: 486 }, version_hash: 'v2.0.0-abc123' },
      },
      templates: [
        { spec: { title: 'Matching', area: 'words', role: 'practice', id: 'matching', schema_version: 1 }, content_hash: HASH_A.toUpperCase(), version: 1, template_id: 'matching' },
        { spec: { title: 'Find country', area: 'geography', role: 'transfer', id: 'find_country', schema_version: 1 }, content_hash: HASH_B, version: 2, template_id: 'find_country' },
      ],
      app_version: '0.123.1',
      created_at: '2026-12-21T14:15:00+00:00',
      release_id: 'flashtap-20261221T141500Z',
    })
    expect(canonicalJson(a)).toBe(canonicalJson(b))
    expect(a.templates[0].content_hash).toBe(HASH_A)
    expect(a.etch_assets[1].svg_sha256).toBe(HASH_A)
  })

  it('rejects invalid release ids, reserved latest id, and malformed bundles', () => {
    expect(isValidReleaseId('flashtap-20261221T141500Z')).toBe(true)
    expect(isValidReleaseId('v1.2.3')).toBe(true)
    for (const bad of ['', 'latest', '../etc', 'a..b', 'a/b', '.hidden', 'has space', 'a'.repeat(129)]) {
      expect(isValidReleaseId(bad), bad).toBe(false)
    }

    const rid = 'flashtap-20261221T141500Z'
    const badCases: [string, unknown][] = [
      ['not object', []],
      ['extra top field', sampleRelease({ unexpected: true })],
      ['mismatched release_id', sampleRelease({ release_id: 'other-rel' })],
      ['naive timestamp', sampleRelease({ created_at: '2026-12-21T14:15:00' })],
      ['bad date', sampleRelease({ created_at: '2026-99-99T00:00:00Z' })],
      ['non-string app_version', sampleRelease({ app_version: 123 })],
      ['templates not array', sampleRelease({ templates: {} })],
      ['duplicate template_id', sampleRelease({ templates: [sampleRelease().templates[0], sampleRelease().templates[0]] })],
      ['bad version', sampleRelease({ templates: [{ ...sampleRelease().templates[0], version: 0 }] })],
      ['bad content_hash', sampleRelease({ templates: [{ ...sampleRelease().templates[0], content_hash: 'short' }] })],
      ['mismatched spec.id', sampleRelease({ templates: [{ ...sampleRelease().templates[0], spec: { id: 'other' } }] })],
      ['bad schema_version', sampleRelease({ templates: [{ ...sampleRelease().templates[0], spec: { schema_version: 2 } }] })],
      ['bad role', sampleRelease({ templates: [{ ...sampleRelease().templates[0], spec: { role: 'secret' } }] })],
      ['bad area', sampleRelease({ templates: [{ ...sampleRelease().templates[0], spec: { area: 42 } }] })],
      ['bad snapshot container', sampleRelease({ input_snapshots: [] })],
      ['missing snapshot payload', sampleRelease({ input_snapshots: { etch: { version_hash: 'abc12345', meta: {} } } })],
      ['bad snapshot hash', sampleRelease({ input_snapshots: { etch: { version_hash: '../bad', meta: {}, payload: {} } } })],
      ['bad snapshot meta', sampleRelease({ input_snapshots: { etch: { version_hash: 'abc12345', meta: [], payload: {} } } })],
      ['bad snapshot source key', sampleRelease({ input_snapshots: { 'bad..src': { version_hash: 'abc12345', meta: {}, payload: {} } } })],
      ['bad etch_assets type', sampleRelease({ etch_assets: {} })],
      ['bad etch_assets sha', sampleRelease({ etch_assets: [{ name: 'cow', look: 'early', svg_sha256: 'xyz', r2_key: 'etch/cow.svg' }] })],
      ['bad etch_assets key', sampleRelease({ etch_assets: [{ name: 'cow', look: 'early', svg_sha256: '', r2_key: 'clips/cow.svg' }] })],
      ['duplicate etch_assets key', sampleRelease({ etch_assets: [sampleRelease().etch_assets[0], sampleRelease().etch_assets[0]] })],
      ['bad voice_manifest type', sampleRelease({ voice_manifest: [] })],
      ['bad voice_manifest prefix', sampleRelease({ voice_manifest: { hi: 'clips/abc.wav' } })],
      ['bad voice_manifest traversal', sampleRelease({ voice_manifest: { hi: 'voice/../secret.wav' } })],
    ]
    for (const [label, body] of badCases) {
      expect(() => parseRelease(rid, body), label).toThrow()
    }
    const protoPayload = JSON.parse('{"__proto__":{"polluted":true}}')
    expect(() => parseRelease(rid, sampleRelease({ input_snapshots: protoPayload }))).toThrow('forbidden key')
    expect(() => parseRelease(rid, sampleRelease({ voice_manifest: protoPayload }))).toThrow('forbidden key')
  })

  it('handles __proto__ keys safely in canonicalJson', () => {
    const obj = JSON.parse('{"z":1,"__proto__":{"a":2},"a":3}')
    expect(canonicalJson(obj)).toBe('{"__proto__":{"a":2},"a":3,"z":1}')
    expect(({} as { a?: number }).a).toBeUndefined()
  })
})

describe('etch asset keys and headers', () => {
  it('validates and decodes safe etch asset keys while blocking traversal and collisions', () => {
    for (const good of ['etch/cow.svg', 'etch/map:uk-countries.svg', 'etch/diagram:plant-parts.svg', 'etch/icons/star_1.png']) {
      expect(isValidAssetKey(good), good).toBe(true)
      expect(decodeAssetKey(good)).toBe(good)
      expect(decodeAssetKey(encodeURIComponent(good))).toBe(good)
    }
    for (const bad of [
      '',
      'cow.svg',
      'clips/abc123de.wav',
      'clips/cow.svg',
      'etch/../clips/abc123de.wav',
      'etch/%2e%2e/clips/abc123de.wav',
      'etch/%252e%252e/cow.svg',
      'etch/foo\\bar.svg',
      'etch//cow.svg',
      'etch/.hidden.svg',
      'etch/a..b.svg',
      'etch/cow.html',
      'etch/cow.svg ',
      'etch/cow%00.svg',
      'etch/%E0%A4%A.svg',
    ]) {
      expect(decodeAssetKey(bad), bad).toBeNull()
    }
  })

  it('resolves content types and emits immutable security headers', () => {
    expect(assetContentType('etch/cow.svg')).toBe('image/svg+xml')
    expect(assetContentType('etch/cow.png')).toBe('image/png')
    expect(assetContentType('etch/cow.txt')).toBeNull()

    expect(resolveUploadContentType('etch/cow.svg', null)).toBe('image/svg+xml')
    expect(resolveUploadContentType('etch/cow.svg', 'application/octet-stream')).toBe('image/svg+xml')
    expect(resolveUploadContentType('etch/cow.svg', 'image/svg+xml; charset=utf-8')).toBe('image/svg+xml')
    expect(resolveUploadContentType('etch/cow.svg', 'text/plain;charset=UTF-8')).toBe('image/svg+xml')
    expect(resolveUploadContentType('etch/cow.png', 'image/png')).toBe('image/png')
    expect(() => resolveUploadContentType('etch/cow.svg', 'text/html')).toThrow()
    expect(() => resolveUploadContentType('etch/cow.svg', 'image/png')).toThrow()
    expect(() => resolveUploadContentType('etch/cow.png', 'image/svg+xml')).toThrow()
    expect(() => resolveUploadContentType('etch/cow.png', 'text/plain')).toThrow()

    expect(assetHeaders('image/svg+xml')).toEqual({
      'content-type': 'image/svg+xml',
      'cache-control': 'public, max-age=31536000, immutable',
      'x-content-type-options': 'nosniff',
      'content-security-policy': "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox",
    })
    expect(assetHeaders('image/png')).toEqual({
      'content-type': 'image/png',
      'cache-control': 'public, max-age=31536000, immutable',
      'x-content-type-options': 'nosniff',
    })
  })
})
