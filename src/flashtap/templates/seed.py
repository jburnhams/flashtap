"""Seed Flashtap's `round_templates`, `input_snapshots`, and `VerificationContext` from packs and `specs/*.toml`.

`curriculum/ids.toml` is frozen as `LEGACY_SKILL_ALIASES` (pack skill ID -> canonical `learning-research` skill ID) so
every seeded template emits canonical skill IDs directly while legacy rows stay replayable.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

from sqlalchemy import select
from sqlalchemy.engine import Engine
from strata_python.templates import (
    CurriculumSpec,
    EtchAsset,
    GeneratorSpec,
    IconRef,
    InputBinding,
    ManualChoices,
    MechanicsSpec,
    RoundTemplate,
    SchedulingSpec,
    SkillLink,
    Step,
    StepAids,
    StimulusSpec,
    VerificationContext,
    WordEntry,
    Wording,
)
from strata_python.templates.model import ScaffoldingStage
from strata_python.templates.store import TemplateStore

from flashtap import kinds, lexicon, rounds, snapshots, voice
from flashtap.content import bundle
from flashtap.learners import models
from flashtap.mechanics import Mode, QRole
from flashtap.templates import pool_pick
from flashtap.templates.domains import dates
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
_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}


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


def scaffolding(idx: int, total: int, *, heard: bool) -> ScaffoldingStage:
    if heard or (idx == total - 1 and total >= 3):
        return "stretch" if idx == total - 1 and total >= 4 else "independent"
    return "supported" if idx == 0 else "independent"


def _strip_show(show: pool_pick.Text) -> pool_pick.Text:
    if isinstance(show, dict):
        return {k: strip_icon_prefix(v) if v.startswith(("noto:", "lucide:")) else v for k, v in show.items()}
    return strip_icon_prefix(show) if show.startswith(("noto:", "lucide:")) else show


def _icon_for(mode: Mode) -> IconRef:
    raw = rounds.PICTURES.get(mode, "noto:dog-face")
    return IconRef(picture=strip_icon_prefix(raw), look="early")


def _curriculum_for(mode: Mode) -> CurriculumSpec:
    tpl = rounds.TEMPLATES[mode]
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    transfer_for = (canonical_skill(primary),) if tpl.held_out else ()
    return CurriculumSpec(
        skills=skills,
        dynamic_skills=False,
        scales=(),
        misconceptions=(),
        transfer_for=transfer_for,
    )


def _apply_engine_defaults(mode: Mode, spec: RoundTemplate) -> RoundTemplate:
    """Populate scheduler metadata (`area`, `wait_on_skills`, `band_override`, `requires_audio_clips`) from legacy
    policy metadata when a template builder (e.g. Wave 1/2 family builders we do not modify) leaves defaults.

    New DB-backed templates (Track B, MEP maths, agent-authored) specify these fields directly in their JSON spec and
    never pass through this helper.
    """
    from flashtap.engine import policy

    tpl = rounds.TEMPLATES[mode]
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    coarse_area = policy.area(primary)
    # Wait skills migrated from `policy.needs` (canonical IDs) so `utility@62` reads them purely from DB metadata.
    waits: set[str] = {canonical_skill(s) for s in spec.scheduling.wait_on_skills}
    skill_ids = [s for s, _ in tpl.skills]
    if any(s.startswith("literacy.") for s in skill_ids):
        waits |= {canonical_skill(s) for s in policy.FIRST_WORDS}
    if any(s.startswith(("literacy.gpc.", "literacy.phonemic.")) for s in skill_ids):
        waits |= {canonical_skill(s) for s in policy.LETTERS_KNOWN}
    if any(s.startswith("maths.time.") for s in skill_ids):
        waits |= {canonical_skill(s) for s in policy.TIME_WAITS}
    if mode in policy.CHART_WAITS:
        waits |= {canonical_skill(s) for s in policy.CHART_WAITS[mode]}
    if mode in policy.BUILD_WAITS:
        waits |= {canonical_skill(s) for s in policy.BUILD_WAITS[mode]}
    if mode in policy.EQUATION_WAITS:
        waits |= {canonical_skill(s) for s in policy.EQUATION_WAITS[mode]}
    # Exclude all skills already named on this template (prevents REF_WAIT_CYCLE self-waits).
    own_canonical = {link.skill for link in spec.curriculum.skills} | {canonical_skill(s) for s in skill_ids}
    waits -= own_canonical
    # Never wait on `maths.numerals.recognise` (`policy.NOT_WAITED_ON`) or skills placed in a later bundle band.
    raw_b = _raw_bundle()
    band_idx = {
        str(b["id"]): idx
        for idx, b in enumerate(
            sorted(cast("list[dict[str, Any]]", raw_b.get("bands", [])), key=lambda x: int(x["order"]))
        )
    }
    skill_band = {
        str(s["id"]): band_idx[str(s["band"])]
        for s in cast("list[dict[str, Any]]", raw_b.get("skills", []))
        if str(s["band"]) in band_idx
    }
    my_band = skill_band.get(canonical_skill(primary), 0)
    waits = {s for s in waits if pack_skill(s) not in policy.NOT_WAITED_ON and skill_band.get(s, 0) <= my_band}
    band_override = spec.scheduling.band_override
    if band_override is None and mode.value.startswith("lesson_"):
        listen_band = skill_band.get("english.oral.listening_story", 0)
        if my_band < listen_band:
            band_override = next((bid for bid, idx in band_idx.items() if idx == listen_band), None)
    requires_audio = spec.scheduling.requires_audio_clips or (mode in policy.SAYS_SOUNDS)
    steps = tuple(
        s.model_copy(update={"choices": tpl.levels[i].choices}) if s.choices is None and i < len(tpl.levels) else s
        for i, s in enumerate(spec.steps)
    )
    return spec.model_copy(
        update={
            "area": coarse_area,
            "steps": steps,
            "scheduling": spec.scheduling.model_copy(
                update={
                    "band_override": band_override,
                    "wait_on_skills": tuple(sorted(waits)),
                    "requires_audio_clips": requires_audio,
                }
            ),
        }
    )


def spec_to_template(mode: Mode) -> RoundTemplate:
    """Convert one of the 11 canonical `POOL_PICK_SPECS` modes into a native `flashtap.pool_pick` `RoundTemplate`."""
    tpl = rounds.TEMPLATES[mode]
    sp = pool_pick.POOL_PICK_SPECS[mode.value]
    steps: list[Step] = []
    total = len(tpl.levels)
    for idx, lv in enumerate(tpl.levels):
        params: dict[str, Any] = {}
        if lv.top is not None:
            params["top"] = lv.top
        if lv.cue is not None:
            params["cue"] = lv.cue
        if tpl.cue is kinds.words:
            cue_level = kinds.WORDS_SHOWN if lv.cue is None else lv.cue
            read_aloud = cue_level >= kinds.WORDS_SAID or sp.read_aloud
            say_on_hover = True
        else:
            read_aloud = (tpl.read_aloud and not lv.unaided) or sp.read_aloud
            say_on_hover = ((tpl.read_aloud or tpl.hover) and not lv.unaided) or sp.say_on_hover
        steps.append(
            Step(
                label=lv.says,
                scaffolding=scaffolding(idx, total, heard=lv.heard),
                choices=lv.choices,
                aids=StepAids(
                    read_aloud=read_aloud,
                    say_on_hover=say_on_hover,
                    hide_cue=lv.heard,
                    worked_example=False,
                ),
                params=params,
                traps=(),
            )
        )
    gen_params: dict[str, Any] = {
        "pool": sp.pool,
        "distractor": sp.distractor,
        "names_mode": sp.names,
        "show": _strip_show(sp.show),
    }
    return _apply_engine_defaults(
        mode,
        RoundTemplate(
            schema_version=1,
            id=mode.value,
            role="transfer" if tpl.held_out else "practice",
            title=tpl.name,
            description=tpl.description,
            icon=_icon_for(mode),
            area=sp.pool,
            curriculum=_curriculum_for(mode),
            mechanics=MechanicsSpec(
                stimulus=StimulusSpec(stage="none", prompt_modality="spoken_and_text"),
                interaction=tpl.mechanic.value,
                scoring="option_match",
                option_renderer="picture_tile",
            ),
            inputs={
                "words": InputBinding(source="taxonomy:learning/picture-words"),
                "pictures": InputBinding(source="etch", look="early"),
            },
            generator=GeneratorSpec(ref="flashtap.pool_pick", version=1, params=gen_params, data={}),
            wording=Wording(
                prompt=sp.prompt,
                say=sp.say,
                lead=tuple(sp.lead),
                hear="",
                success=sp.success,
                wrong=sp.wrong,
                reveal="",
            ),
            steps=tuple(steps),
            scheduling=SchedulingSpec(
                band_override=None,
                wait_on_skills=(),
                requires_audio_clips=False,
                manual_choices=ManualChoices(min=rounds.MIN_CHOICES, max=rounds.MAX_CHOICES),
            ),
            extensions={},
        ),
    )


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


@cache
def _native_builders() -> dict[Mode, Callable[[Mode], RoundTemplate]]:
    from flashtap.templates.families import ALL_BUILDERS

    return {
        **{Mode(name): spec_to_template for name in sorted(pool_pick.POOL_PICK_SPECS)},
        **ALL_BUILDERS,
    }


if TYPE_CHECKING:
    NATIVE_BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]]


def __getattr__(name: str) -> Any:
    if name == "NATIVE_BUILDERS":
        return _native_builders()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def seed_database(engine: Engine) -> dict[str, int]:
    """Idempotently seed snapshots, overlays, and 100% native DB-backed templates (zero `flashtap.legacy@1`)."""
    from flashtap.templates.families import LESSON_BUILDERS
    from flashtap.templates.overlays import seed_overlays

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
    ov_counts = seed_overlays(engine)

    with engine.connect() as conn:
        live_from_legacy = {
            str(m)
            for m in conn.scalars(select(models.RoundStatus.mode).where(models.RoundStatus.status == "live")).all()
        }

    seeded_native = 0
    upgraded = 0
    skipped = 0
    live_migrated = 0
    builders = _native_builders()
    specs_to_seed: list[RoundTemplate] = [
        _apply_engine_defaults(mode, builder(mode))
        for mode in rounds.PLAYABLE
        if (builder := builders.get(mode)) is not None
    ]
    specs_to_seed.extend(builder() for _, builder in sorted(LESSON_BUILDERS.items()))
    for fresh in specs_to_seed:
        existing = store.get_template(fresh.id)
        if existing is not None:
            latest = store.get_version(fresh.id, existing.latest_version)
            target_version = existing.latest_version
            if latest is not None and latest.author == "migration" and latest.spec != fresh:
                ver = store.save_version(fresh, author="migration", note="upgraded template metadata")
                target_version = ver.version
                if existing.status == "live":
                    store.publish(fresh.id, ver.version, note="upgraded template metadata")
                upgraded += 1
            else:
                skipped += 1
            if (
                fresh.id in live_from_legacy
                and existing.status == "draft"
                and existing.live_version is None
                and latest is not None
                and latest.author == "migration"
            ):
                store.publish(fresh.id, target_version, note="migrated live status from round_status")
                live_migrated += 1
            continue
        ver = store.save_version(fresh, author="migration", note="seeded native template")
        if fresh.id in live_from_legacy:
            store.publish(fresh.id, ver.version, note="migrated live status from round_status")
            live_migrated += 1
        seeded_native += 1
    return {
        "native": seeded_native,
        "legacy": 0,
        "upgraded": upgraded,
        "skipped": skipped,
        "live_migrated": live_migrated,
        "snapshots": 3 + ov_counts["snapshots"],
        "overlays": ov_counts["seeded"],
    }
