"""Portable D1/R2 release bundle export and import over `strata_python.templates.store.TemplateStore`."""

from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import Any, cast

from sqlalchemy.engine import Engine
from strata_python.templates import RoundTemplate
from strata_python.templates.store import TemplateStore

from flashtap import __version__, voice
from flashtap.learners import models
from flashtap.templates.seed import catalogue_assets


def export_release_bundle(
    engine: Engine,
    *,
    release_id: str | None = None,
    voice_store: voice.Store | None = None,
) -> dict[str, Any]:
    """Export live templates, latest snapshots, Etch asset refs, and voice manifest as a portable JSON dict."""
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
        for line, clip in sorted(voice_store.read().clips.items()):
            voice_manifest[line] = f"voice/{clip.file}"
    bundle["voice_manifest"] = voice_manifest
    return bundle


def import_release_bundle(engine: Engine, bundle_data: Mapping[str, Any]) -> dict[str, int]:
    """Idempotently import snapshots and live template revisions from a portable release bundle."""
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

    tpls_imported = 0
    tpls_skipped = 0
    for entry in cast("list[Mapping[str, Any]]", bundle_data.get("templates", [])):
        spec = RoundTemplate.model_validate(entry["spec"])
        digest = str(entry.get("content_hash", ""))
        existing = store.get_template(spec.id)
        if existing is not None:
            latest = store.get_version(spec.id, existing.latest_version)
            if latest is not None and latest.content_hash == digest:
                if existing.live_version != latest.version:
                    store.publish(spec.id, latest.version, note="imported release")
                tpls_skipped += 1
                continue
        ver = store.save_version(spec, author="migration", note="imported release")
        store.publish(spec.id, ver.version, note="imported release")
        tpls_imported += 1
    return {"snapshots": snaps_imported, "templates": tpls_imported, "skipped": tpls_skipped}
