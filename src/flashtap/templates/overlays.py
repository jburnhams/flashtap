"""Story and spoken-lesson `TemplateOverlay` codecs, DB seeding, and snapshot-pinned loading.

Bridges `packs/stories-heard.toml` (69 stories) and `packs/lessons-heard.toml` (14 spoken lessons) onto
`strata_python.templates.overlay` and `OverlayStore`, keeping immutable manifest snapshots under
`overlays:story` and `overlays:spoken_lesson` in `input_snapshots`.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable, Mapping
from functools import cache
from typing import Any, cast

from sqlalchemy.engine import Engine
from strata_python import lessons as sl
from strata_python import readaloud
from strata_python.stories import Story, structure_story
from strata_python.stories import model as sm
from strata_python.templates.model import SkillLink
from strata_python.templates.overlay import (
    OverlayKind,
    OverlayProvenance,
    TemplateOverlay,
    overlay_content_hash,
    overlay_from_lesson,
    overlay_from_story,
    overlay_manifest,
    overlay_manifest_hash,
)
from strata_python.templates.store import OverlayStore, TemplateStore

from flashtap import content
from flashtap.content.model import PackLesson, PackStory
from flashtap.learners import models

OVERLAY_SOURCE_STORY = "overlays:story"
OVERLAY_SOURCE_LESSON = "overlays:spoken_lesson"

_OVERLAY_SOURCES: Mapping[OverlayKind, str] = {
    "story": OVERLAY_SOURCE_STORY,
    "spoken_lesson": OVERLAY_SOURCE_LESSON,
}


def normalize_overlay_id(raw: str) -> str:
    """Lowercase legacy pack IDs (`change-sky-R` -> `change-sky-r`) to satisfy `TemplateOverlay.id`."""
    return raw.strip().lower()


def pack_id_of(overlay: TemplateOverlay) -> str:
    """Return the original case-preserving pack ID stored in `extensions['pack_id']`, or `overlay.id`."""
    raw = overlay.extensions.get("pack_id")
    return str(raw) if raw else overlay.id


def pack_story_to_story(p: PackStory) -> Story:
    """Convert a `PackStory` (with optional `structure` and `questions`) into a `strata_python.stories.Story`."""
    reading: dict[str, Any] = json.loads(p.structure) if p.structure else {}
    base = structure_story(
        {"title": p.title, "paragraphs": list(p.paragraphs)},
        reading,
        id=normalize_overlay_id(p.id),
    )
    sent_ids = [s.id for s in base.sentences]
    questions: list[sm.Question] = []
    for q in p.questions:
        cards = tuple(sm.Choice(id=f"c{i}", text=c) for i, c in enumerate(q.choices))
        if q.kind == "sequence":
            parts = [part.strip() for part in q.key.split(">")]
            by_text = {c.text: c.id for c in cards}
            key = tuple(by_text[part] for part in parts if part in by_text)
        else:
            match = next((c.id for c in cards if c.text == q.key), None)
            key = (match,) if match is not None else ()
        evidence = tuple(sent_ids[idx - 1] for idx in q.evidence if 1 <= idx <= len(sent_ids))
        questions.append(
            sm.Question(
                id=q.id,
                kind=q.kind,
                skill=q.skill,
                prompt=q.prompt,
                choices=cards,
                key=key,
                evidence=evidence,
            )
        )
    return dataclasses.replace(base, questions=tuple(questions))


def pack_story_to_overlay(p: PackStory, *, source_version: int | None = None) -> TemplateOverlay:
    """Build a `TemplateOverlay` (`overlay_kind='story'`, `status='draft'`) from a `PackStory`."""
    from flashtap.templates.seed import canonical_skill

    story = pack_story_to_story(p)
    ov = overlay_from_story(
        story,
        status="draft",
        provenance=OverlayProvenance(
            source_pack="stories.heard",
            source_version=source_version,
            author="migration",
        ),
        extensions={"pack_id": p.id, "band": p.band, "paragraphs": list(p.paragraphs)},
    )
    canon_skills = tuple(SkillLink(skill=canonical_skill(sk.skill), role=sk.role) for sk in ov.skills)
    return ov.model_copy(update={"skills": canon_skills})


def pack_lesson_to_overlay(p: PackLesson, *, source_version: int | None = None) -> TemplateOverlay:
    """Build a `TemplateOverlay` (`overlay_kind='spoken_lesson'`, `status='draft'`) from a `PackLesson`."""
    lesson = readaloud.decode(sl.Lesson, json.loads(p.lesson), "lesson")
    sources = tuple(dict.fromkeys(c.source.strip() for c in lesson.claims if c.source.strip()))
    return overlay_from_lesson(
        lesson,
        status="draft",
        provenance=OverlayProvenance(
            source_pack="lessons.heard",
            source_version=source_version,
            author="migration",
            sources=sources,
        ),
        extensions={"pack_id": p.id, "pack_skill": p.skill},
    )


def overlay_to_story(overlay: TemplateOverlay) -> Story:
    """Decode a story `TemplateOverlay` back into its `strata_python.stories.Story` domain object."""
    return readaloud.decode(Story, dict(overlay.content), "story")


def overlay_to_lesson(overlay: TemplateOverlay) -> sl.Lesson:
    """Decode a spoken-lesson `TemplateOverlay` back into its `strata_python.lessons.Lesson` domain object."""
    return readaloud.decode(sl.Lesson, dict(overlay.content), "lesson")


def _pack_version(pack_name: str) -> int | None:
    for pack in content.load().packs:
        if pack.pack == pack_name:
            return pack.version
    return None


@cache
def load_pack_overlays() -> tuple[tuple[TemplateOverlay, ...], tuple[TemplateOverlay, ...]]:
    """Return `(story_overlays, lesson_overlays)` built from the shipped TOML packs, ordered by legacy pack ID."""
    reg = content.load()
    story_ver = _pack_version("stories.heard")
    lesson_ver = _pack_version("lessons.heard")
    stories = tuple(
        pack_story_to_overlay(p, source_version=story_ver) for p in sorted(reg.stories.values(), key=lambda s: s.id)
    )
    lessons = tuple(
        pack_lesson_to_overlay(p, source_version=lesson_ver) for p in sorted(reg.lessons.values(), key=lambda x: x.id)
    )
    return stories, lessons


def overlay_source_for(kind: OverlayKind) -> str:
    return _OVERLAY_SOURCES[kind]


def manifest_snapshot(overlays: Iterable[TemplateOverlay | tuple[TemplateOverlay, int]]) -> tuple[dict[str, Any], str]:
    """Build `(manifest, version_hash)` ready to store under `overlays:story` / `overlays:spoken_lesson`."""
    manifest = overlay_manifest(overlays)
    return manifest, overlay_manifest_hash(manifest)


def seed_overlays(engine: Engine) -> dict[str, int]:
    """Idempotently seed all pack stories and lessons into `OverlayStore` and pin manifests in `input_snapshots`."""
    ov_store = OverlayStore(engine, models.OVERLAYS)
    tpl_store = TemplateStore(engine, models.TEMPLATES)
    pack_stories, pack_lessons = load_pack_overlays()

    seeded = 0
    skipped = 0
    for ov in (*pack_stories, *pack_lessons):
        digest = overlay_content_hash(ov)
        existing = ov_store.get_overlay(ov.id)
        if existing is not None:
            latest = ov_store.get_version(ov.id, existing.latest_version)
            if latest is not None and latest.content_hash == digest:
                skipped += 1
                continue
        ov_store.save_version(ov, author="migration", note="seeded from pack")
        seeded += 1

    snaps = 0
    for kind in ("story", "spoken_lesson"):
        source = _OVERLAY_SOURCES[kind]
        manifest, version_hash = ov_store.export_manifest(kind, status="draft")
        if manifest:
            tpl_store.save_snapshot(
                source,
                version_hash,
                {"overlay_kind": kind, "count": len(manifest)},
                manifest,
            )
            snaps += 1
    return {
        "seeded": seeded,
        "skipped": skipped,
        "snapshots": snaps,
        "stories": len(pack_stories),
        "lessons": len(pack_lessons),
    }


def load_db_overlays(
    engine: Engine | None,
    *,
    overlay_kind: OverlayKind | None = None,
    snapshot_hash: str | None = None,
    include_drafts: bool = True,
) -> tuple[TemplateOverlay, ...]:
    """Load overlays from `OverlayStore` (or packaged packs when unseeded / `engine is None`).

    When `snapshot_hash` is given for a single `overlay_kind`, resolves strictly the exact `(overlay_id, version)`
    entries pinned in that `input_snapshots` manifest so peer-pool rounds replay identically even after later edits.
    """
    if engine is None:
        stories, lessons = load_pack_overlays()
        if overlay_kind == "story":
            return stories
        if overlay_kind == "spoken_lesson":
            return lessons
        return (*stories, *lessons)

    ov_store = OverlayStore(engine, models.OVERLAYS)
    if snapshot_hash is not None and overlay_kind is not None:
        tpl_store = TemplateStore(engine, models.TEMPLATES)
        snap = tpl_store.get_snapshot(_OVERLAY_SOURCES[overlay_kind], snapshot_hash)
        if snap is None:
            raise KeyError(f"Unknown {_OVERLAY_SOURCES[overlay_kind]} snapshot {snapshot_hash!r}.")
        raw_payload: Any = snap.payload
        if not isinstance(raw_payload, dict):
            raise KeyError(f"Unknown {_OVERLAY_SOURCES[overlay_kind]} snapshot {snapshot_hash!r}.")
        out: list[TemplateOverlay] = []
        for oid, raw_meta in sorted(cast("dict[str, Any]", raw_payload).items()):
            ver = int(cast("Mapping[str, Any]", raw_meta)["version"])
            stored = ov_store.get_version(str(oid), ver)
            if stored is None:
                raise KeyError(f"Pinned overlay {oid!r}@{ver} missing from template_overlay_versions.")
            out.append(stored.spec)
        return tuple(out)

    rows = ov_store.list_overlays(overlay_kind=overlay_kind)
    if not rows:
        stories, lessons = load_pack_overlays()
        if overlay_kind == "story":
            return stories
        if overlay_kind == "spoken_lesson":
            return lessons
        return (*stories, *lessons)

    loaded: list[TemplateOverlay] = []
    for row in rows:
        if row.status == "retired":
            continue
        if row.status == "live" and row.live_version is not None:
            target = row.live_version
        elif include_drafts:
            target = row.latest_version
        else:
            continue
        stored = ov_store.get_version(row.id, target)
        if stored is not None:
            loaded.append(stored.spec)
    return tuple(loaded)


__all__ = [
    "OVERLAY_SOURCE_LESSON",
    "OVERLAY_SOURCE_STORY",
    "load_db_overlays",
    "load_pack_overlays",
    "manifest_snapshot",
    "normalize_overlay_id",
    "overlay_source_for",
    "overlay_to_lesson",
    "overlay_to_story",
    "pack_id_of",
    "pack_lesson_to_overlay",
    "pack_story_to_overlay",
    "pack_story_to_story",
    "seed_overlays",
]
