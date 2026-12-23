"""Typed API models and store helpers for `/api/v1/overlays/*`.

Exposes DB-backed `TemplateOverlay` listing, inspection, verification, idempotent draft version saving (accepting
either a full `TemplateOverlay` envelope or raw story/spoken-lesson JSON from `strata-agent`), and publish-gated
promotion with `input_snapshots` manifest pinning.
"""

from __future__ import annotations

import dataclasses
import datetime
import re
from collections.abc import Mapping
from typing import Any, cast

from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from strata_python import lessons as sl
from strata_python import readaloud
from strata_python.stories import Story, structure_story
from strata_python.stories import model as sm
from strata_python.templates import VerificationIssue, VerificationReport
from strata_python.templates.api import SAVE_RETRY_ATTEMPTS, verification_summary
from strata_python.templates.model import SkillLink, TemplateAuthor, TemplateStatus, VerifyMode
from strata_python.templates.overlay import (
    OVERLAY_SCHEMA_VERSION,
    OverlayKind,
    OverlayProvenance,
    TemplateOverlay,
    overlay_content_hash,
    overlay_from_lesson,
    overlay_from_story,
    verify_overlay,
)
from strata_python.templates.store import OverlayStore, StoredOverlay, StoredOverlayVersion, TemplateStore

from flashtap import verdicts, voice
from flashtap.learners import models
from flashtap.templates.overlays import normalize_overlay_id, overlay_source_for
from flashtap.templates.seed import build_verification_context, canonical_skill

_OVERLAY_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,119}$")
_QUESTION_KINDS: tuple[sm.QuestionKind, ...] = ("detail", "gap", "order", "sequence")


class _OverlayRequestError(ValueError):
    """Raised for request-level path/body mismatches (`overlay_id`, `overlay_kind`) that return HTTP 400 directly."""


class OverlayConflictError(Exception):
    """Raised when an idempotency key conflicts with different content or concurrent version writes exhaust retries."""


class VerifyOverlayIn(BaseModel):
    spec: dict[str, Any]
    overlay_kind: OverlayKind | None = None
    mode: VerifyMode = "draft"


class SaveOverlayVersionIn(BaseModel):
    spec: dict[str, Any]
    overlay_kind: OverlayKind | None = None
    author: TemplateAuthor = "human"
    author_run_id: str | None = None
    note: str | None = None
    review_summary: dict[str, Any] | None = None
    idempotency_key: str | None = None


class PublishOverlayIn(BaseModel):
    version: int = Field(ge=1)
    note: str = ""
    verdict_reason: verdicts.Reason = ""  # why a strata-agent draft needed the edit being published


class OverlaySummary(BaseModel):
    id: str
    overlay_kind: OverlayKind
    status: TemplateStatus
    live_version: int | None
    latest_version: int
    primary_skill: str | None
    note: str
    updated_at: datetime.datetime


class OverlayVersionOut(BaseModel):
    overlay_id: str
    version: int
    content_hash: str
    affordances: list[str]
    skills: list[dict[str, Any]]
    author: str
    author_run_id: str | None
    review_summary: dict[str, Any] | None
    spec: dict[str, Any]
    created_at: datetime.datetime


class OverlayDetail(OverlaySummary):
    live: OverlayVersionOut | None
    latest: OverlayVersionOut | None


class SaveOverlayVersionOut(BaseModel):
    version: OverlayVersionOut
    report: VerificationReport


class PublishOverlayOut(BaseModel):
    overlay: OverlaySummary
    report: VerificationReport


def _summary(row: StoredOverlay) -> OverlaySummary:
    return OverlaySummary(
        id=row.id,
        overlay_kind=row.overlay_kind,
        status=row.status,
        live_version=row.live_version,
        latest_version=row.latest_version,
        primary_skill=row.primary_skill,
        note=row.note,
        updated_at=row.updated_at,
    )


def _version_out(row: StoredOverlayVersion) -> OverlayVersionOut:
    return OverlayVersionOut(
        overlay_id=row.overlay_id,
        version=row.version,
        content_hash=row.content_hash,
        affordances=list(row.affordances),
        skills=[dict(s) for s in row.skills],
        author=row.author,
        author_run_id=row.author_run_id,
        review_summary=row.review_summary,
        spec=row.spec.model_dump(mode="json"),
        created_at=row.created_at,
    )


def _validate_overlay_id(overlay_id: str) -> str:
    norm = normalize_overlay_id(overlay_id)
    if norm != overlay_id or not _OVERLAY_ID_RE.match(overlay_id):
        raise ValueError(f"overlay_id must match ^[a-z][a-z0-9_-]{{0,119}}$, not {overlay_id!r}")
    return overlay_id


def _raw_story_to_overlay(
    raw: Mapping[str, Any],
    *,
    overlay_id: str,
    author: TemplateAuthor = "human",
    author_run_id: str | None = None,
) -> TemplateOverlay:
    """Convert raw `strata-agent` story JSON (`{title, paragraphs, questions, ...}`) into a `TemplateOverlay`."""
    title = str(raw.get("title") or "").strip()
    paragraphs = raw.get("paragraphs")
    if not title or not isinstance(paragraphs, list) or not paragraphs:
        raise ValueError("story payload requires non-empty `title` and `paragraphs`")
    raw_reading = raw.get("structure")
    reading: dict[str, Any] = dict(cast("Mapping[str, Any]", raw_reading)) if isinstance(raw_reading, Mapping) else {}
    base: Story = structure_story(
        {"title": title, "paragraphs": [str(p) for p in cast("list[Any]", paragraphs)]},
        reading,
        id=overlay_id,
    )
    sent_ids = [s.id for s in base.sentences]
    sent_id_set = set(sent_ids)
    raw_questions = raw.get("questions")
    if raw_questions is not None and not isinstance(raw_questions, list):
        raise ValueError("story `questions` must be a list")
    questions: list[sm.Question] = []
    for raw_q in cast("list[Any]", raw_questions or []):
        if not isinstance(raw_q, Mapping):
            raise ValueError("story question entries must be objects")
        q = cast("Mapping[str, Any]", raw_q)
        raw_choices_val = q.get("choices")
        if raw_choices_val is not None and not isinstance(raw_choices_val, list):
            raise ValueError("story question `choices` must be a list")
        raw_choices = cast("list[Any]", raw_choices_val or [])
        cards = tuple(sm.Choice(id=f"c{i}", text=str(c)) for i, c in enumerate(raw_choices))
        raw_kind = str(q.get("kind") or "detail")
        if raw_kind not in _QUESTION_KINDS:
            raise ValueError(f"unsupported story question kind {raw_kind!r}; expected one of {_QUESTION_KINDS}")
        kind = raw_kind
        raw_key = str(q.get("key") or "")
        if kind == "sequence":
            if raw_key.strip():
                parts = [part.strip() for part in raw_key.split(">")]
                by_text = {c.text: c.id for c in cards}
                unknown = [part for part in parts if not part or part not in by_text]
                if unknown:
                    raise ValueError(f"sequence key parts {unknown!r} do not match any choice")
                key = tuple(by_text[part] for part in parts)
            else:
                key = ()
        elif raw_key:
            match = next((c.id for c in cards if c.text == raw_key), None)
            if match is None:
                raise ValueError(f"story question key {raw_key!r} does not match any choice")
            key = (match,)
        else:
            key = ()
        raw_ev_val = q.get("evidence")
        if raw_ev_val is not None and not isinstance(raw_ev_val, list):
            raise ValueError("story question `evidence` must be a list")
        evidence_list: list[str] = []
        for idx in cast("list[Any]", raw_ev_val or []):
            if isinstance(idx, int) and not isinstance(idx, bool) and 1 <= idx <= len(sent_ids):
                evidence_list.append(sent_ids[idx - 1])
            elif isinstance(idx, str) and idx in sent_id_set:
                evidence_list.append(idx)
            else:
                raise ValueError(f"story question evidence entry {idx!r} does not resolve to a sentence")
        raw_skill = str(q.get("skill") or "").strip()
        q_skill = canonical_skill(raw_skill) if raw_skill else ""
        questions.append(
            sm.Question(
                id=str(q.get("id") or f"q{len(questions) + 1}"),
                kind=kind,
                skill=q_skill,
                prompt=str(q.get("prompt") or ""),
                choices=cards,
                key=key,
                evidence=tuple(evidence_list),
            )
        )
    level = str(raw.get("reading_level_used") or raw.get("level") or "early")
    theme = str(raw["theme"]) if isinstance(raw.get("theme"), str) and raw["theme"].strip() else None
    story = dataclasses.replace(base, level=level, questions=tuple(questions))
    ov = overlay_from_story(
        story,
        status="draft",
        provenance=OverlayProvenance(author=author, author_run_id=author_run_id),
        extensions={"paragraphs": [str(p) for p in cast("list[Any]", paragraphs)]},
    )
    canon_skills = tuple(SkillLink(skill=canonical_skill(sk.skill), role=sk.role) for sk in ov.skills)
    return ov.model_copy(update={"skills": canon_skills, "level": level, "theme": theme})


def _raw_lesson_to_overlay(
    raw: Mapping[str, Any],
    *,
    overlay_id: str,
    author: TemplateAuthor = "human",
    author_run_id: str | None = None,
) -> TemplateOverlay:
    """Convert raw `strata-agent` lesson JSON (`strata_python.lessons.Lesson`) into a `TemplateOverlay`."""
    payload = dict(raw)
    existing_id = payload.get("id")
    if isinstance(existing_id, str) and existing_id.strip() and normalize_overlay_id(existing_id) != overlay_id:
        raise _OverlayRequestError(f"lesson id {existing_id!r} does not match path overlay id {overlay_id!r}")
    payload["id"] = overlay_id
    raw_skill = payload.get("skill")
    if isinstance(raw_skill, str) and raw_skill.strip():
        payload["skill"] = canonical_skill(raw_skill)
    raw_also = payload.get("also")
    if isinstance(raw_also, list):
        payload["also"] = [
            canonical_skill(item) if isinstance(item, str) and item.strip() else item
            for item in cast("list[Any]", raw_also)
        ]
    lesson = readaloud.decode(sl.Lesson, payload, "lesson")
    sources = tuple(dict.fromkeys(c.source.strip() for c in lesson.claims if c.source.strip()))
    ov = overlay_from_lesson(
        lesson,
        status="draft",
        provenance=OverlayProvenance(author=author, author_run_id=author_run_id, sources=sources),
    )
    canon_skills = tuple(SkillLink(skill=canonical_skill(sk.skill), role=sk.role) for sk in ov.skills)
    return ov.model_copy(update={"skills": canon_skills})


def coerce_overlay(
    spec: Mapping[str, Any],
    *,
    overlay_id: str | None = None,
    overlay_kind: OverlayKind | None = None,
    author: TemplateAuthor = "human",
    author_run_id: str | None = None,
) -> TemplateOverlay:
    """Resolve either a full `TemplateOverlay` envelope or raw domain story/lesson JSON into a `TemplateOverlay`."""
    if spec.get("schema_version") == OVERLAY_SCHEMA_VERSION:
        ov = TemplateOverlay.model_validate(spec)
        if overlay_id is not None and ov.id != overlay_id:
            raise _OverlayRequestError(f"overlay id {ov.id!r} does not match path overlay id {overlay_id!r}")
        if overlay_kind is not None and ov.overlay_kind != overlay_kind:
            raise _OverlayRequestError(f"overlay_kind {ov.overlay_kind!r} does not match requested {overlay_kind!r}")
        return ov
    if overlay_kind == "story":
        oid = overlay_id or normalize_overlay_id(str(spec.get("id") or "story-draft"))
        return _raw_story_to_overlay(spec, overlay_id=oid, author=author, author_run_id=author_run_id)
    if overlay_kind == "spoken_lesson":
        oid = overlay_id or normalize_overlay_id(str(spec.get("id") or "lesson-draft"))
        return _raw_lesson_to_overlay(spec, overlay_id=oid, author=author, author_run_id=author_run_id)
    return TemplateOverlay.model_validate(spec)


def list_overlays(
    engine: Engine,
    *,
    overlay_kind: OverlayKind | None = None,
    status: TemplateStatus | None = None,
    primary_skill: str | None = None,
) -> list[OverlaySummary]:
    store = OverlayStore(engine, models.OVERLAYS)
    return [
        _summary(r) for r in store.list_overlays(overlay_kind=overlay_kind, status=status, primary_skill=primary_skill)
    ]


def get_overlay(engine: Engine, overlay_id: str) -> OverlayDetail | None:
    store = OverlayStore(engine, models.OVERLAYS)
    row = store.get_overlay(overlay_id)
    if row is None:
        return None
    live = store.get_version(overlay_id, row.live_version) if row.live_version is not None else None
    latest = store.get_version(overlay_id, row.latest_version)
    return OverlayDetail(
        **_summary(row).model_dump(),
        live=None if live is None else _version_out(live),
        latest=None if latest is None else _version_out(latest),
    )


def verify_overlay_spec(
    engine: Engine,
    spec: Mapping[str, Any],
    *,
    overlay_kind: OverlayKind | None = None,
    mode: VerifyMode = "draft",
    voice_store: voice.Store | None = None,
) -> VerificationReport:
    ctx = build_verification_context(engine, voice_store=voice_store if mode == "publish" else None)
    if spec.get("schema_version") == OVERLAY_SCHEMA_VERSION or overlay_kind is None:
        return verify_overlay(spec, ctx, mode=mode)
    try:
        coerced = coerce_overlay(spec, overlay_kind=overlay_kind)
    except (ValueError, KeyError, TypeError) as exc:
        tid = str(spec.get("id") or "")
        return VerificationReport(
            ok=False,
            mode=mode,
            template_id=tid,
            content_hash="",
            snapshots=dict(ctx.snapshots),
            duration_ms=0,
            issues=[
                VerificationIssue(
                    code="OVERLAY_CONTENT_INVALID",
                    severity="error",
                    stage="schema",
                    path="/",
                    message=str(exc),
                ),
            ],
        )
    return verify_overlay(coerced, ctx, mode=mode)


def _find_idempotent_version(
    store: OverlayStore,
    overlay_id: str,
    overlay: TemplateOverlay,
    digest: str,
    body: SaveOverlayVersionIn,
    idem_key: str | None,
) -> StoredOverlayVersion | None:
    versions = store.list_versions(overlay_id)
    if idem_key:
        for ver in reversed(versions):
            summary = ver.review_summary or {}
            if summary.get("idempotency_key") == idem_key:
                if ver.content_hash != digest or ver.spec.overlay_kind != overlay.overlay_kind:
                    raise OverlayConflictError(
                        f"idempotency_key {idem_key!r} already used for a different payload on {overlay_id}"
                    )
                return ver
    if body.author_run_id:
        for ver in reversed(versions):
            if (
                ver.author == body.author
                and ver.author_run_id == body.author_run_id
                and ver.content_hash == digest
                and ver.spec.overlay_kind == overlay.overlay_kind
            ):
                return ver
    return None


def save_overlay_version(
    engine: Engine,
    overlay_id: str,
    body: SaveOverlayVersionIn,
) -> tuple[SaveOverlayVersionOut | None, VerificationReport]:
    """Verify and idempotently persist a new immutable `TemplateOverlay` draft revision."""
    _validate_overlay_id(overlay_id)
    ctx = build_verification_context(engine)
    if body.spec.get("schema_version") != OVERLAY_SCHEMA_VERSION and body.overlay_kind is not None:
        # Validate id mismatch eagerly so path/spec mismatch returns 400 directly.
        raw_id = body.spec.get("id")
        if isinstance(raw_id, str) and raw_id.strip() and normalize_overlay_id(raw_id) != overlay_id:
            raise _OverlayRequestError(f"overlay id {raw_id!r} does not match path overlay id {overlay_id!r}")
    try:
        overlay = coerce_overlay(
            body.spec,
            overlay_id=overlay_id,
            overlay_kind=body.overlay_kind,
            author=body.author,
            author_run_id=body.author_run_id,
        )
    except _OverlayRequestError:
        raise
    except (ValueError, KeyError, TypeError):
        return None, verify_overlay_spec(engine, body.spec, overlay_kind=body.overlay_kind, mode="draft")

    report = verify_overlay(overlay, ctx, mode="draft")
    if not report.ok:
        return None, report

    store = OverlayStore(engine, models.OVERLAYS)
    existing_parent = store.get_overlay(overlay_id)
    if existing_parent is not None and existing_parent.overlay_kind != overlay.overlay_kind:
        raise _OverlayRequestError(
            f"overlay {overlay_id!r} has kind {existing_parent.overlay_kind!r}, cannot save {overlay.overlay_kind!r}"
        )

    digest = overlay_content_hash(overlay)
    idem_key = (body.idempotency_key or "").strip() or None
    merged_summary: dict[str, Any] = {
        **(dict(body.review_summary) if body.review_summary else {}),
        **verification_summary(report),
    }
    merged_summary.pop("idempotency_key", None)
    if idem_key:
        merged_summary["idempotency_key"] = idem_key

    last_err: IntegrityError | None = None
    for _ in range(SAVE_RETRY_ATTEMPTS):
        prior = _find_idempotent_version(store, overlay_id, overlay, digest, body, idem_key)
        if prior is not None:
            return SaveOverlayVersionOut(version=_version_out(prior), report=report), report
        try:
            stored = store.save_version(
                overlay,
                author=body.author,
                author_run_id=body.author_run_id,
                review_summary=merged_summary,
                note=body.note,
            )
            return SaveOverlayVersionOut(version=_version_out(stored), report=report), report
        except IntegrityError as exc:
            last_err = exc
    raise OverlayConflictError(f"concurrent version conflict for overlay {overlay_id}") from last_err


def publish_overlay_version(
    engine: Engine,
    overlay_id: str,
    body: PublishOverlayIn,
    *,
    voice_store: voice.Store | None = None,
) -> tuple[PublishOverlayOut | None, VerificationReport | None]:
    """Verify `body.version` in `publish` mode, promote to `live`, and pin the live manifest in `input_snapshots`."""
    store = OverlayStore(engine, models.OVERLAYS)
    stored = store.get_version(overlay_id, body.version)
    if stored is None:
        return None, None
    ctx = build_verification_context(engine, voice_store=voice_store)
    report = verify_overlay(stored.spec, ctx, mode="publish")
    if not report.ok:
        return None, report
    updated = store.publish(
        overlay_id,
        body.version,
        review_summary=verification_summary(report),
        note=body.note,
    )
    manifest, version_hash = store.export_manifest(updated.overlay_kind, status="live")
    if manifest:
        tpl_store = TemplateStore(engine, models.TEMPLATES)
        tpl_store.save_snapshot(
            overlay_source_for(updated.overlay_kind),
            version_hash,
            {"overlay_kind": updated.overlay_kind, "count": len(manifest)},
            manifest,
        )
    return PublishOverlayOut(overlay=_summary(updated), report=report), report


# What a version carries besides its words and questions: saving a draft again with its clips made is not an edit of it.
_NOT_WORDS = frozenset({"clips", "provenance", "status"})


def _words(value: object) -> object:
    if isinstance(value, dict):
        return {k: _words(v) for k, v in cast("dict[str, object]", value).items() if k not in _NOT_WORDS}
    return [_words(v) for v in cast("list[object]", value)] if isinstance(value, list) else value


def _overlay_words(v: StoredOverlayVersion) -> object:
    return _words(v.spec.model_dump(mode="json"))


def judged_use(engine: Engine, overlay_id: str, body: PublishOverlayIn) -> verdicts.Judged | None:
    """What publishing this version says of the strata-agent draft it is or was edited from. An edit goes without its
    text: the overlay here and the story or lesson strata-agent wrote are laid out differently, so nothing could be
    read from comparing them."""
    versions = OverlayStore(engine, models.OVERLAYS).list_versions(overlay_id)
    return verdicts.used(versions, body.version, reason=body.verdict_reason, note=body.note, content=_overlay_words)


__all__ = [
    "OverlayConflictError",
    "OverlayDetail",
    "OverlaySummary",
    "OverlayVersionOut",
    "PublishOverlayIn",
    "PublishOverlayOut",
    "SaveOverlayVersionIn",
    "SaveOverlayVersionOut",
    "VerifyOverlayIn",
    "coerce_overlay",
    "get_overlay",
    "judged_use",
    "list_overlays",
    "publish_overlay_version",
    "save_overlay_version",
    "verify_overlay_spec",
]
