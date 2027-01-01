"""Flashtap `input_snapshots`, `VerificationContext`, and legacy skill alias helpers (zero templates in Git).

`curriculum/ids.toml` is frozen as `LEGACY_SKILL_ALIASES` (pack skill ID -> canonical `learning-research` skill ID) so
imported DB templates emit canonical skill IDs directly while legacy rows stay replayable.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from functools import cache
from pathlib import Path
from typing import Any, cast

from sqlalchemy.engine import Engine
from strata_python.templates import (
    EtchAsset,
    VerificationContext,
    WordEntry,
)
from strata_python.templates.store import TemplateStore

from flashtap import etchmaps, lexicon, rounds, snapshots, voice, wordsource
from flashtap.content import bundle
from flashtap.learners import models
from flashtap.snapshots import library_picture
from flashtap.templates.domains import dates
from flashtap.templates.helpers import EXTRA_NOTO
from flashtap.templates.registry import strip_icon_prefix

CATALOGUE_PATH = Path(__file__).resolve().parent.parent / "pictures" / "catalogue.json"
DEFAULT_INPUT_SOURCES = frozenset(
    {
        "curriculum_bundle",
        "taxonomy:learning/picture-words",
        "etch",
        "phonics",
        "procedural",
        "stories",
        "lessons",
        "overlay:story",
        "overlay:spoken_lesson",
    }
)


def _short_hash(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


@cache
def _legacy_skill_aliases() -> dict[str, str]:
    ids = bundle.load_ids()
    return {pack_id: research_id for research_id, pack_id in ids.skills.items()}


LEGACY_SKILL_ALIASES: Mapping[str, str] = _legacy_skill_aliases()


@cache
def _pack_skill_aliases() -> dict[str, str]:
    ids = bundle.load_ids()
    return dict(ids.skills)


PACK_SKILL_ALIASES: Mapping[str, str] = _pack_skill_aliases()


def canonical_skill(skill_id: str) -> str:
    """Map a Flashtap pack skill ID to its canonical `learning-research` ID; pass through canonical IDs unchanged."""
    return LEGACY_SKILL_ALIASES.get(skill_id, skill_id)


def pack_skill(skill_id: str) -> str:
    """Map a canonical `learning-research` skill ID to Flashtap's pack ID when aliased; else return unchanged."""
    return PACK_SKILL_ALIASES.get(skill_id, skill_id)


@cache
def _raw_bundle() -> dict[str, Any]:
    return cast("dict[str, Any]", json.loads(bundle.BUNDLE.read_text(encoding="utf-8")))


@cache
def catalogue_assets() -> dict[str, EtchAsset]:
    raw = cast("dict[str, Any]", json.loads(CATALOGUE_PATH.read_text(encoding="utf-8")))
    assets: dict[str, EtchAsset] = {}
    for entry in cast("list[dict[str, Any]]", raw.get("pictures", [])):
        name = strip_icon_prefix(str(entry["id"]))
        assets[name] = EtchAsset(name=name, look="early")
    words = lexicon.words()
    for t in (*words.everything, *words.later, *words.shapes):
        name = strip_icon_prefix(t.picture)
        assets.setdefault(name, EtchAsset(name=name, look="early"))
    for pic in rounds.PICTURES.values():
        name = strip_icon_prefix(pic)
        assets.setdefault(name, EtchAsset(name=name, look="early"))
    for pic in dates.MONTH_PICTURES:
        name = strip_icon_prefix(pic)
        assets.setdefault(name, EtchAsset(name=name, look="early"))
    for name in sorted(EXTRA_NOTO):  # not left to the word list, which is read live and may drop one
        assets.setdefault(name, EtchAsset(name=name, look="early"))
    for map_name, smap in snapshots.load_etch_maps().items():
        assets[map_name] = smap.to_etch_asset(look="early")
    return assets


@cache
def _wordlist_entries() -> dict[str, WordEntry]:
    return dict(snapshots.load_wordlist_entries())


def _restore_curriculum(raw_payload: Any) -> tuple[frozenset[str], frozenset[str], dict[str, frozenset[str]]]:
    if not isinstance(raw_payload, dict):
        raise ValueError("curriculum_bundle snapshot payload must be an object.")
    payload = cast("dict[str, Any]", raw_payload)
    if (
        not isinstance(payload.get("skills"), list)
        or not isinstance(payload.get("misconceptions"), list)
        or not isinstance(payload.get("scales"), dict)
    ):
        raise ValueError("curriculum_bundle snapshot payload must include skills, misconceptions, and scales.")
    skills = frozenset(str(s) for s in cast("list[Any]", payload["skills"]))
    misconceptions = frozenset(str(m) for m in cast("list[Any]", payload["misconceptions"]))
    scales: dict[str, frozenset[str]] = {}
    for sc_id, dims in cast("dict[str, Any]", payload["scales"]).items():
        if not isinstance(dims, list):
            raise ValueError(f"curriculum_bundle scale {sc_id!r} dimensions must be a list.")
        scales[str(sc_id)] = frozenset(str(d) for d in cast("list[Any]", dims))
    return skills, misconceptions, scales


def _restore_wordlist(raw_payload: Any) -> dict[str, WordEntry]:
    if not isinstance(raw_payload, dict):
        raise ValueError("wordlist:picture-words snapshot payload must be an object mapping word id to entry.")
    restored: dict[str, WordEntry] = {}
    for word_id, raw_entry in cast("dict[str, Any]", raw_payload).items():
        if not isinstance(raw_entry, dict):
            raise ValueError(f"wordlist:picture-words entry {word_id!r} must be an object.")
        entry = cast("dict[str, Any]", raw_entry)
        restored[str(word_id)] = WordEntry(
            id=str(word_id),
            word=str(entry["word"]),
            aliases=tuple(str(a) for a in cast("list[Any]", entry.get("aliases", ()))),
            related_confusables=tuple(str(c) for c in cast("list[Any]", entry.get("related_confusables", ()))),
            category=str(entry["category"]),
            picture_ref=str(entry["picture_ref"]),
            tier=int(entry["tier"]),
        )
    return restored


def _serialize_regions(
    regions: tuple[str | Mapping[str, Any], ...] | Mapping[str, Mapping[str, Any]],
) -> list[str | dict[str, Any]] | dict[str, dict[str, Any]]:
    if isinstance(regions, Mapping):
        return {str(k): dict(v) for k, v in regions.items()}
    return [r if isinstance(r, str) else dict(r) for r in regions]


def _restore_etch(raw_payload: Any) -> dict[str, EtchAsset]:
    if not isinstance(raw_payload, dict):
        raise ValueError("etch_manifest snapshot payload must be an object mapping asset name to metadata.")
    restored: dict[str, EtchAsset] = {}
    for name, raw_meta in cast("dict[str, Any]", raw_payload).items():
        if not isinstance(raw_meta, dict):
            raise ValueError(f"etch_manifest entry {name!r} must be an object.")
        meta = cast("dict[str, Any]", raw_meta)
        raw_regions = meta.get("regions", ())
        regions: tuple[str | Mapping[str, Any], ...] | Mapping[str, Mapping[str, Any]]
        if isinstance(raw_regions, Mapping):
            regions = {
                str(rid): cast("Mapping[str, Any]", dict(rval))
                for rid, rval in cast("Mapping[Any, Any]", raw_regions).items()
            }
        elif isinstance(raw_regions, (list, tuple)):
            parsed: list[str | Mapping[str, Any]] = []
            for item in cast("list[Any] | tuple[Any, ...]", raw_regions):
                if isinstance(item, Mapping):
                    parsed.append(dict(cast("Mapping[str, Any]", item)))
                else:
                    parsed.append(str(item))
            regions = tuple(parsed)
        else:
            raise ValueError(f"etch_manifest entry {name!r} regions must be a list or object.")
        restored[str(name)] = EtchAsset(
            name=str(name),
            look=str(meta.get("look", "")),
            svg_sha256=str(meta.get("svg_sha256", "")),
            regions=regions,
        )
    return restored


def library_assets(rows: Iterable[Mapping[str, str]]) -> dict[str, EtchAsset]:
    """The pictures of the word service's `rows` that only strata-etch draws, which no stored manifest lists."""
    out: dict[str, EtchAsset] = {}
    for row in rows:
        if (concept := row.get("concept", "")).isdigit():
            name = library_picture(concept, row.get("tags", "")).removeprefix("noto:")
            out[name] = EtchAsset(name=name, look="educational")
    return out


def sound_word_assets(rows: Iterable[Mapping[str, str]]) -> dict[str, EtchAsset]:
    """The pictures of the word service's sound words that Flashtap has itself. A round may show one that no picture
    word uses any more ("man", once "father" had its own drawing), and the picture words are what the manifest lists."""
    out: dict[str, EtchAsset] = {}
    for row in rows:
        if row.get("concept") or not row.get("word"):
            continue
        try:
            name = strip_icon_prefix(snapshots.resolve_picture_id(row["word"]))
        except ValueError:  # kept while a picture had that name: no round can show it now
            continue
        out[name] = EtchAsset(name=name, look="early")
    return out


def build_verification_context(
    engine: Engine | None = None,
    *,
    voice_store: voice.Store | None = None,
    snapshot_hashes: Mapping[str, str] | None = None,
) -> VerificationContext:
    """Build a `VerificationContext` from pinned DB snapshots (when present) or packaged defaults.

    When `snapshot_hashes` is supplied, loads those exact stored snapshot payloads rather than latest; every hash in
    the returned `snapshots` dict strictly corresponds to the payload loaded into this context.
    """
    raw_b = _raw_bundle()
    skills = frozenset(str(s["id"]) for s in cast("list[dict[str, Any]]", raw_b.get("skills", [])))
    misconceptions = frozenset(str(m["id"]) for m in cast("list[dict[str, Any]]", raw_b.get("misconceptions", [])))
    scales: dict[str, frozenset[str]] = {}
    for sc in cast("list[dict[str, Any]]", raw_b.get("scales", [])):
        scales[str(sc["id"])] = frozenset(str(d) for d in cast("list[str]", sc.get("dimensions", [])))
    bundle_hash = str(cast("dict[str, Any]", raw_b["meta"])["content_hash"])

    etch_assets = dict(catalogue_assets())
    word_entries = _wordlist_entries()
    wordlist_hash = _short_hash(
        {
            k: {
                "word": v.word,
                "aliases": list(v.aliases),
                "confusables": list(v.related_confusables),
                "category": v.category,
                "picture_ref": v.picture_ref,
                "tier": v.tier,
            }
            for k, v in sorted(word_entries.items())
        }
    )
    etch_hash = _short_hash(
        {
            k: {
                "look": v.look,
                "svg_sha256": v.svg_sha256,
                "regions": _serialize_regions(v.regions),
            }
            for k, v in sorted(etch_assets.items())
        }
    )
    snapshot_versions = {
        "curriculum_bundle": bundle_hash,
        "taxonomy:learning/picture-words": wordlist_hash,
        "etch_manifest": etch_hash,
    }
    if engine is not None:
        store = TemplateStore(engine, models.TEMPLATES)
        pinned = snapshot_hashes or {}
        cur_snap = (
            store.get_snapshot("curriculum_bundle", pinned["curriculum_bundle"])
            if "curriculum_bundle" in pinned
            else store.latest_snapshot("curriculum_bundle")
        )
        if cur_snap is not None:
            skills, misconceptions, scales = _restore_curriculum(cur_snap.payload)
            snapshot_versions["curriculum_bundle"] = cur_snap.version_hash
        wl_snap = (
            store.get_snapshot("wordlist:picture-words", pinned["taxonomy:learning/picture-words"])
            if "taxonomy:learning/picture-words" in pinned
            else store.latest_snapshot("wordlist:picture-words")
        )
        if wl_snap is not None:
            word_entries = _restore_wordlist(wl_snap.payload)
            snapshot_versions["taxonomy:learning/picture-words"] = wl_snap.version_hash
        etch_snap = (
            store.get_snapshot("etch_manifest", pinned["etch_manifest"])
            if "etch_manifest" in pinned
            else store.latest_snapshot("etch_manifest")
        )
        if etch_snap is not None:
            etch_assets = _restore_etch(etch_snap.payload)
            snapshot_versions["etch_manifest"] = etch_snap.version_hash
        for ov_source in ("overlays:story", "overlays:spoken_lesson"):
            ov_snap = (
                store.get_snapshot(ov_source, pinned[ov_source])
                if ov_source in pinned
                else store.latest_snapshot(ov_source)
            )
            if ov_snap is not None:
                snapshot_versions[ov_source] = ov_snap.version_hash
    # Maps strata-etch draws when asked (`etchmaps`) are in no stored manifest, and a map template names one.
    for map_id in etchmaps.MAPS:
        name = f"map:{map_id}"
        if not (live := etchmaps.load(map_id)):
            continue
        if name not in etch_assets:
            etch_assets[name] = EtchAsset(
                name=name, look="educational", regions=tuple(g.model_dump(mode="json") for g in live.regions)
            )
        for region in live.regions if live.image else ():  # each place coloured in, to be named
            picture = etchmaps.coloured(live, region.label)
            etch_assets[picture] = EtchAsset(name=picture, look="educational")
    sounded = wordsource.kept_sounds().values()
    for name, asset in (library_assets((*wordsource.kept().values(), *sounded)) | sound_word_assets(sounded)).items():
        etch_assets.setdefault(name, asset)
    clips: frozenset[str] | None = None
    if voice_store is not None:
        manifest = voice_store.read()
        clips = frozenset(manifest.clips.keys())
    return VerificationContext(
        curriculum_skills=skills,
        curriculum_misconceptions=misconceptions,
        curriculum_scales=scales,
        input_sources=DEFAULT_INPUT_SOURCES,
        etch_assets=etch_assets,
        wordlists={"taxonomy:learning/picture-words": word_entries},
        available_clips=clips,
        snapshots=snapshot_versions,
    )


def save_default_snapshots(engine: Engine) -> dict[str, str]:
    """Idempotently persist the 3 packaged input snapshots (`curriculum_bundle`, `wordlist`, `etch_manifest`)."""
    store = TemplateStore(engine, models.TEMPLATES)
    ctx = build_verification_context()
    raw_b = _raw_bundle()
    store.save_snapshot(
        "curriculum_bundle",
        ctx.snapshots["curriculum_bundle"],
        {"schema_version": raw_b["meta"]["schema_version"], "skills": len(ctx.curriculum_skills)},
        {
            "skills": sorted(ctx.curriculum_skills),
            "misconceptions": sorted(ctx.curriculum_misconceptions),
            "scales": {k: sorted(v) for k, v in sorted(ctx.curriculum_scales.items())},
        },
    )
    words = _wordlist_entries()
    store.save_snapshot(
        "wordlist:picture-words",
        ctx.snapshots["taxonomy:learning/picture-words"],
        {"count": len(words)},
        {
            k: {
                "word": v.word,
                "aliases": list(v.aliases),
                "related_confusables": list(v.related_confusables),
                "category": v.category,
                "picture_ref": v.picture_ref,
                "tier": v.tier,
            }
            for k, v in sorted(words.items())
        },
    )
    assets = catalogue_assets()
    store.save_snapshot(
        "etch_manifest",
        ctx.snapshots["etch_manifest"],
        {"count": len(assets)},
        {
            k: {
                "look": v.look,
                "svg_sha256": v.svg_sha256,
                "regions": _serialize_regions(v.regions),
            }
            for k, v in sorted(assets.items())
        },
    )
    return dict(ctx.snapshots)
