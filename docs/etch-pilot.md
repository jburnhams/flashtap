# Etch pilot: exact metadata and byte verification

This is the **first, deliberately small** Flashtap→Etch slice. `src/flashtap/etch_pilot.py` builds an exact inventory
and checks it against a real Etch service. It is **not** a template exporter, template store, source resolver, replica of
Etch's transport, publishing pipeline or evidence of production rollout. Replay, template export and template-write
integration remain for the shared `EtchAssetSnapshots` contract and the existing template-owner API; the pilot does not
call those interfaces before they exist or invent a substitute.

## Inventory

The checked-in lexicon has **71 level-0 and 121 later picture words: 192 distinct picture references**. For each word,
`pilot_inventory()` retains:

- Flashtap's learner-facing `word`, level and ordered phonemes;
- the exact descriptive public `name` for the current `noto` look;
- the raw `noto:` (or possible future `lucide:`) reference and whether its name came from
  `src/flashtap/pictures/catalogue.json` or Etch 66bd57c1e3c734606c31655ec0bb1afba7503152's
  `src/etch/seeds/missing-word-concepts.json`.

175 raw ids are in the current picture catalogue; exactly 17 use the Etch seed entries. The inventory verifies all 192,
with a unique raw id and canonical name each, and refuses a changed level split, unknown, stale/additional or colliding
mapping. There is no missing-picture skip, guessed pronunciation, embedding, fuzzy or nearest match, or invented
canonical name. In particular:

| Learner word | Raw id (provenance only) | Public Etch name |
| --- | --- | --- |
| apple | `noto:red-apple` | red apple |
| mother | `noto:woman` | woman |
| thumb | `noto:thumbs-up` | thumbs up |
| ten | `noto:keycap-10` | keycap 10 |
| black square | `noto:black-large-square` | black square |
| orange diamond | `noto:large-orange-diamond` | orange diamond |

The `word` and `name` are separate because the current stores do not always use the same learner-facing label. Raw ids
remain in reports to explain where a reference came from; they are never used as public Etch names, and `noto:` or
`lucide:` is refused in a name on inventory construction.

## Validation API

```python
from flashtap.etch_pilot import PilotValidationError, validate_pilot, validate_pilot_url
from strata_python.clients.etch import EtchClient

report = validate_pilot(EtchClient(base_url="http://127.0.0.1:<port>"))
# Or, for a command implemented by the parent application's existing CLI/registry:
report = validate_pilot_url("http://127.0.0.1:<port>", png_size=128)
```

The producer/CLI **must supply an explicit base URL** or its own real shared `EtchClient`; the pilot imports no host,
secret, model-service or production setting and cannot quietly select an operator's configured remote. The caller owns
its CLI registration in this bounded slice. Requests are deliberately sequential rather than opening one task per
asset; each three requests (metadata, SVG and PNG) target the exact same name and selected look.

For every asset, the helper checks the positive picture id, canonical name, `noto` look, imported-illustration kind,
`spec_version` (none for these imports) and regions when present. If Etch adds a `sounds` member, it must exactly equal
the word pack's ordered phonemes; Flashtap's own sounds are retained as inventory metadata either way. No pronunciation
is inferred. SVG bytes must start with `<svg` (after whitespace) and their SHA-256 must equal `meta.svg_sha256`.
The PNG's IHDR must equal the requested size. Its SHA-256 independently identifies the **returned PNG encoding**, not
the SVG. `X-Etch-Sha256` identifies the SVG master and is never treated as a PNG digest.

A `PilotReport` retains every attempted word, raw/source provenance, public name, look, metadata, SVG/PNG byte lengths
and digests, PNG dimensions and errors. Its summary gives precise total/passed/failed/SVG/PNG counts and failing words
with reasons. All three endpoints are attempted for each asset, then `PilotValidationError` raises with the whole
partial report if anything failed. A missing meta/SVG/PNG response is a failure, not a skip; the following words are
still checked.

Small loopback error tests use strata-python's scripted fixture. The integration test uses real Etch via the shared
`live_app` fixture with its own native renderer and temporary embedded SQLite database. Each imported SVG is rendered
by Etch into a real PNG; neither a resolver, HTTP client nor raw PNG byte response is faked. All **192** assets are
exercised at **128×128** with happy-path assertions for every name, declared SVG digest and independent PNG digest.
The test overrides both `STRATA_DB_URL` (which takes precedence in the shared resolver) and `ETCH_DATABASE_URL`, so a
configured remote site or database cannot be selected accidentally. Ambient model settings are isolated by the
hermetic suite, and no model calls, learner records, private data or external-network requests are used.
**Retrying `db.upgrade()` after any Etch-table creation is prohibited**: a second Etch migration would try to drop
unrelated story tables it shares with the current model, removing waiting room rows.

The required dependency changes are deliberately small, but both are recorded for integration review. The client
revision `55651b141c36a360bedf211b5567138dd74480d3` is 1.0.14. The older client released on PyPI uses the
ambiguous raw-`/svg`-suffix route rather than query-safe routing for names containing slashes. Etch pins a still older
shared revision; uv's temporary source and test override reconciles one shared 1.0.14 for the app and tests, retaining
ordinary Pydantic and test-tool requirements. When a shared release containing both the schema fix and query-safe
routing lands on PyPI, restore its ordinary bounded version requirement and remove these temporary source/override
settings.

Etch itself is **development/test-only**, pinned at 66bd57c1e3c734606c31655ec0bb1afba7503152. It is imported only
in tests, not in Flashtap production code, model services or an alternative transport. It forces a newer SQLAlchemy
and shared database test plugin than baseline; retaining their old explicit tool overrides would break metadata
reconciliation. The shared model adds `judge_preset` after that baseline, so the new generated nullable story-score
column is required and reviewed in this slice. Flashtap adds and keeps only this additive migration; no other model
or migration has changed. Db schema tests verify SQLite and ephemeral PostgreSQL along with normal story tests.

## Reproduce the offline integration fixture

`tests/fixtures/etch-noto-icons.json` holds the actual public SVG bodies for all 192 pilot refs, subset from the complete
`@iconify-json/noto@1.2.10` `icons.json` (Apache-2.0, Noto Color Emoji via the Iconify package). No artwork is editable
in or generated by this slice. Keeping only the exact used icons avoids checking the whole npm package into a Python
application, while the subset still includes all 175 catalogue sources and all 17 seed sources. Read the fixture's
README for the extraction/update procedure and always check the real package's licence.

```bash
uv sync --locked
uv run pytest tests/unit/test_etch_pilot.py --cov=flashtap.etch_pilot --cov-fail-under=0
uv run pytest tests/integration/test_etch_pilot_service.py -p no:randomly
```

## Deliberate next boundary

Keep the current lexicon→source manifest reconciliation as an explicit input, including the 175+17 mapping drift listed
above. When shared `EtchAssetSnapshots` is ready, adapt this audited inventory/verification report to that shared API.
The parent template owner must define the one producer, site/schema, CLI or job registration, id/version and provenance
fields, importer wiring, link/data helpers and UI theme. Only then prove a production round, menu return, asset counts
and bytes on a local main Pyrostore and replay/export it. Stage-2 broad word coverage and all maps/manipulatives are
outside this first slice.
