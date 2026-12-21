"""Tests for canonical upstream `strata-etch` map and taxonomy/research wordlist snapshots."""

from __future__ import annotations

import hashlib
import random
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from strata_python.templates import (
    EmptyModel,
    EtchAsset,
    GeneratorRegistry,
    Step,
    VerificationContext,
    Wording,
    verify_template,
)
from strata_python.templates.store import TemplateStore

from flashtap import content, lexicon, snapshots
from flashtap.learners import models
from flashtap.mechanics import Mode
from flashtap.templates.families.maps_cycles import (
    BUILDERS,
    GENERATORS,
    HotspotMapGenerator,
    HotspotMapParams,
    _parse_region_dicts,
)
from flashtap.templates.seed import (
    build_verification_context,
    catalogue_assets,
    seed_database,
)


def test_snapshot_files_match_manifest_sha256() -> None:
    manifest = snapshots.load_manifest()
    for filename, meta in manifest["files"].items():
        path = snapshots.SNAPSHOTS_DIR / filename
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest == meta["sha256"], filename


def test_etch_map_snapshots_match_geography_pack_and_aliases() -> None:
    etch_maps = snapshots.load_etch_maps()
    assert set(etch_maps) == {"map:uk", "map:world"}
    assert snapshots.load_etch_map("uk") == etch_maps["map:uk"]
    assert snapshots.load_etch_map("map:uk-countries") == etch_maps["map:uk"]
    assert snapshots.load_etch_map("map:world-continents") == etch_maps["map:world"]
    assert snapshots.load_etch_map("does-not-exist") is None

    pack_maps = content.load().maps
    for map_id, pmap in pack_maps.items():
        smap = etch_maps[f"map:{map_id}"]
        assert smap.aspect == pmap.aspect
        assert smap.title == pmap.title
        assert smap.svg_sha256
        assert len(smap.regions) == len(pmap.regions)
        for sreg, preg in zip(smap.regions, pmap.regions, strict=True):
            assert sreg["id"] == preg.id
            assert sreg["label"] == preg.label
            assert sreg["shape"] == "polygon"
            assert sreg["points"] == [[float(x), float(y)] for x, y in preg.points]

    assets = catalogue_assets()
    for map_name, smap in etch_maps.items():
        assert assets[map_name].svg_sha256 == smap.svg_sha256
        assert assets[map_name].region_ids == tuple(r["id"] for r in smap.regions)
        assert assets[map_name].region(smap.regions[0]["id"]) == smap.regions[0]


def test_hotspot_map_reads_pinned_etch_regions_and_falls_back_cleanly() -> None:
    gen = HotspotMapGenerator()
    step = Step(label="map", scaffolding="supported", choices=4)
    custom_regions = (
        {
            "id": "alpha",
            "label": "Alpha",
            "shape": "polygon",
            "points": [[0.1, 0.1], [0.4, 0.1], [0.4, 0.4], [0.1, 0.4]],
        },
        {
            "id": "beta",
            "label": "Beta",
            "shape": "polygon",
            "points": [[0.6, 0.6], [0.9, 0.6], [0.9, 0.9], [0.6, 0.9]],
        },
    )
    pinned_ctx = VerificationContext(
        curriculum_skills=frozenset(),
        curriculum_misconceptions=frozenset(),
        curriculum_scales={},
        input_sources=frozenset({"etch"}),
        etch_assets={"map:custom": EtchAsset(name="map:custom", look="early", regions=custom_regions)},
    )
    built = gen.generate(
        pinned_ctx, HotspotMapParams(map_id="custom", variant="find"), EmptyModel(), Wording(), step, random.Random(0)
    )
    assert built.stimulus["map"]["title"] == "map:custom"
    assert built.stimulus["map"]["aspect"] == 1.0
    assert {r["id"] for r in built.stimulus["map"]["regions"]} == {"alpha", "beta"}
    assert gen.check(built.key, {"point": (0.25, 0.25) if built.answer == "alpha" else (0.75, 0.75)}).correct is True

    # Dict-of-dicts region shape from older pinned snapshots is accepted directly too.
    dict_ctx = VerificationContext(
        curriculum_skills=frozenset(),
        curriculum_misconceptions=frozenset(),
        curriculum_scales={},
        input_sources=frozenset({"etch"}),
        etch_assets={
            "map:uk": EtchAsset(
                name="map:uk",
                look="early",
                regions={
                    "north": {"label": "North", "points": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.4], [0.1, 0.4]]},
                    "south": {"label": "South", "points": [[0.1, 0.6], [0.9, 0.6], [0.9, 0.9], [0.1, 0.9]]},
                },
            )
        },
    )
    dict_built = gen.generate(
        dict_ctx, HotspotMapParams(map_id="uk", variant="find"), EmptyModel(), Wording(), step, random.Random(0)
    )
    assert {r["id"] for r in dict_built.stimulus["map"]["regions"]} == {"north", "south"}

    # Legacy string-only region IDs and absent etch_assets fall back to the packaged Etch map snapshot.
    for fallback_ctx in (
        VerificationContext(
            curriculum_skills=frozenset(),
            curriculum_misconceptions=frozenset(),
            curriculum_scales={},
            input_sources=frozenset({"etch"}),
            etch_assets={"map:uk": EtchAsset(name="map:uk", look="early", regions=("scotland", "england"))},
        ),
        VerificationContext(
            curriculum_skills=frozenset(),
            curriculum_misconceptions=frozenset(),
            curriculum_scales={},
            input_sources=frozenset({"etch"}),
            etch_assets=None,
        ),
    ):
        fb_built = gen.generate(
            fallback_ctx, HotspotMapParams(map_id="uk", variant="find"), EmptyModel(), Wording(), step, random.Random(1)
        )
        assert {r["id"] for r in fb_built.stimulus["map"]["regions"]} == {
            "scotland",
            "england",
            "wales",
            "northern_ireland",
        }

    assert _parse_region_dicts(()) is None
    assert _parse_region_dicts("not-a-container") is None
    assert _parse_region_dicts({"a": "not-a-dict"}) is None
    assert _parse_region_dicts([{"id": "a"}]) is None


def test_db_etch_manifest_persists_geometry_and_digest_changes(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'snaps.db'}")
    models.Base.metadata.create_all(eng)
    try:
        seed_database(eng)
        ctx = build_verification_context(eng)
        assert ctx.etch_assets is not None
        uk = ctx.etch_assets["map:uk"]
        assert uk.svg_sha256 == snapshots.load_etch_maps()["map:uk"].svg_sha256
        assert isinstance(uk.regions, tuple)
        assert isinstance(uk.regions[0], dict)
        assert "points" in uk.regions[0]

        reg = GeneratorRegistry()
        for gen in GENERATORS:
            reg.register(gen)
        for mode in (Mode.FIND_COUNTRY, Mode.FIND_CONTINENT, Mode.WHICH_COUNTRY, Mode.WHICH_CONTINENT):
            report = verify_template(BUILDERS[mode](mode), reg, ctx, mode="draft", seeds=20)
            assert report.ok, report.issues

        # Dict-of-dicts region payloads restore cleanly and bad region payloads are rejected.
        store = TemplateStore(eng, models.TEMPLATES)
        store.save_snapshot(
            "etch_manifest",
            "dict-regions",
            {},
            {
                "map:uk": {
                    "look": "early",
                    "svg_sha256": "abc",
                    "regions": {"r1": {"label": "R1", "points": [[0.1, 0.1], [0.5, 0.1], [0.3, 0.5]]}},
                }
            },
        )
        restored = build_verification_context(eng, snapshot_hashes={"etch_manifest": "dict-regions"})
        assert restored.etch_assets is not None
        assert restored.etch_assets["map:uk"].svg_sha256 == "abc"
        assert isinstance(restored.etch_assets["map:uk"].regions, dict)
        assert restored.snapshots["etch_manifest"] == "dict-regions"
        assert restored.snapshots["etch_manifest"] != ctx.snapshots["etch_manifest"]

        store.save_snapshot("etch_manifest", "bad-regions", {}, {"map:uk": {"look": "early", "regions": "oops"}})
        with pytest.raises(ValueError, match="regions must be a list or object"):
            build_verification_context(eng, snapshot_hashes={"etch_manifest": "bad-regions"})

        # Mutating a single polygon vertex in the packaged asset context changes the computed etch_manifest hash.
        from unittest.mock import patch

        base_hash = build_verification_context().snapshots["etch_manifest"]
        base_assets = dict(catalogue_assets())
        mutated_uk = EtchAsset(
            name="map:uk",
            look="early",
            svg_sha256=uk.svg_sha256,
            regions=(
                {
                    "id": "scotland",
                    "label": "Scotland",
                    "shape": "polygon",
                    "points": [[0.43, 0.02], [0.62, 0.06], [0.7, 0.18]],
                },
            ),
        )
        with patch("flashtap.templates.seed.catalogue_assets", return_value={**base_assets, "map:uk": mutated_uk}):
            mutated_hash = build_verification_context().snapshots["etch_manifest"]
        assert mutated_hash != base_hash
    finally:
        eng.dispose()


def test_wordlist_snapshot_uses_canonical_ids_categories_and_descriptive_refs() -> None:
    entries = snapshots.load_wordlist_entries()
    assert len(entries) == 192
    assert "red-circle" in entries
    assert "red_circle" not in entries
    assert entries["sheep"].category == "animal"
    assert entries["sheep"].picture_ref == "ewe"
    assert entries["pen"].picture_ref == "pen (writing)"
    assert entries["red-circle"].category == "shape"
    assert entries["red-circle"].picture_ref == "red circle"
    assert entries["ship"].related_confusables == ("boat",)
    assert entries["boat"].related_confusables == ("ship",)
    assert entries["mouse"].related_confusables == ("rat",)
    assert entries["rat"].related_confusables == ("mouse",)
    assert all(not e.picture_ref.startswith(("noto:", "lucide:")) for e in entries.values())

    ctx = build_verification_context()
    assert ctx.wordlists["taxonomy:learning/picture-words"] == entries


def test_lexicon_matches_legacy_words_pack_across_all_192_words() -> None:
    r = content.load()
    lex = lexicon.words()
    by_id = {t.id: t for t in lex.all}
    assert len(by_id) == len(r.words) == 192
    for wid, pw in r.words.items():
        t = by_id[wid]
        assert t.picture == pw.picture, wid
        assert t.word == pw.word, wid
        assert t.category == pw.category, wid
        assert t.plural == pw.plural, wid
        assert t.article == pw.article, wid
        assert t.onset == r.onset(pw), wid
        assert t.aliases == tuple(a.word for a in pw.aliases), wid
        expected_alias_onsets = (
            *r.alias_onsets(pw),
            *(g for g in (r.onset(r.words[c]) for c in r.confusable_ids(pw)) if g is not None),
        )
        assert t.alias_onsets == expected_alias_onsets, wid
        assert t.confusable_ids == frozenset(r.confusable_ids(pw)), wid
        assert t.colour == (pw.colour or None), wid
        assert t.shape == (pw.shape or None), wid
        assert t.sounds == (tuple(r.word_gpcs(pw)) if pw.segments else ()), wid
        assert t.sentences == r.sentences.get(wid, ()), wid
        assert t.level == pw.level, wid


def test_snapshot_helper_error_and_fallback_branches(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert snapshots.resolve_picture_id("red apple") == "noto:red-apple"
    assert snapshots.resolve_picture_id("red circle") == "noto:red-circle"
    assert snapshots.resolve_picture_id("pen (writing)") == "noto:pen"
    assert snapshots.resolve_picture_id("red circle (shape)") == "noto:red-circle"
    with pytest.raises(ValueError, match="Cannot resolve descriptive picture_ref"):
        snapshots.resolve_picture_id("nonexistent concept")

    with pytest.raises(ValueError, match="Unknown taxonomy picture-word category"):
        snapshots.legacy_category("unknown-cat", 0)

    bad_prov = tmp_path / "prov.json"
    bad_prov.write_text('{"schema_version": 1, "words": [{"id": "extra-only"}]}', encoding="utf-8")
    monkeypatch.setattr(snapshots, "PICTURE_WORDS_PROVENANCE_PATH", bad_prov)
    snapshots.load_picture_words.cache_clear()
    try:
        with pytest.raises(ValueError, match="snapshot IDs diverge"):
            snapshots.load_picture_words()
    finally:
        snapshots.load_picture_words.cache_clear()

    reg = content.load()
    with pytest.raises(ValueError, match="no explicit onset GPC segment"):
        lexicon._alias_onset("unknown_alias", reg)
    monkeypatch.setitem(lexicon._ALIAS_ONSETS, "ambig_alias", "oo")
    with pytest.raises(ValueError, match="not an unambiguous GPC"):
        lexicon._alias_onset("ambig_alias", reg)
