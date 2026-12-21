"""Real Etch loopback integration for the first byte/metadata-only pilot.

Etch is pinned to its source revision for a local embedded database and its real SVG renderer. No configured service,
learner records, model calls or embeddings are involved. The Noto fixture is the actual public Iconify SVG data for only
the raw references this pilot uses; it is an offline copy of the same npm input as the full ``npm pack`` icon set.
"""

import json
from pathlib import Path

import pytest
from etch import db, importer
from etch.cli import create_app as create_etch_app
from etch.models import Picture
from sqlalchemy import select

from flashtap import pictures
from flashtap.etch_pilot import MISSING_CONCEPT_NAMES, PILOT_LOOK, PNG_SIZE, pilot_inventory, validate_pilot_url

NOTO_FIXTURE = Path(__file__).parents[1] / "fixtures/etch-noto-icons.json"


def test_all_192_names_svg_digests_and_pngs_pass_the_real_etch_service(
    live_app, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The shared db resolver checks STRATA_DB_URL before ETCH_DATABASE_URL: override both, never the operator's store.
    url = "sqlite+pysqlite:///" + (tmp_path / "etch.db").as_posix()
    monkeypatch.setenv("STRATA_DB_URL", url)
    monkeypatch.setenv("ETCH_DATABASE_URL", url)
    monkeypatch.setenv("ETCH_HOME", str(tmp_path / "etch-home"))
    references = pilot_inventory()
    missing = tmp_path / "missing-word-concepts.local.json"
    missing.write_text(
        json.dumps([{"ref": raw, "name": name} for raw, name in MISSING_CONCEPT_NAMES.items()]), encoding="utf8"
    )
    with db.session() as session:
        # Real Etch import paths, from Flashtap's real catalogue and the exact Etch seed-name entries, not a fake local
        # resolver or placeholder picture service. Extra catalogue pictures without an icon are explicit import skips.
        imported = importer.import_flashtap(session, pictures.CATALOGUE, {"noto": NOTO_FIXTURE})
        seeded = importer.import_icons(session, missing, {"noto": NOTO_FIXTURE})
        assert (imported.pictures, seeded.pictures) == (175, 17)
        stored_refs = set(session.scalars(select(Picture.source_ref)).all())
        assert stored_refs == {reference.raw_ref for reference in references}

    with live_app(create_etch_app()) as base_url:
        # An explicit URL reaches only this harness's loopback port. All 576 requests are sequential on real sockets.
        report = validate_pilot_url(base_url, png_size=PNG_SIZE)

    assert report.total == report.passed == report.svg_results == report.png_results == 192
    assert report.failed == 0
    assert report.failed_words == ()
    assert report.look == PILOT_LOOK
    assert {asset.png_dimensions for asset in report.assets} == {(PNG_SIZE, PNG_SIZE)}
    assert {asset.svg_sha256 for asset in report.assets} == {
        asset.meta.svg_sha256 for asset in report.assets if asset.meta
    }
    assert all(asset.svg_length and asset.png_length for asset in report.assets)
    assert len({asset.meta.picture_id for asset in report.assets if asset.meta}) == 192
    assert all(
        asset.meta is not None
        and asset.meta.licence == "Apache-2.0"
        and asset.meta.attribution == "Noto Color Emoji, Google, via @iconify-json/noto"
        for asset in report.assets
    )
    assert all(asset.reference.name for asset in report.assets)


def test_seed_entries_equal_the_exact_raw_id_mapping_pinned_at_this_revision() -> None:
    package = Path(importer.__file__).resolve().parent
    seed = package / "seeds/missing-word-concepts.json"
    data = json.loads(seed.read_text(encoding="utf8"))
    assert len(data) == 17
    assert {entry["ref"]: entry["name"] for entry in data} == dict(MISSING_CONCEPT_NAMES)
