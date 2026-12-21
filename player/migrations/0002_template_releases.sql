-- Immutable template release bundles exported by Flashtap (src/flashtap/templates/export.py,
-- docs/tech/code/learning-architecture/round-templates.md §7). Releases are append-only and never overwritten under the
-- same release_id; a single-row pointer selects the active release served to edge/offline clients.

CREATE TABLE template_releases (
  release_id TEXT PRIMARY KEY,        -- e.g. flashtap-20261221T141500Z
  created_at TEXT NOT NULL,           -- timezone-aware ISO-8601 timestamp from export
  app_version TEXT NOT NULL,          -- Flashtap version that built the release
  manifest_json TEXT NOT NULL         -- canonical release.json payload (immutable once stored)
);

-- Single-row pointer to the active release served by GET /api/releases/latest.
CREATE TABLE active_template_release (
  slot INTEGER PRIMARY KEY CHECK (slot = 1),
  release_id TEXT NOT NULL REFERENCES template_releases (release_id),
  activated_at TEXT NOT NULL
);

-- Indexed template metadata extracted from each release for inspection without parsing manifest_json.
CREATE TABLE release_templates (
  release_id TEXT NOT NULL REFERENCES template_releases (release_id),
  template_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  content_hash TEXT NOT NULL,
  role TEXT,                          -- spec.role (practice | transfer | placement | diagnostic)
  area TEXT,                          -- spec.area
  spec_json TEXT NOT NULL,
  PRIMARY KEY (release_id, template_id)
);
CREATE INDEX release_templates_by_template ON release_templates (template_id, release_id);

-- Indexed input snapshot metadata extracted from each release.
CREATE TABLE release_snapshots (
  release_id TEXT NOT NULL REFERENCES template_releases (release_id),
  source TEXT NOT NULL,
  version_hash TEXT NOT NULL,
  meta_json TEXT NOT NULL,
  PRIMARY KEY (release_id, source)
);
CREATE INDEX release_snapshots_by_hash ON release_snapshots (source, version_hash);
