"""Typed API models and store helpers for `/api/v1/templates`."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from strata_python.templates import (
    RoundTemplate,
    VerificationReport,
    verify_template,
)
from strata_python.templates.model import TemplateAuthor, TemplateStatus, VerifyMode
from strata_python.templates.store import StoredTemplate, StoredVersion, TemplateStore

from flashtap import kindstatus, voice
from flashtap.learners import models
from flashtap.mechanics import Mode
from flashtap.templates.parity import PARITY_SEEDS, ParityReport, check_parity
from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import (
    TemplateCheckIn,
    TemplateCheckOut,
    TemplateRoundOut,
    build_template_round,
    built_round_to_api,
    check_template_response,
    has_db_templates,
)
from flashtap.templates.seed import DEFAULT_INPUT_SOURCES, NATIVE_BUILDERS, build_verification_context


class CapabilitiesOut(BaseModel):
    generators: list[dict[str, Any]]
    input_sources: list[str]
    snapshots: dict[str, str]


class VerifyIn(BaseModel):
    spec: dict[str, Any]
    mode: VerifyMode = "draft"
    seeds: int | None = Field(default=None, ge=0, le=5000)


class VerifyVersionIn(BaseModel):
    mode: VerifyMode = "draft"
    seeds: int | None = Field(default=None, ge=0, le=5000)


class SaveVersionIn(BaseModel):
    spec: dict[str, Any]
    author: TemplateAuthor = "human"
    author_run_id: str | None = None
    note: str | None = None
    seeds: int | None = Field(default=None, ge=1, le=5000)


class PublishIn(BaseModel):
    version: int = Field(ge=1)
    note: str = ""
    seeds: int | None = Field(default=None, ge=1, le=5000)
    sync_legacy: bool = False


class StatusIn(BaseModel):
    status: Literal["draft", "retired"]
    note: str = ""
    sync_legacy: bool = False


class ParityIn(BaseModel):
    mode: Mode
    spec: dict[str, Any] | None = None
    seeds: int = Field(default=120, ge=1, le=500)


class TemplateSummary(BaseModel):
    id: str
    status: TemplateStatus
    live_version: int | None
    latest_version: int
    note: str
    updated_at: datetime


class TemplateVersionOut(BaseModel):
    template_id: str
    version: int
    content_hash: str
    author: str
    author_run_id: str | None
    review_summary: dict[str, Any] | None
    spec: dict[str, Any]
    created_at: datetime


class TemplateDetail(TemplateSummary):
    live: TemplateVersionOut | None
    latest: TemplateVersionOut | None


class SaveVersionOut(BaseModel):
    version: TemplateVersionOut
    report: VerificationReport


class PublishOut(BaseModel):
    template: TemplateSummary
    report: VerificationReport


def _summary(row: StoredTemplate) -> TemplateSummary:
    return TemplateSummary(
        id=row.id,
        status=row.status,
        live_version=row.live_version,
        latest_version=row.latest_version,
        note=row.note,
        updated_at=row.updated_at,
    )


def _version_out(row: StoredVersion) -> TemplateVersionOut:
    return TemplateVersionOut(
        template_id=row.template_id,
        version=row.version,
        content_hash=row.content_hash,
        author=row.author,
        author_run_id=row.author_run_id,
        review_summary=row.review_summary,
        spec=row.spec.model_dump(mode="json"),
        created_at=row.created_at,
    )


def _compact_summary(report: VerificationReport) -> dict[str, Any]:
    return {
        "ok": report.ok,
        "mode": report.mode,
        "content_hash": report.content_hash,
        "snapshots": report.snapshots,
        "errors": sum(1 for i in report.issues if i.severity == "error"),
        "warnings": sum(1 for i in report.issues if i.severity == "warning"),
        "issue_codes": sorted({i.code for i in report.issues}),
    }


def capabilities(engine: Engine) -> CapabilitiesOut:
    ctx = build_verification_context(engine)
    return CapabilitiesOut(
        generators=default_registry().capabilities(),
        input_sources=sorted(DEFAULT_INPUT_SOURCES),
        snapshots=dict(ctx.snapshots),
    )


def list_templates(engine: Engine, *, status: TemplateStatus | None = None) -> list[TemplateSummary]:
    store = TemplateStore(engine, models.TEMPLATES)
    return [_summary(r) for r in store.list_templates(status=status)]


def live_ids(engine: Engine) -> list[str] | None:
    """Return live template IDs when `round_templates` is populated, else None (deferring to legacy `kindstatus`)."""
    if not has_db_templates(engine):
        return None
    store = TemplateStore(engine, models.TEMPLATES)
    return sorted(r.id for r in store.list_templates(status="live") if r.live_version is not None)


def list_versions(engine: Engine, template_id: str) -> list[TemplateVersionOut] | None:
    store = TemplateStore(engine, models.TEMPLATES)
    if store.get_template(template_id) is None:
        return None
    return [_version_out(v) for v in reversed(store.list_versions(template_id))]


def template_round(
    engine: Engine,
    template_id: str,
    *,
    version: int | None = None,
    level: int | None = None,
    choices: int | None = None,
    seed: int | None = None,
    tries: int | None = None,
    include_draft: bool = True,
) -> TemplateRoundOut:
    built = build_template_round(
        engine,
        template_id,
        version=version,
        level=level,
        choices=choices,
        seed=seed,
        include_draft=include_draft,
    )
    return built_round_to_api(built, tries=tries or None)


def check_response(
    engine: Engine,
    template_id: str,
    body: TemplateCheckIn,
    *,
    include_draft: bool = True,
) -> TemplateCheckOut:
    verdict = check_template_response(
        engine,
        template_id,
        version=body.version,
        level=body.level,
        choices=body.choices,
        seed=body.seed,
        response=body.response,
        include_draft=include_draft,
    )
    return TemplateCheckOut(correct=verdict.correct, score=verdict.score, reason=verdict.reason)


def get_template(engine: Engine, template_id: str) -> TemplateDetail | None:
    store = TemplateStore(engine, models.TEMPLATES)
    row = store.get_template(template_id)
    if row is None:
        return None
    live = store.get_version(template_id, row.live_version) if row.live_version is not None else None
    latest = store.get_version(template_id, row.latest_version)
    return TemplateDetail(
        **_summary(row).model_dump(),
        live=None if live is None else _version_out(live),
        latest=None if latest is None else _version_out(latest),
    )


def verify_spec(
    engine: Engine,
    spec: dict[str, Any],
    *,
    mode: VerifyMode = "draft",
    seeds: int | None = None,
    voice_store: voice.Store | None = None,
) -> VerificationReport:
    from flashtap.templates.families.overlays import use_overlay_pool
    from flashtap.templates.overlays import load_db_overlays

    ctx = build_verification_context(engine, voice_store=voice_store if mode == "publish" else None)
    ov_stories = load_db_overlays(engine, overlay_kind="story")
    ov_lessons = load_db_overlays(engine, overlay_kind="spoken_lesson")
    with use_overlay_pool(stories=ov_stories, lessons=ov_lessons):
        return verify_template(
            spec,
            default_registry(),
            ctx,
            mode=mode,
            seeds=seeds,
            overlays=(*ov_stories, *ov_lessons),
        )


def save_version(
    engine: Engine,
    template_id: str,
    body: SaveVersionIn,
) -> tuple[SaveVersionOut | None, VerificationReport]:
    """Verify `body.spec` in `draft` mode and persist a new immutable revision when `report.ok`."""
    report = verify_spec(engine, body.spec, mode="draft", seeds=body.seeds)
    if not report.ok:
        return None, report
    spec = RoundTemplate.model_validate(body.spec)
    if spec.id != template_id:
        raise ValueError(f"spec id {spec.id!r} does not match path template id {template_id!r}")
    store = TemplateStore(engine, models.TEMPLATES)
    last_err: IntegrityError | None = None
    for _ in range(3):
        try:
            stored = store.save_version(
                spec,
                author=body.author,
                author_run_id=body.author_run_id,
                review_summary=_compact_summary(report),
                note=body.note,
            )
            return SaveVersionOut(version=_version_out(stored), report=report), report
        except IntegrityError as exc:
            last_err = exc
    raise last_err if last_err is not None else RuntimeError("save_version retry loop exhausted")


def verify_version(
    engine: Engine,
    template_id: str,
    version: int,
    *,
    mode: VerifyMode = "draft",
    seeds: int | None = None,
    voice_store: voice.Store | None = None,
) -> VerificationReport | None:
    from flashtap.templates.families.overlays import use_overlay_pool
    from flashtap.templates.overlays import load_db_overlays

    store = TemplateStore(engine, models.TEMPLATES)
    stored = store.get_version(template_id, version)
    if stored is None:
        return None
    ctx = build_verification_context(engine, voice_store=voice_store if mode == "publish" else None)
    ov_stories = load_db_overlays(engine, overlay_kind="story")
    ov_lessons = load_db_overlays(engine, overlay_kind="spoken_lesson")
    with use_overlay_pool(stories=ov_stories, lessons=ov_lessons):
        return verify_template(
            stored.spec,
            default_registry(),
            ctx,
            mode=mode,
            seeds=seeds,
            overlays=(*ov_stories, *ov_lessons),
        )


_MODE_VALUES = frozenset(m.value for m in Mode)


def _restore_template_row(engine: Engine, prior: StoredTemplate) -> None:
    """Best-effort rollback of `round_templates` when a paired `kindstatus` write fails."""
    with engine.begin() as conn:
        conn.execute(
            update(models.TEMPLATES.templates)
            .where(models.TEMPLATES.templates.c.id == prior.id)
            .values(
                status=prior.status,
                live_version=prior.live_version,
                note=prior.note,
                updated_at=prior.updated_at,
            )
        )


def _sync_legacy_status(
    engine: Engine,
    db: Session,
    prior: StoredTemplate,
    target_mode: Mode,
    legacy_status: Literal["live", "draft"],
    note: str,
) -> None:
    try:
        kindstatus.set_status(db, [target_mode], legacy_status, note)
    except Exception:
        db.rollback()
        _restore_template_row(engine, prior)
        raise


def publish_version(
    engine: Engine,
    template_id: str,
    body: PublishIn,
    *,
    voice_store: voice.Store | None = None,
    db: Session | None = None,
) -> tuple[PublishOut | None, VerificationReport | None]:
    """Verify `body.version` in `publish` mode before promoting it to live.

    `round_template_versions.review_summary` retains the draft summary recorded when the version was saved
    (per `TemplateStore.publish`); the publish-mode verification report is returned in `PublishOut.report`.
    """
    report = verify_version(
        engine,
        template_id,
        body.version,
        mode="publish",
        seeds=body.seeds,
        voice_store=voice_store,
    )
    if report is None:
        return None, None
    if not report.ok:
        return None, report
    store = TemplateStore(engine, models.TEMPLATES)
    prior = store.get_template(template_id)
    if prior is None:
        return None, None
    updated = store.publish(
        template_id,
        body.version,
        review_summary=_compact_summary(report),
        note=body.note,
    )
    if body.sync_legacy and db is not None and template_id in _MODE_VALUES:
        _sync_legacy_status(engine, db, prior, Mode(template_id), "live", body.note)
    return PublishOut(template=_summary(updated), report=report), report


def set_template_status(
    engine: Engine,
    template_id: str,
    body: StatusIn,
    *,
    db: Session | None = None,
) -> TemplateSummary | None:
    store = TemplateStore(engine, models.TEMPLATES)
    prior = store.get_template(template_id)
    if prior is None:
        return None
    if body.status in ("draft", "retired") and prior.status == "live" and prior.live_version is not None:
        live_others = [
            r for r in store.list_templates(status="live") if r.live_version is not None and r.id != template_id
        ]
        if not live_others:
            raise ValueError("At least one template must stay live: a learner would have nothing to play.")
    sync_mode = Mode(template_id) if body.sync_legacy and db is not None and template_id in _MODE_VALUES else None
    if (
        sync_mode is not None
        and db is not None
        and body.status in ("draft", "retired")
        and not kindstatus._stays_live(db, [sync_mode])  # pyright: ignore[reportPrivateUsage]
    ):
        raise ValueError("At least one kind must stay live: a learner would have nothing to play.")
    updated = store.set_status(template_id, body.status, note=body.note)
    if sync_mode is not None and db is not None:
        _sync_legacy_status(engine, db, prior, sync_mode, "draft", body.note)
    return _summary(updated)


def check_template_parity(engine: Engine, body: ParityIn) -> ParityReport:
    if body.spec is not None:
        template = RoundTemplate.model_validate(body.spec)
    else:
        builder = NATIVE_BUILDERS.get(body.mode)
        if builder is None:
            raise ValueError(f"no native template registered for mode {body.mode.value!r}")
        template = builder(body.mode)
    ctx = build_verification_context(engine)
    seed_list = PARITY_SEEDS[: body.seeds] if body.seeds <= len(PARITY_SEEDS) else tuple(range(body.seeds))
    return check_parity(template, body.mode, registry=default_registry(), ctx=ctx, seeds=seed_list)
