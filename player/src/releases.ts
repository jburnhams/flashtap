// Portable template release bundles exported by Flashtap (`src/flashtap/templates/export.py`,
// docs/tech/code/learning-architecture/round-templates.md §7) and R2-backed Etch asset validation/headers.

/** A timezone-aware ISO-8601 timestamp (matches Flashtap's AwareDatetime). */
export const AWARE = /^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d)$/i

const RELEASE_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/
const TEMPLATE_ID = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$/
const CONTENT_HASH = /^[0-9a-f]{64}$/i
const SHA256_OPT = /^(?:[0-9a-f]{64})?$/i
const VERSION_HASH = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$/
// Matches `export.py`'s `f"etch/{name}.svg"` (including prefixed names like `map:uk-countries` and future `.png`
// renders) while keeping R2 keys disjoint from `clips/` and free of traversal or control characters.
const ASSET_KEY = /^etch\/[A-Za-z0-9][A-Za-z0-9._:-]*(?:\/[A-Za-z0-9][A-Za-z0-9._:-]*)*\.(?:svg|png)$/
const UNSAFE_KEYS = new Set(['__proto__', 'constructor', 'prototype'])
const ROLES = new Set(['practice', 'transfer', 'placement', 'diagnostic'])
const RELEASE_TOP_KEYS = new Set([
  'release_id',
  'created_at',
  'app_version',
  'templates',
  'input_snapshots',
  'etch_assets',
  'voice_manifest',
])

export type AssetContentType = 'image/svg+xml' | 'image/png'

export type ReleaseTemplateEntry = {
  template_id: string
  version: number
  content_hash: string
  spec: Record<string, unknown>
}

export type ReleaseSnapshotEntry = {
  version_hash: string
  meta: Record<string, unknown>
  payload: unknown
}

export type ReleaseEtchAsset = {
  name: string
  look: string
  svg_sha256: string
  r2_key: string
}

export type ReleaseBundle = {
  release_id: string
  created_at: string
  app_version: string
  templates: ReleaseTemplateEntry[]
  input_snapshots: Record<string, ReleaseSnapshotEntry>
  etch_assets: ReleaseEtchAsset[]
  voice_manifest: Record<string, string>
}

const isRecord = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v)
const hasControl = (s: string): boolean => /[\x00-\x1f\x7f]/.test(s) // eslint-disable-line no-control-regex

export function isValidReleaseId(id: string): boolean {
  return id !== 'latest' && RELEASE_ID.test(id) && !id.includes('..')
}

export function isValidAssetKey(key: string): boolean {
  return ASSET_KEY.test(key) && !key.includes('..')
}

export function decodeAssetKey(rawTail: string): string | null {
  if (!rawTail) return null
  let decoded: string
  try {
    decoded = decodeURIComponent(rawTail)
  } catch {
    return null
  }
  return isValidAssetKey(decoded) ? decoded : null
}

export function assetContentType(key: string): AssetContentType | null {
  if (key.endsWith('.svg')) return 'image/svg+xml'
  if (key.endsWith('.png')) return 'image/png'
  return null
}

/** Validates an uploaded asset's declared Content-Type against its extension; returns the canonical stored type. */
export function resolveUploadContentType(key: string, header: string | null): AssetContentType {
  const expected = assetContentType(key)
  if (!expected) throw new Error('Only .svg and .png Etch assets are supported.')
  const raw = header?.split(';', 1)[0].trim().toLowerCase() ?? ''
  if (!raw || raw === 'application/octet-stream' || raw === expected) return expected
  // `fetch` defaults string bodies (e.g. raw SVG text) to text/plain when no Content-Type header is set.
  if (expected === 'image/svg+xml' && raw === 'text/plain') return expected
  throw new Error(`Content-Type ${raw} does not match ${expected}.`)
}

export function assetHeaders(contentType: AssetContentType): Record<string, string> {
  const headers: Record<string, string> = {
    'content-type': contentType,
    'cache-control': 'public, max-age=31536000, immutable',
    'x-content-type-options': 'nosniff',
  }
  if (contentType === 'image/svg+xml') {
    headers['content-security-policy'] = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox"
  }
  return headers
}

function sortValue(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(sortValue)
  if (isRecord(value)) {
    const out: Record<string, unknown> = {}
    for (const key of Object.keys(value).sort()) {
      Object.defineProperty(out, key, { value: sortValue(value[key]), enumerable: true, configurable: true, writable: true })
    }
    return out
  }
  return value
}

/** Deterministic JSON serialisation so equivalent uploads with reordered object keys match byte for byte. */
export const canonicalJson = (value: unknown): string => JSON.stringify(sortValue(value))

function assertSafeObjectKeys(obj: Record<string, unknown>, label: string): void {
  for (const key of Object.keys(obj)) {
    if (UNSAFE_KEYS.has(key)) throw new Error(`${label} contains a forbidden key: ${key}.`)
  }
}

function parseTemplate(raw: unknown, index: number, seen: Set<string>): ReleaseTemplateEntry {
  if (!isRecord(raw)) throw new Error(`templates[${index}] must be an object.`)
  const { template_id, version, content_hash, spec } = raw
  if (typeof template_id !== 'string' || !TEMPLATE_ID.test(template_id) || template_id.includes('..')) {
    throw new Error(`templates[${index}].template_id is invalid.`)
  }
  if (seen.has(template_id)) throw new Error(`Duplicate template_id in release: ${template_id}.`)
  seen.add(template_id)
  if (!Number.isInteger(version) || (version as number) < 1) {
    throw new Error(`templates[${index}].version must be a positive integer.`)
  }
  if (typeof content_hash !== 'string' || !CONTENT_HASH.test(content_hash)) {
    throw new Error(`templates[${index}].content_hash must be a 64-character SHA-256 hex string.`)
  }
  if (!isRecord(spec)) throw new Error(`templates[${index}].spec must be an object.`)
  if (spec.id !== undefined && spec.id !== template_id) {
    throw new Error(`templates[${index}].spec.id must match template_id.`)
  }
  if (spec.schema_version !== undefined && spec.schema_version !== 1) {
    throw new Error(`templates[${index}].spec.schema_version must be 1.`)
  }
  if (spec.role !== undefined && (typeof spec.role !== 'string' || !ROLES.has(spec.role))) {
    throw new Error(`templates[${index}].spec.role is invalid.`)
  }
  if (spec.area !== undefined && typeof spec.area !== 'string') {
    throw new Error(`templates[${index}].spec.area must be a string.`)
  }
  return { template_id, version: version as number, content_hash: content_hash.toLowerCase(), spec }
}

function parseSnapshots(raw: unknown): Record<string, ReleaseSnapshotEntry> {
  if (!isRecord(raw)) throw new Error('input_snapshots must be an object.')
  assertSafeObjectKeys(raw, 'input_snapshots')
  const out: Record<string, ReleaseSnapshotEntry> = {}
  for (const [source, entry] of Object.entries(raw)) {
    if (!source || hasControl(source) || source.includes('..')) {
      throw new Error(`input_snapshots source key is invalid: ${source}.`)
    }
    if (!isRecord(entry)) throw new Error(`input_snapshots.${source} must be an object.`)
    if (typeof entry.version_hash !== 'string' || !VERSION_HASH.test(entry.version_hash) || entry.version_hash.includes('..')) {
      throw new Error(`input_snapshots.${source}.version_hash is invalid.`)
    }
    if (!isRecord(entry.meta)) throw new Error(`input_snapshots.${source}.meta must be an object.`)
    if (!Object.prototype.hasOwnProperty.call(entry, 'payload')) {
      throw new Error(`input_snapshots.${source}.payload is required.`)
    }
    out[source] = { version_hash: entry.version_hash, meta: entry.meta, payload: entry.payload }
  }
  return out
}

function parseEtchAssets(raw: unknown): ReleaseEtchAsset[] {
  if (!Array.isArray(raw)) throw new Error('etch_assets must be an array.')
  const seen = new Set<string>()
  return raw.map((item, index) => {
    if (!isRecord(item)) throw new Error(`etch_assets[${index}] must be an object.`)
    const { name, look, svg_sha256, r2_key } = item
    if (typeof name !== 'string' || !name || hasControl(name)) {
      throw new Error(`etch_assets[${index}].name must be a non-empty string.`)
    }
    if (typeof look !== 'string') throw new Error(`etch_assets[${index}].look must be a string.`)
    if (typeof svg_sha256 !== 'string' || !SHA256_OPT.test(svg_sha256)) {
      throw new Error(`etch_assets[${index}].svg_sha256 must be empty or a 64-character SHA-256 hex string.`)
    }
    if (typeof r2_key !== 'string' || !isValidAssetKey(r2_key)) {
      throw new Error(`etch_assets[${index}].r2_key is invalid.`)
    }
    if (seen.has(r2_key)) throw new Error(`Duplicate etch_assets r2_key in release: ${r2_key}.`)
    seen.add(r2_key)
    return { name, look, svg_sha256: svg_sha256.toLowerCase(), r2_key }
  })
}

function parseVoiceManifest(raw: unknown): Record<string, string> {
  if (!isRecord(raw)) throw new Error('voice_manifest must be an object.')
  assertSafeObjectKeys(raw, 'voice_manifest')
  const out: Record<string, string> = {}
  for (const [line, key] of Object.entries(raw)) {
    if (typeof key !== 'string' || !key.startsWith('voice/') || key.length <= 'voice/'.length || key.includes('..') || key.includes('\\') || hasControl(key)) {
      throw new Error(`voice_manifest entry for ${line} must be a valid voice/ object key.`)
    }
    out[line] = key
  }
  return out
}

/** Validates a release bundle against the URL release_id and `src/flashtap/templates/export.py`'s JSON contract. */
export function parseRelease(urlReleaseId: string, raw: unknown): ReleaseBundle {
  if (!isValidReleaseId(urlReleaseId)) throw new Error('release_id is invalid.')
  if (!isRecord(raw)) throw new Error('A release bundle must be a JSON object.')
  for (const key of Object.keys(raw)) {
    if (!RELEASE_TOP_KEYS.has(key)) throw new Error(`Unexpected release field: ${key}.`)
  }
  if (raw.release_id !== urlReleaseId) throw new Error('release_id in the body must match the URL.')
  if (typeof raw.created_at !== 'string' || !AWARE.test(raw.created_at) || Number.isNaN(Date.parse(raw.created_at))) {
    throw new Error('created_at must be a timezone-aware ISO-8601 timestamp.')
  }
  if (typeof raw.app_version !== 'string') throw new Error('app_version must be a string.')
  if (!Array.isArray(raw.templates)) throw new Error('templates must be an array.')
  const seenTemplates = new Set<string>()
  const templates = raw.templates.map((t, i) => parseTemplate(t, i, seenTemplates))
  return {
    release_id: urlReleaseId,
    created_at: raw.created_at,
    app_version: raw.app_version,
    templates,
    input_snapshots: parseSnapshots(raw.input_snapshots),
    etch_assets: parseEtchAssets(raw.etch_assets),
    voice_manifest: parseVoiceManifest(raw.voice_manifest),
  }
}
