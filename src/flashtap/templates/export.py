"""Portable D1/R2 release bundle export and import over `strata_python.templates.store.TemplateStore`."""

from __future__ import annotations

import datetime
from collections.abc import Collection, Mapping
from typing import Any, cast

from sqlalchemy.engine import Engine
from strata_python.templates import RoundTemplate, content_hash, verify_template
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
    rid = release_id or datetime.datetime.now(datetime.UTC).strftime("flashtap-%Y%m%dT%H%M%SZ")
    bundle = store.export_release(rid, app_version=__version__)
    assets = catalogue_assets()
    used_pictures: set[str] = set()
    for tpl_entry in cast("list[dict[str, Any]]", bundle["templates"]):
        spec = cast("dict[str, Any]", tpl_entry["spec"])
        icon = cast("dict[str, Any]", spec.get("icon", {}))
        if icon.get("picture"):
            used_pictures.add(str(icon["picture"]))
        for inp in cast("dict[str, dict[str, Any]]", spec.get("inputs", {})).values():
            if inp.get("picture"):
                used_pictures.add(str(inp["picture"]))
    bundle["etch_assets"] = [
        {
            "name": name,
            "look": assets[name].look if name in assets else "",
            "svg_sha256": assets[name].svg_sha256 if name in assets else "",
            "r2_key": f"etch/{name}.svg",
        }
        for name in sorted(used_pictures)
    ]
    voice_manifest: dict[str, str] = {}
    if voice_store is not None:
        allowed = _allowed_public_voice_lines(voice_store, allowed_voice_lines)
        for line, clip in sorted(voice_store.read().clips.items()):
            if line in allowed:
                voice_manifest[line] = f"voice/{clip.file}"
    bundle["voice_manifest"] = voice_manifest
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

    Skips entries whose `content_hash` already matches the live revision without appending a revision or moving
    either pointer. When `publish=True`, runs destination `publish`-mode verification (nonzero seed sweep) before
    promoting the live pointer; templates that fail stay staged as unpublished versions and are listed in `failed`.
    """
    if seeds is not None and seeds < 1:
        raise ValueError(f"seeds must be at least 1, got {seeds}")
    store = TemplateStore(engine, models.TEMPLATES)
    snaps_imported = 0
    for source, raw_snap in cast("Mapping[str, Mapping[str, Any]]", bundle_data.get("input_snapshots", {})).items():
        store.save_snapshot(
            source,
            str(raw_snap["version_hash"]),
            cast("Mapping[str, Any]", raw_snap.get("meta", {})),
            raw_snap.get("payload", {}),
        )
        snaps_imported += 1

    ov_store = OverlayStore(engine, models.OVERLAYS)
    for ov_entry in cast("list[Mapping[str, Any]]", bundle_data.get("overlays", [])):
        ov_spec = TemplateOverlay.model_validate(ov_entry["spec"])
        ov_digest = str(ov_entry.get("content_hash") or overlay_content_hash(ov_spec))
        existing_ov = ov_store.get_overlay(ov_spec.id)
        if existing_ov is not None:
            latest_ov = ov_store.get_version(ov_spec.id, existing_ov.latest_version)
            if latest_ov is not None and latest_ov.content_hash == ov_digest:
                continue
        ov_store.save_version(ov_spec, author="migration", note="imported release")

    from flashtap.templates.families.overlays import use_overlay_pool

    ctx = build_verification_context(engine, voice_store=voice_store) if publish else None
    reg = default_registry() if publish else None
    ov_stories = load_db_overlays(engine, overlay_kind="story") if publish else ()
    ov_lessons = load_db_overlays(engine, overlay_kind="spoken_lesson") if publish else ()
    tpls_imported = 0
    tpls_skipped = 0
    published = 0
    staged = 0
    failed: list[str] = []
    for entry in cast("list[Mapping[str, Any]]", bundle_data.get("templates", [])):
        spec = RoundTemplate.model_validate(entry["spec"])
        digest = str(entry.get("content_hash") or content_hash(spec))
        existing = store.get_template(spec.id)
        if existing is not None and existing.live_version is not None:
            live = store.get_version(spec.id, existing.live_version)
            if live is not None and live.content_hash == digest:
                tpls_skipped += 1
                continue
        target_version: int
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
        if publish and ctx is not None and reg is not None:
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
                store.publish(spec.id, target_version, note="imported release")
                published += 1
            else:
                staged += 1
                failed.append(spec.id)
        else:
            staged += 1
    return {
        "snapshots": snaps_imported,
        "templates": tpls_imported,
        "skipped": tpls_skipped,
        "published": published,
        "staged": staged,
        "failed": failed,
    }
