"""Portable D1/R2 release bundle export and import delegating to `strata_python.templates.export`."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from sqlalchemy import func, insert, select
from sqlalchemy.engine import Engine
from strata_python.templates import (
    GeneratorRegistry,
    RoundTemplate,
    TemplateOverlay,
    VerificationContext,
    VerificationReport,
    verify_template,
)
from strata_python.templates import export as shared_export
from strata_python.templates.store import OverlayStore, TemplateStore

from flashtap import __version__, voice
from flashtap.learners import models
from flashtap.templates import wanted
from flashtap.templates.overlays import OVERLAY_SOURCE_LESSON, OVERLAY_SOURCE_STORY, load_db_overlays
from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import retired
from flashtap.templates.seed import build_verification_context, catalogue_assets


def _allowed_public_voice_lines(
    voice_store: voice.Store,
    allowed_voice_lines: Collection[str] | None,
) -> set[str]:
    """Return non-personalized voice lines eligible for portable export (never dumps private `talk.py` lines)."""
    if allowed_voice_lines is not None:
        return set(allowed_voice_lines)
    lines_path = voice_store.root / voice.LINES_FILE
    if not lines_path.exists():
        return set()
    kept = voice.Swept.model_validate_json(lines_path.read_text(encoding="utf-8"))
    return set(kept.lines)


def export_release_bundle(
    engine: Engine,
    *,
    release_id: str | None = None,
    voice_store: voice.Store | None = None,
    allowed_voice_lines: Collection[str] | None = None,
    include_drafts: bool = False,
) -> dict[str, Any]:
    """Export templates, overlays, latest snapshots, explicit Etch refs, and non-personalized voice manifest.

    When `include_drafts=False` (default), exports only `live` templates and `live` overlays (staying strictly
    compatible with Cloudflare Worker `release.json` uploads). When `include_drafts=True`, exports all non-retired
    templates and overlays (`live`, `reviewed`, `draft`) with `status`, `live_version`, and unpublished
    `draft_versions` for portable backups and fresh-DB bootstrapping.

    `etch_assets` lists only pictures named directly in template icons and concrete `inputs` entries;
    `input_snapshots["etch_manifest"]` holds the complete pinned asset inventory used by generator pools.
    `voice_manifest` includes only lines present in `allowed_voice_lines` (or the non-personalized `lines.json`
    inventory beside the voice store) so personalized talk containing learner nicknames is never exported.
    """
    store = TemplateStore(engine, models.TEMPLATES)
    ov_store = OverlayStore(engine, models.OVERLAYS)
    voice_clips: dict[str, str] | None = None
    allowed: set[str] | None = None
    if voice_store is not None:
        voice_clips = {line: clip.file for line, clip in voice_store.read().clips.items()}
        allowed = _allowed_public_voice_lines(voice_store, allowed_voice_lines)
    return shared_export.export_release_bundle(
        store,
        release_id=release_id,
        release_prefix="flashtap",
        app_version=__version__,
        asset_lookup=catalogue_assets(),
        voice_clips=voice_clips,
        allowed_voice_lines=allowed,
        include_drafts=include_drafts,
        overlay_store=ov_store,
    )


def import_release_bundle(
    engine: Engine,
    bundle_data: Mapping[str, Any],
    *,
    voice_store: voice.Store | None = None,
    seeds: int | None = None,
    publish: bool = True,
) -> dict[str, Any]:
    """Idempotently import snapshots, overlays, and template revisions from a portable release bundle.

    Delegates directly to `strata_python.templates.export.import_release_bundle`. Entries marked `draft` or `reviewed`
    (and legacy overlay entries without an explicit `status`) are never auto-published even when `publish=True`.
    Entries marked `live` (or legacy template entries without `status`) run destination `publish`-mode verification
    against newly imported snapshots and overlays before promoting the live pointer; failures stay staged and are
    listed in `failed`.
    """
    from flashtap.templates.families.overlays import use_overlay_pool

    store = TemplateStore(engine, models.TEMPLATES)
    ov_store = OverlayStore(engine, models.OVERLAYS)
    cached_overlays: tuple[tuple[TemplateOverlay, ...], tuple[TemplateOverlay, ...]] | None = None

    def _verify_with_overlays(
        spec: RoundTemplate,
        registry: GeneratorRegistry,
        ctx: VerificationContext,
        verify_seeds: int | None,
    ) -> VerificationReport:
        nonlocal cached_overlays
        if cached_overlays is None:
            cached_overlays = (
                load_db_overlays(engine, overlay_kind="story"),
                load_db_overlays(engine, overlay_kind="spoken_lesson"),
            )
        ov_stories, ov_lessons = cached_overlays
        with use_overlay_pool(stories=ov_stories, lessons=ov_lessons):
            # As publishing by hand does it (`api.py`): the app's own extensions aside, and numbered tiles known.
            raw = spec.model_dump(mode="json")
            report = verify_template(
                RoundTemplate.model_validate(wanted.for_verifier(raw)),
                registry,
                wanted.with_stand_ins(raw, ctx, stand_in=False),
                mode="publish",
                seeds=verify_seeds,
                overlays=(*ov_stories, *ov_lessons),
            )
            return wanted.held_to(report, raw)

    # An older bundle may still hold retired templates: leave them out and name them, rather than store them again.
    entries: list[Mapping[str, Any]] = list(bundle_data.get("templates", []))
    kept: list[Mapping[str, Any]] = []
    left: list[str] = []
    for entry in entries:
        if retired(RoundTemplate.model_validate(entry["spec"])):
            left.append(str(entry["spec"]["id"]))
            continue
        drafts = entry.get("draft_versions", [])
        wanted_drafts = [d for d in drafts if not retired(RoundTemplate.model_validate(d["spec"]))]
        # A retired draft of a template that is still played leaves only the draft behind.
        kept.append(entry if len(wanted_drafts) == len(drafts) else {**entry, "draft_versions": wanted_drafts})

    out = shared_export.import_release_bundle(
        store,
        {**bundle_data, "templates": kept},
        registry=default_registry(),
        context_factory=lambda: build_verification_context(engine, voice_store=voice_store),
        seeds=seeds,
        publish=publish,
        author="migration",
        note="imported release",
        overlay_store=ov_store,
        verify_fn=_verify_with_overlays,
    )
    return {**out, "retired": left}


def copy_overlays(source: Engine, target: Engine) -> int:
    """Copy every overlay, with each version under its own number, and the snapshots that pin them into an empty
    database; how many versions were copied.

    For a throwaway database that must draw the same rounds as this one (a review's screenshots). A bundle will not do:
    it holds only the live version and what is newer, and importing it numbers them again from 1, so a round pinned to
    an overlay's version 2 finds none, or finds another text under that number. Of the other snapshots only the newest
    of each source goes, as in a bundle; every overlay snapshot goes, since a template may pin an old one."""
    ov, snaps = models.OVERLAYS, models.TEMPLATES.snapshots
    with source.connect() as c:
        overlays = [dict(r) for r in c.execute(select(ov.overlays)).mappings()]
        versions = [dict(r) for r in c.execute(select(ov.versions)).mappings()]
        newest = select(snaps.c.source, func.max(snaps.c.fetched_at).label("at")).group_by(snaps.c.source).subquery()
        wanted_snaps = (
            select(snaps)
            .join(newest, newest.c.source == snaps.c.source)
            .where(
                (snaps.c.fetched_at == newest.c.at) | snaps.c.source.in_((OVERLAY_SOURCE_STORY, OVERLAY_SOURCE_LESSON))
            )
        )
        pins = [dict(r) for r in c.execute(wanted_snaps).mappings()]
    with target.begin() as c:
        if c.scalar(select(func.count()).select_from(ov.overlays)):
            raise ValueError("That database has overlays already: they are copied only into an empty one.")
        held = {(r.source, r.version_hash) for r in c.execute(select(snaps.c.source, snaps.c.version_hash))}
        pins = [p for p in pins if (p["source"], p["version_hash"]) not in held]
        for table, rows in ((ov.overlays, overlays), (ov.versions, versions), (snaps, pins)):
            if rows:
                c.execute(insert(table), rows)
    return len(versions)
