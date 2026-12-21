"""Portable D1/R2 release bundle export and import delegating to `strata_python.templates.export`."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from sqlalchemy.engine import Engine
from strata_python.templates import export as shared_export
from strata_python.templates.store import TemplateStore

from flashtap import __version__, voice
from flashtap.learners import models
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
    return shared_export.export_release_bundle(
        store,
        release_id=release_id,
        release_prefix="flashtap",
        app_version=__version__,
        asset_lookup=catalogue_assets(),
        voice_clips=voice_clips,
        allowed_voice_lines=allowed,
    )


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
    return shared_export.import_release_bundle(
        store,
        bundle_data,
        registry=default_registry() if publish else None,
        context_factory=(lambda: build_verification_context(engine, voice_store=voice_store)) if publish else None,
        seeds=seeds,
        publish=publish,
        author="migration",
        note="imported release",
    )
