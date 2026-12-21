// Shared test fixtures for the player's release and Worker tests (kept out of *.test.ts so Vitest runs each suite once).

export const HASH_A = 'a'.repeat(64)
export const HASH_B = 'b'.repeat(64)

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
