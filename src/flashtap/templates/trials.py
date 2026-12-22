"""Flashtap canary trial orchestration, WIP-capped slot rotation, telemetry loop, and anonymized refinement briefs.

Thin app layer over `strata_python.templates.trial` and `TemplateStore`'s atomic trial transitions:
- Keeps `trial_meta` counters aligned with `review-and-trial.md`.
- Enforces strict anonymization on `strata-agent` refinement briefs (zero learner IDs, nicknames, session IDs, or
  event IDs ever leave learner records).
- Rotates the highest-priority easiest-first `perfect_review` revision into any slot freed by promote/quarantine.
"""

from __future__ import annotations

import datetime
import logging
from collections.abc import Mapping, Sequence
from typing import Any, Literal, cast

from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from strata_python.contracts import ApiModel
from strata_python.templates.api import verification_summary
from strata_python.templates.model import TemplateStatus
from strata_python.templates.store import StoredTemplate, StoredVersion, TemplateStore
from strata_python.templates.trial import (
    DEFAULT_NOVICE_CHANCE_RATE,
    DEFAULT_NOVICE_MASTERY_THRESHOLD,
    DEFAULT_T1_EXPOSURE,
    DEFAULT_T1_MASTERY_THRESHOLD,
    DEFAULT_T2_EXPOSURE,
    DEFAULT_TRIAL_MAX_ACTIVE,
    DEFAULT_TRIAL_MAX_PER_BAND,
    ActiveTrial,
    TrialCandidate,
    TrialConfig,
    TrialDecision,
    TrialStage,
    evaluate_trial_progress,
    initial_trial_meta,
    is_perfect_review,
    select_trial_slots,
    trial_queue_key,
)

from flashtap import kindstatus, settings, voice
from flashtap.engine import model as engine_model
from flashtap.engine.policy import TrialSlotSnapshot
from flashtap.engine.template_policy import band_of_template, step_counts_of
from flashtap.learners import models
from flashtap.learners import store as learner_store
from flashtap.learners.evidence import told_as_of
from flashtap.learners.models import Attempt, Decision, Rating
from flashtap.mechanics import Mode
from flashtap.templates.runtime import RuntimeTemplate, expand_candidates, load_runtime_templates, split_candidate_key

log_ = logging.getLogger(__name__)

_MODE_VALUES = frozenset(m.value for m in Mode)
MAX_BRIEF_SAMPLES = 15

ReviewProvenance = Literal["unreviewed_legacy", "reviewed_with_findings", "verified_clean"]


class AnonymizedTrialSample(BaseModel):
    """Strictly anonymized round sample for a `strata-agent` refinement brief (zero learner or session PII)."""

    template_id: str
    version: int = Field(ge=1)
    stage: TrialStage
    step: int | None = None
    seed: int = Field(ge=0)
    response: dict[str, Any] = Field(default_factory=dict)
    tries: int = Field(ge=1)
    outcome: str
    latency_ms: int = Field(ge=0)
    rating: int | None = None


class RefinementBriefOut(ApiModel):
    """Anonymized quarantine handoff brief ready for `strata-agent` `round_template` refinement."""

    template_id: str
    version: int = Field(ge=1)
    stage: TrialStage
    reason: str
    quarantined_at: str
    samples: list[AnonymizedTrialSample] = Field(default_factory=list[AnonymizedTrialSample])


class ActiveTrialOut(ApiModel):
    """One active canary trial row returned by `GET /api/v1/templates/trials`."""

    id: str
    title: str
    band: str | None = None
    status: TemplateStatus
    live_version: int | None = None
    trial_version: int = Field(ge=1)
    trial_meta: dict[str, Any] = Field(default_factory=dict)
    review_provenance: ReviewProvenance


class QueuedTrialOut(ApiModel):
    """One `perfect_review` revision awaiting a WIP-capped trial slot."""

    id: str
    title: str
    version: int = Field(ge=1)
    band: str | None = None
    is_live_refinement: bool = False
    skill_served: bool = False
    queue_reason: str = ""
    review_provenance: ReviewProvenance


class TrialQueueOut(ApiModel):
    """WIP-capped canary queue overview for `/kinds` and CLI inspection."""

    max_active: int = Field(ge=0)
    max_per_band: int | None = None
    active: list[ActiveTrialOut] = Field(default_factory=list[ActiveTrialOut])
    queued: list[QueuedTrialOut] = Field(default_factory=list[QueuedTrialOut])
    quarantined_briefs: list[RefinementBriefOut] = Field(default_factory=list[RefinementBriefOut])


def _normalize_per_band(value: int | None) -> int | None:
    if value is None or value == 0:
        return None
    return value


def _resolved_caps(max_active: int | None, max_per_band: int | None) -> tuple[int, int | None]:
    active_cap = settings.trial_max_active() if max_active is None else max_active
    raw_band = settings.trial_max_per_band() if max_per_band is None else max_per_band
    return active_cap, _normalize_per_band(raw_band)


def review_provenance_of(review_summary: Mapping[str, Any] | None) -> ReviewProvenance:
    """Derive fail-closed review provenance from a revision's `review_summary`."""
    if not isinstance(review_summary, Mapping) or not review_summary:
        return "unreviewed_legacy"
    has_audit = any(
        key in review_summary
        for key in ("sanity_ok", "review_findings", "model_families", "triage_bucket", "perfect_review")
    )
    if not has_audit:
        return "unreviewed_legacy"
    if review_summary.get("ok") is True and is_perfect_review(review_summary):
        return "verified_clean"
    return "reviewed_with_findings"


def _runtime_for_spec(row: StoredTemplate, ver: StoredVersion) -> RuntimeTemplate:
    return RuntimeTemplate(
        id=row.id,
        version=ver.version,
        status=row.status,
        spec=ver.spec,
        content_hash=ver.content_hash,
        snapshots={},
        trial_version=row.trial_version,
        trial_meta=dict(row.trial_meta) if row.trial_meta is not None else None,
    )


def band_label_of(row: StoredTemplate, ver: StoredVersion) -> str:
    """Return pathway band label (`B0`..`B7`) for a template revision."""
    return f"B{band_of_template(_runtime_for_spec(row, ver))}"


def _title_of(row: StoredTemplate, ver: StoredVersion | None) -> str:
    if ver is not None and ver.spec.title:
        return ver.spec.title
    return row.id


def _sanitize_samples(raw: object) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for raw_item in cast("list[object]", raw)[-MAX_BRIEF_SAMPLES:]:
        if not isinstance(raw_item, Mapping):
            continue
        item = cast("Mapping[str, Any]", raw_item)
        raw_resp = item.get("response")
        sample = AnonymizedTrialSample.model_validate(
            {
                "template_id": item.get("template_id", ""),
                "version": item.get("version", 1),
                "stage": item.get("stage", "calibration"),
                "step": item.get("step"),
                "seed": item.get("seed", 0),
                "response": dict(cast("Mapping[str, Any]", raw_resp)) if isinstance(raw_resp, Mapping) else {},
                "tries": max(1, int(item.get("tries", 1))),
                "outcome": str(item.get("outcome", "left")),
                "latency_ms": max(0, int(item.get("latency_ms", 0))),
                "rating": item.get("rating"),
            }
        )
        out.append(sample.model_dump(mode="json"))
    return out


def build_refinement_brief(
    template_id: str,
    version: int,
    stage: TrialStage,
    reason: str,
    samples: Sequence[Mapping[str, Any]],
    *,
    quarantined_at: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Build a strictly anonymized refinement brief (allowlisted fields only; zero learner PII)."""
    ts = (
        (
            quarantined_at.replace(tzinfo=datetime.UTC)
            if quarantined_at.tzinfo is None
            else quarantined_at.astimezone(datetime.UTC)
        )
        if quarantined_at is not None
        else datetime.datetime.now(datetime.UTC)
    )
    validated_samples = [
        AnonymizedTrialSample.model_validate(
            {
                "template_id": template_id,
                "version": version,
                "stage": s.get("stage", stage),
                "step": s.get("step"),
                "seed": int(s.get("seed", 0)),
                "response": dict(s["response"]) if isinstance(s.get("response"), Mapping) else {},
                "tries": max(1, int(s.get("tries", 1))),
                "outcome": str(s.get("outcome", "left")),
                "latency_ms": max(0, int(s.get("latency_ms", 0))),
                "rating": s.get("rating"),
            }
        )
        for s in list(samples)[-MAX_BRIEF_SAMPLES:]
    ]
    brief = RefinementBriefOut(
        template_id=template_id,
        version=version,
        stage=stage,
        reason=reason,
        quarantined_at=ts.isoformat(),
        samples=validated_samples,
    )
    return brief.model_dump(mode="json")


def _sample_from_attempt(
    template_id: str,
    attempt: Attempt,
    stage: TrialStage,
    *,
    rating: int | None = None,
) -> dict[str, Any]:
    latency_ms = max(
        0, int((models.utc(attempt.answered_at) - models.utc(attempt.presented_at)).total_seconds() * 1000)
    )
    return AnonymizedTrialSample(
        template_id=template_id,
        version=attempt.version,
        stage=stage,
        step=attempt.level,
        seed=attempt.seed,
        response=dict(attempt.first_answer),
        tries=max(1, attempt.tries),
        outcome=attempt.outcome,
        latency_ms=latency_ms,
        rating=rating,
    ).model_dump(mode="json")


def _served_skills(store: TemplateStore, rows: Sequence[StoredTemplate]) -> set[str]:
    served: set[str] = set()
    for row in rows:
        if row.status == "live" and row.live_version is not None:
            ver = store.get_version(row.id, row.live_version)
            if ver is not None:
                primary = _runtime_for_spec(row, ver).pack_primary_skill
                if primary:
                    served.add(primary)
    return served


def _learner_band_for_catalog(
    k: engine_model.Knowledge,
    catalog: Mapping[str, RuntimeTemplate],
) -> int:
    expanded = [t for t in expand_candidates(catalog) if t.status == "live" and t.role != "transfer"]
    by_band: dict[int, set[str]] = {}
    for tpl in expanded:
        if tpl.pack_primary_skill:
            by_band.setdefault(band_of_template(tpl), set()).add(tpl.pack_primary_skill)
    if not by_band:
        return 0
    band = 0
    for idx in range(max(by_band) + 1):
        skills = by_band.get(idx)
        if not skills:
            if idx == band:
                band = idx + 1
            continue
        mastered = sum(1 for s in skills if k.state(s).seen and k.p(s) >= 0.85)
        if mastered / len(skills) >= 2 / 3:
            band = idx + 1
        else:
            break
    return band


def _is_ahead_of_band(
    db: Session | None,
    engine: Engine,
    primary_skill: str,
    tpl_band: int,
) -> bool:
    """Return True only when learners exist and none qualifies for T1 calibration on this template."""
    if db is None:
        return False
    learners = learner_store.list_learners(db)
    if not learners:
        return False
    catalog = load_runtime_templates(engine, include_drafts=True)
    expanded = expand_candidates(catalog)
    g = engine_model.graph_for_skills({s for t in expanded for s in t.pack_skills})
    step_counts = step_counts_of(expanded)
    now = datetime.datetime.now(datetime.UTC)
    for row in learners:
        log = learner_store.events(db, row.id)
        told = told_as_of(learner_store.told(db, row.id), now)
        k = engine_model.fold(log, g, told=told, step_counts=step_counts)
        if primary_skill and k.p(primary_skill) >= DEFAULT_T1_MASTERY_THRESHOLD:
            return False
        if _learner_band_for_catalog(k, catalog) > tpl_band:
            return False
    return True


def _collect_queue_state(
    store: TemplateStore,
) -> tuple[
    list[tuple[StoredTemplate, StoredVersion]],
    list[tuple[TrialCandidate, StoredTemplate, StoredVersion]],
    list[RefinementBriefOut],
]:
    rows = [r for r in store.list_templates() if r.status != "retired"]
    served = _served_skills(store, rows)
    active: list[tuple[StoredTemplate, StoredVersion]] = []
    candidates: list[tuple[TrialCandidate, StoredTemplate, StoredVersion]] = []
    briefs: list[RefinementBriefOut] = []

    for row in rows:
        if row.trial_version is not None:
            ver = store.get_version(row.id, row.trial_version)
            if ver is not None:
                active.append((row, ver))
            continue
        meta = row.trial_meta
        if isinstance(meta, Mapping) and isinstance(meta.get("refinement_brief"), Mapping):
            try:
                briefs.append(RefinementBriefOut.model_validate(meta["refinement_brief"]))
            except Exception:
                log_.warning("ignoring malformed refinement_brief on template %s", row.id)
        if row.live_version is not None and row.latest_version == row.live_version:
            continue
        if isinstance(meta, Mapping):
            raw_brief = meta.get("refinement_brief")
            brief_ver = cast("Mapping[str, Any]", raw_brief).get("version") if isinstance(raw_brief, Mapping) else None
            if meta.get("quarantined_version") == row.latest_version or brief_ver == row.latest_version:
                continue
        latest_ver = store.get_version(row.id, row.latest_version)
        if latest_ver is None:
            continue
        if not is_perfect_review(latest_ver.review_summary):
            continue
        if latest_ver.review_summary is None or latest_ver.review_summary.get("ok") is not True:
            continue
        rt = _runtime_for_spec(row, latest_ver)
        is_refinement = row.live_version is not None
        band = f"B{band_of_template(rt)}"
        reason = f"live_refinement:{band}" if is_refinement else f"unpublished:{band}"
        cand = TrialCandidate(
            template_id=row.id,
            version=latest_ver.version,
            band=band,
            is_live_refinement=is_refinement,
            skill_served=rt.pack_primary_skill in served,
            queue_reason=reason,
        )
        candidates.append((cand, row, latest_ver))

    candidates.sort(key=lambda item: trial_queue_key(item[0]))
    return active, candidates, briefs


def list_trial_queue(
    engine: Engine,
    *,
    max_active: int | None = None,
    max_per_band: int | None = None,
) -> TrialQueueOut:
    """Return active canary trials, ordered easiest-first queue, and recent anonymized quarantine briefs."""
    active_cap, band_cap = _resolved_caps(max_active, max_per_band)
    store = TemplateStore(engine, models.TEMPLATES)
    active_pairs, cand_tuples, briefs = _collect_queue_state(store)
    active_out = [
        ActiveTrialOut(
            id=row.id,
            title=_title_of(row, ver),
            band=band_label_of(row, ver),
            status=row.status,
            live_version=row.live_version,
            trial_version=ver.version,
            trial_meta=dict(row.trial_meta) if row.trial_meta is not None else {},
            review_provenance=review_provenance_of(ver.review_summary),
        )
        for row, ver in active_pairs
    ]
    active_out.sort(key=lambda a: (0 if a.live_version is not None else 1, a.band or "B999", a.id))
    queued_out = [
        QueuedTrialOut(
            id=cand.template_id,
            title=_title_of(row, ver),
            version=cand.version,
            band=str(cand.band) if cand.band is not None else None,
            is_live_refinement=cand.is_live_refinement,
            skill_served=cand.skill_served,
            queue_reason=cand.queue_reason,
            review_provenance=review_provenance_of(ver.review_summary),
        )
        for cand, row, ver in cand_tuples
    ]
    return TrialQueueOut(
        max_active=active_cap,
        max_per_band=band_cap,
        active=active_out,
        queued=queued_out,
        quarantined_briefs=briefs,
    )


def rotate_trial_slots(
    engine: Engine,
    *,
    max_active: int | None = None,
    max_per_band: int | None = None,
    db: Session | None = None,
) -> list[str]:
    """Claim open WIP-capped trial slots strictly easiest-first (`live` refinements before unpublished, `B0 -> B7`)."""
    active_cap, band_cap = _resolved_caps(max_active, max_per_band)
    store = TemplateStore(engine, models.TEMPLATES)
    active_pairs, cand_tuples, _ = _collect_queue_state(store)
    active_items = [ActiveTrial(template_id=row.id, band=band_label_of(row, ver)) for row, ver in active_pairs]
    selected = select_trial_slots(
        [item[0] for item in cand_tuples],
        active_items,
        max_active=active_cap,
        max_per_band=band_cap,
    )
    by_id = {row.id: (row, ver) for _, row, ver in cand_tuples}
    started: list[str] = []
    for cand in selected:
        row, ver = by_id[cand.template_id]
        rt = _runtime_for_spec(row, ver)
        tpl_band = band_of_template(rt)
        ahead = _is_ahead_of_band(db, engine, rt.pack_primary_skill, tpl_band)
        meta = initial_trial_meta(
            stage="ramp" if ahead else "calibration",
            perfect_review=ver.review_summary,
            prior_live_version=None,
            queue_reason=f"ahead_of_band:B{tpl_band}" if ahead else cand.queue_reason,
        )
        meta["ahead_of_band"] = ahead
        meta["samples"] = []
        try:
            store.start_trial(
                cand.template_id,
                cand.version,
                meta=meta,
                note=f"auto-started canary trial ({meta['queue_reason']})",
            )
            started.append(cand.template_id)
            log_.info(
                "canary trial started: template=%s version=%d stage=%s ahead_of_band=%s reason=%s",
                cand.template_id,
                cand.version,
                meta["stage"],
                ahead,
                meta["queue_reason"],
            )
        except ValueError:
            log_.info("skipping concurrent trial start for %s@%d", cand.template_id, cand.version)
    return started


def active_trial_snapshots(
    engine: Engine,
    *,
    max_active: int | None = None,
    max_per_band: int | None = None,
) -> list[TrialSlotSnapshot]:
    """Build deterministic session-start snapshots of active trials for `utility@63+` replay."""
    from flashtap.templates.seed import build_verification_context

    active_cap, band_cap = _resolved_caps(max_active, max_per_band)
    store = TemplateStore(engine, models.TEMPLATES)
    active_pairs, _, _ = _collect_queue_state(store)
    if active_cap <= 0 or not active_pairs:
        return []
    ctx_snaps = dict(build_verification_context(engine).snapshots)
    ordered = sorted(
        active_pairs,
        key=lambda pair: (
            0 if pair[0].live_version is not None else 1,
            band_of_template(_runtime_for_spec(pair[0], pair[1])),
            pair[0].id,
        ),
    )
    out: list[TrialSlotSnapshot] = []
    band_counts: dict[int, int] = {}
    for row, ver in ordered:
        if len(out) >= active_cap:
            break
        rt = _runtime_for_spec(row, ver)
        b = band_of_template(rt)
        if band_cap is not None and band_counts.get(b, 0) >= band_cap:
            continue
        meta = row.trial_meta or {}
        raw_stage = meta.get("stage", "calibration")
        stage: TrialStage = "ramp" if raw_stage == "ramp" else "calibration"
        ahead = bool(meta.get("ahead_of_band", False))
        out.append(
            TrialSlotSnapshot(
                template_id=row.id,
                version=ver.version,
                stage=stage,
                band=b,
                primary_skill=rt.pack_primary_skill,
                steps_count=max(1, rt.steps_count),
                step_choices=[s.choices for s in ver.spec.steps],
                ahead_of_band=ahead,
                is_live_refinement=row.live_version is not None,
                snapshots=ctx_snaps,
            )
        )
        band_counts[b] = band_counts.get(b, 0) + 1
    return out


def _sync_kindstatus_if_legacy(
    db: Session | None, template_id: str, status: Literal["live", "draft"], note: str
) -> None:
    if db is None or template_id not in _MODE_VALUES:
        return
    try:
        kindstatus.set_status(db, [Mode(template_id)], status, note)
    except Exception:
        db.rollback()
        log_.warning("could not sync kindstatus for %s -> %s", template_id, status)


def _apply_decision(
    engine: Engine,
    db: Session | None,
    row: StoredTemplate,
    version: int,
    meta: dict[str, Any],
    decision: TrialDecision,
    *,
    voice_store: voice.Store | None = None,
) -> TrialDecision:
    from flashtap.templates import api as templates_api

    store = TemplateStore(engine, models.TEMPLATES)
    run_id = meta.get("run_id") if isinstance(meta.get("run_id"), str) else None
    raw_stage = meta.get("stage", "calibration")
    stage: TrialStage = "ramp" if raw_stage == "ramp" else "calibration"
    samples = _sanitize_samples(meta.get("samples"))

    if decision.action == "continue":
        return decision
    if decision.action == "advance_to_ramp":
        next_meta = {**meta, "stage": "ramp", "samples": samples}
        try:
            store.update_trial_meta(row.id, next_meta, expected_version=version)
        except ValueError:
            return decision
        log_.info("canary trial advanced to ramp: template=%s version=%d reason=%s", row.id, version, decision.reason)
        return decision
    if decision.action == "promote":
        report = templates_api.verify_version(engine, row.id, version, mode="publish", voice_store=voice_store)
        if report is not None and report.ok:
            existing_ver = store.get_version(row.id, version)
            merged_summary = {
                **(existing_ver.review_summary if existing_ver is not None and existing_ver.review_summary else {}),
                **verification_summary(report),
            }
            try:
                store.promote_trial(
                    row.id,
                    review_summary=merged_summary,
                    expected_version=version,
                    expected_run_id=run_id,
                    note=f"auto-promoted after canary trial ({decision.reason or 'passed'})",
                )
            except ValueError:
                return decision
            _sync_kindstatus_if_legacy(db, row.id, "live", f"auto-promoted v{version}")
            log_.info("canary trial promoted: template=%s version=%d prior_live=%s", row.id, version, row.live_version)
            rotate_trial_slots(engine, db=db)
            return decision
        # Verification regressed between entering trial and graduating: pull back safely with anonymized brief.
        reason = "publish_verification_failed"
        brief = build_refinement_brief(row.id, version, stage, reason, samples)
        try:
            store.quarantine_trial(
                row.id,
                reason=reason,
                meta={"samples": samples, "refinement_brief": brief, "quarantined_version": version},
                expected_version=version,
                expected_run_id=run_id,
                note=f"auto-quarantined ({reason})",
            )
        except ValueError:
            return decision
        log_.warning("canary trial quarantined (publish verify failed): template=%s version=%d", row.id, version)
        rotate_trial_slots(engine, db=db)
        return TrialDecision(action="quarantine", stage=stage, reason=reason)

    # action == "quarantine"
    reason = decision.reason or "tripwire"
    brief = build_refinement_brief(row.id, version, stage, reason, samples)
    try:
        store.quarantine_trial(
            row.id,
            reason=reason,
            meta={"samples": samples, "refinement_brief": brief, "quarantined_version": version},
            expected_version=version,
            expected_run_id=run_id,
            note=f"auto-quarantined ({reason})",
        )
    except ValueError:
        return decision
    log_.warning("canary trial quarantined: template=%s version=%d stage=%s reason=%s", row.id, version, stage, reason)
    rotate_trial_slots(engine, db=db)
    return decision


def observe_trial_attempt(
    db: Session,
    engine: Engine,
    attempt: Attempt,
    decision: Decision | None,
    *,
    voice_store: voice.Store | None = None,
    config: TrialConfig | None = None,
) -> TrialDecision | None:
    """Fold one recorded `Attempt.trial=True` row into `trial_meta`, then promote/quarantine/rotate as needed."""
    if not attempt.trial:
        return None
    tid = split_candidate_key(attempt.mode)[0]
    store = TemplateStore(engine, models.TEMPLATES)
    row = store.get_template(tid)
    if row is None or row.trial_version != attempt.version:
        return None
    ver = store.get_version(tid, attempt.version)
    if ver is None:
        return None
    meta = dict(row.trial_meta) if row.trial_meta is not None else initial_trial_meta(stage="calibration")
    raw_stage = meta.get("stage", "calibration")
    stage: TrialStage = "ramp" if raw_stage == "ramp" else "calibration"
    ahead = bool(meta.get("ahead_of_band", False))

    # Compute learner mastery & expected accuracy strictly from prior non-trial evidence.
    catalog = load_runtime_templates(engine, include_drafts=True)
    expanded = expand_candidates(catalog)
    g = engine_model.graph_for_skills({s for t in expanded for s in t.pack_skills})
    presented_at = models.utc(attempt.presented_at)
    prior_events = [
        e
        for e in learner_store.events(db, attempt.learner_id)
        if not e.trial and (e.presented_at, e.event_id) < (presented_at, attempt.event_id)
    ]
    told = told_as_of(learner_store.told(db, attempt.learner_id), presented_at)
    k = engine_model.fold(prior_events, g, told=told, step_counts=step_counts_of(expanded))
    rt = _runtime_for_spec(row, ver)
    primary_skill = decision.skill if decision is not None and decision.skill else rt.pack_primary_skill
    p_primary = k.p(primary_skill) if primary_skill else 0.2
    skill_ids = [s["skill"] for s in attempt.skills if isinstance(s.get("skill"), str)]
    expected_p = k.p_right(skill_ids or ([primary_skill] if primary_skill else []), attempt.options)

    if stage == "calibration":
        if attempt.first_correct:
            meta["t1_pass"] = int(meta.get("t1_pass", 0)) + 1
        else:
            meta["t1_miss"] = int(meta.get("t1_miss", 0)) + 1
    else:
        meta["t2_seen"] = int(meta.get("t2_seen", 0)) + 1
        if attempt.first_correct:
            meta["t2_right"] = int(meta.get("t2_right", 0)) + 1
        meta["t2_expected_right"] = round(float(meta.get("t2_expected_right", 0.0)) + expected_p, 6)
        if (attempt.level or 0) > 0 and p_primary < DEFAULT_NOVICE_MASTERY_THRESHOLD:
            meta["novice_hard_seen"] = int(meta.get("novice_hard_seen", 0)) + 1
            if attempt.first_correct:
                meta["novice_hard_right"] = int(meta.get("novice_hard_right", 0)) + 1
            chance = (1.0 / attempt.options) if attempt.options > 0 else DEFAULT_NOVICE_CHANCE_RATE
            prev_chance = float(meta.get("novice_chance_rate", chance))
            meta["novice_chance_rate"] = round(max(prev_chance, chance), 6)

    if attempt.outcome == "left":
        meta["left_count"] = int(meta.get("left_count", 0)) + 1

    samples = _sanitize_samples(meta.get("samples"))
    samples.append(_sample_from_attempt(tid, attempt, stage))
    meta["samples"] = samples[-MAX_BRIEF_SAMPLES:]

    try:
        updated = store.update_trial_meta(tid, meta, expected_version=attempt.version)
    except ValueError:
        return None
    persisted_meta = dict(updated.trial_meta or meta)
    verdict = evaluate_trial_progress(persisted_meta, config=config, ahead_of_band=ahead)
    return _apply_decision(engine, db, updated, attempt.version, persisted_meta, verdict, voice_store=voice_store)


def observe_trial_rating(
    db: Session,
    engine: Engine,
    attempt: Attempt,
    rating: Rating,
    *,
    config: TrialConfig | None = None,
) -> TrialDecision | None:
    """Fold a learner face rating on a trial round into `trial_meta` (sad ratings trip auto-quarantine)."""
    if not attempt.trial or rating.scale != "enjoyment" or rating.value != -1:
        return None
    tid = split_candidate_key(attempt.mode)[0]
    store = TemplateStore(engine, models.TEMPLATES)
    row = store.get_template(tid)
    if row is None or row.trial_version != attempt.version:
        return None
    meta = dict(row.trial_meta) if row.trial_meta is not None else initial_trial_meta(stage="calibration")
    raw_stage = meta.get("stage", "calibration")
    stage: TrialStage = "ramp" if raw_stage == "ramp" else "calibration"
    ahead = bool(meta.get("ahead_of_band", False))

    meta["sad_count"] = int(meta.get("sad_count", 0)) + 1
    samples = _sanitize_samples(meta.get("samples"))
    samples.append(_sample_from_attempt(tid, attempt, stage, rating=-1))
    meta["samples"] = samples[-MAX_BRIEF_SAMPLES:]

    try:
        updated = store.update_trial_meta(tid, meta, expected_version=attempt.version)
    except ValueError:
        return None
    persisted_meta = dict(updated.trial_meta or meta)
    verdict = evaluate_trial_progress(persisted_meta, config=config, ahead_of_band=ahead)
    return _apply_decision(engine, db, updated, attempt.version, persisted_meta, verdict)


def record_trial_runtime_error(
    engine: Engine,
    template_id: str,
    *,
    version: int,
    reason: str,
    db: Session | None = None,
    config: TrialConfig | None = None,
) -> TrialDecision | None:
    """Increment `runtime_errors` for an active trial revision and auto-quarantine immediately."""
    store = TemplateStore(engine, models.TEMPLATES)
    row = store.get_template(template_id)
    if row is None or row.trial_version != version:
        return None
    meta = dict(row.trial_meta) if row.trial_meta is not None else initial_trial_meta(stage="calibration")
    meta["runtime_errors"] = int(meta.get("runtime_errors", 0)) + 1
    meta["last_runtime_error"] = reason[:200]
    try:
        updated = store.update_trial_meta(template_id, meta, expected_version=version)
    except ValueError:
        return None
    persisted_meta = dict(updated.trial_meta or meta)
    verdict = evaluate_trial_progress(
        persisted_meta,
        config=config,
        ahead_of_band=bool(persisted_meta.get("ahead_of_band", False)),
    )
    return _apply_decision(engine, db, updated, version, persisted_meta, verdict)


__all__ = [
    "DEFAULT_NOVICE_MASTERY_THRESHOLD",
    "DEFAULT_T1_EXPOSURE",
    "DEFAULT_T1_MASTERY_THRESHOLD",
    "DEFAULT_T2_EXPOSURE",
    "DEFAULT_TRIAL_MAX_ACTIVE",
    "DEFAULT_TRIAL_MAX_PER_BAND",
    "ActiveTrialOut",
    "AnonymizedTrialSample",
    "QueuedTrialOut",
    "RefinementBriefOut",
    "ReviewProvenance",
    "TrialQueueOut",
    "active_trial_snapshots",
    "band_label_of",
    "build_refinement_brief",
    "list_trial_queue",
    "observe_trial_attempt",
    "observe_trial_rating",
    "record_trial_runtime_error",
    "review_provenance_of",
    "rotate_trial_slots",
]
