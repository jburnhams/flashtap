"""Portable D1/R2 release bundle export and import delegating to `strata_python.templates.export`."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any, cast

from sqlalchemy.engine import Engine
from strata_python.templates import RoundTemplate, content_hash, verify_template
from strata_python.templates import export as shared_export
from strata_python.templates.api import verification_summary
from strata_python.templates.overlay import TemplateOverlay, overlay_content_hash
from strata_python.templates.store import OverlayStore, TemplateStore

from flashtap import __version__, voice
from flashtap.learners import models
from flashtap.templates.overlays import load_db_overlays
from flashtap.templates.registry import default_registry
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
) -> dict[str, Any]:
    """Export live templates, latest snapshots, explicit Etch refs, and non-personalized voice manifest.

    `etch_assets` lists only pictures named directly in template icons and concrete `inputs` entries;
    `input_snapshots["etch_manifest"]` holds the complete pinned asset inventory used by generator pools.
    `voice_manifest` includes only lines present in `allowed_voice_lines` (or the non-personalized `lines.json`
    inventory beside the voice store) so personalized talk containing learner nicknames is never exported.
    """
    store = TemplateStore(engine, models.TEMPLATES)
    voice_clips: dict[str, str] | None = None
    allowed: set[str] | None = None
    if voice_store is not None:
        voice_clips = {line: clip.file for line, clip in voice_store.read().clips.items()}
        allowed = _allowed_public_voice_lines(voice_store, allowed_voice_lines)
    bundle = shared_export.export_release_bundle(
        store,
        release_id=release_id,
        release_prefix="flashtap",
        app_version=__version__,
        asset_lookup=catalogue_assets(),
        voice_clips=voice_clips,
        allowed_voice_lines=allowed,
    )
    ov_store = OverlayStore(engine, models.OVERLAYS)
    exported_overlays: list[dict[str, Any]] = []
    for ov_row in ov_store.list_overlays():
        if ov_row.status == "retired":
            continue
        target_ver = (
            ov_row.live_version
            if ov_row.status == "live" and ov_row.live_version is not None
            else ov_row.latest_version
        )
        stored_ov = ov_store.get_version(ov_row.id, target_ver)
        if stored_ov is not None:
            exported_overlays.append(
                {
                    "id": stored_ov.overlay_id,
                    "version": stored_ov.version,
                    "content_hash": stored_ov.content_hash,
                    "spec": stored_ov.spec.model_dump(mode="json"),
                }
            )
    if exported_overlays:
        bundle["overlays"] = exported_overlays
    return bundle


def import_release_bundle(
    engine: Engine,
    bundle_data: Mapping[str, Any],
    *,
    voice_store: voice.Store | None = None,
    seeds: int | None = None,
    publish: bool = True,
) -> dict[str, Any]:
    """Idempotently import snapshots and template revisions from a portable release bundle.

    Skips entries whose canonical `content_hash` already matches the live revision without appending a revision or
    moving either pointer. Retired destination templates whose spec differs are left untouched and listed in `failed`.
    When `publish=True`, runs destination `publish`-mode verification (nonzero seed sweep) before promoting the live
    pointer; templates that fail stay staged as unpublished versions and are listed in `failed`.
    """
    store = TemplateStore(engine, models.TEMPLATES)
    if seeds is not None and seeds < 1:
        raise ValueError(f"seeds must be at least 1, got {seeds}")
    store = TemplateStore(engine, models.TEMPLATES)
    snaps_result = shared_export.import_release_bundle(
        store,
        {"input_snapshots": bundle_data.get("input_snapshots", {})},
        seeds=seeds,
        publish=False,
        author="migration",
        note="imported release",
    )
    snaps_imported = int(snaps_result["snapshots"])

    ov_store = OverlayStore(engine, models.OVERLAYS)
    for ov_entry in cast("list[Mapping[str, Any]]", bundle_data.get("overlays", [])):
        ov_spec = TemplateOverlay.model_validate(ov_entry["spec"])
        ov_digest = overlay_content_hash(ov_spec)
        existing_ov = ov_store.get_overlay(ov_spec.id)
        if existing_ov is not None:
            latest_ov = ov_store.get_version(ov_spec.id, existing_ov.latest_version)
            if latest_ov is not None and latest_ov.content_hash == ov_digest:
                continue
        ov_store.save_version(ov_spec, author="migration", note="imported release")

    if not publish:
        res = shared_export.import_release_bundle(
            store,
            {"templates": bundle_data.get("templates", [])},
            seeds=seeds,
            publish=False,
            author="migration",
            note="imported release",
        )
        res["snapshots"] = snaps_imported
        return res

    from flashtap.templates.families.overlays import use_overlay_pool

    ctx = build_verification_context(engine, voice_store=voice_store)
    reg = default_registry()
    ov_stories = load_db_overlays(engine, overlay_kind="story")
    ov_lessons = load_db_overlays(engine, overlay_kind="spoken_lesson")
    tpls_imported = 0
    tpls_skipped = 0
    published = 0
    staged = 0
    failed: list[str] = []
    for entry in cast("list[Mapping[str, Any]]", bundle_data.get("templates", [])):
        spec = RoundTemplate.model_validate(entry["spec"])
        digest = content_hash(spec)
        existing = store.get_template(spec.id)
        if existing is not None and existing.live_version is not None:
            live = store.get_version(spec.id, existing.live_version)
            if live is not None and live.content_hash == digest:
                tpls_skipped += 1
                continue
        if existing is not None and existing.status == "retired":
            failed.append(spec.id)
            continue
        if existing is not None:
            latest = store.get_version(spec.id, existing.latest_version)
            if latest is not None and latest.content_hash == digest:
                target_version = latest.version
                tpls_skipped += 1
            else:
                target_version = store.save_version(spec, author="migration", note="imported release").version
                tpls_imported += 1
        else:
            target_version = store.save_version(spec, author="migration", note="imported release").version
            tpls_imported += 1
        stored = store.get_version(spec.id, target_version)
        if stored is None:
            raise RuntimeError(f"Saved version {spec.id}@{target_version} could not be reloaded.")
        with use_overlay_pool(stories=ov_stories, lessons=ov_lessons):
            report = verify_template(
                stored.spec,
                reg,
                ctx,
                mode="publish",
                seeds=seeds,
                overlays=(*ov_stories, *ov_lessons),
            )
        if report.ok:
            store.publish(spec.id, target_version, review_summary=verification_summary(report), note="imported release")
            published += 1
        else:
            staged += 1
            failed.append(spec.id)
    return {
        "snapshots": snaps_imported,
        "templates": tpls_imported,
        "skipped": tpls_skipped,
        "published": published,
        "staged": staged,
        "failed": failed,
    }
