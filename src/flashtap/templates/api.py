"""Typed API models and store helpers for `/api/v1/templates`."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from strata_python.templates import (
    RoundTemplate,
    VerificationReport,
    verify_template,
)
from strata_python.templates.model import TemplateAuthor, TemplateStatus, VerifyMode
from strata_python.templates.store import StoredTemplate, StoredVersion, TemplateStore

from flashtap import voice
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


class StatusIn(BaseModel):
    status: Literal["draft", "retired"]
    note: str = ""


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
    ctx = build_verification_context(engine, voice_store=voice_store if mode == "publish" else None)
    return verify_template(spec, default_registry(), ctx, mode=mode, seeds=seeds)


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
    store = TemplateStore(engine, models.TEMPLATES)
    stored = store.get_version(template_id, version)
    if stored is None:
        return None
    ctx = build_verification_context(engine, voice_store=voice_store if mode == "publish" else None)
    return verify_template(stored.spec, default_registry(), ctx, mode=mode, seeds=seeds)


def publish_version(
    engine: Engine,
    template_id: str,
    body: PublishIn,
    *,
    voice_store: voice.Store | None = None,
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
    updated = store.publish(
        template_id,
        body.version,
        review_summary=_compact_summary(report),
        note=body.note,
    )
    return PublishOut(template=_summary(updated), report=report), report


def set_template_status(engine: Engine, template_id: str, body: StatusIn) -> TemplateSummary | None:
    store = TemplateStore(engine, models.TEMPLATES)
    if store.get_template(template_id) is None:
        return None
    updated = store.set_status(template_id, body.status, note=body.note)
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
