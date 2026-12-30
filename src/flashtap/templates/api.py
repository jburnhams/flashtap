"""Thin Flashtap API wrapper over `strata_python.templates.api` for `/api/v1/templates`.

Reuses shared DTOs, `verification_summary`, `TemplateConflictError`, and `TemplateService` from `strata_python`,
adding Flashtap's `sync_legacy` `kindstatus` sync, `status` endpoint, and `TemplateRoundOut` shape.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from strata_python.games import engine as games
from strata_python.maths.spoken_answer import SpokenAnswerParams, strata_models_hear
from strata_python.templates import RoundTemplate, VerificationIssue, VerificationReport, verify_template
from strata_python.templates.api import (
    SAVE_RETRY_ATTEMPTS,
    CapabilitiesOut,
    PublishOut,
    SaveVersionIn,
    SaveVersionOut,
    StartTrialIn,
    TemplateConflictError,
    TemplateDetail,
    TemplateService,
    TemplateSummary,
    TemplateVersionOut,
    VerifyIn,
    VerifyVersionIn,
    verification_summary,
)
from strata_python.templates.api import (
    PromoteTrialIn as SharedPromoteTrialIn,
)
from strata_python.templates.api import (
    PublishIn as SharedPublishIn,
)
from strata_python.templates.api import (
    QuarantineTrialIn as SharedQuarantineTrialIn,
)
from strata_python.templates.api import (
    RollbackLiveIn as SharedRollbackLiveIn,
)
from strata_python.templates.model import TemplateStatus, VerifyMode
from strata_python.templates.store import StoredTemplate, TemplateStore

from flashtap import kindstatus, verdicts, voice
from flashtap.learners import models
from flashtap.mechanics import Mode
from flashtap.templates import wanted
from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import (
    RETIRED_GENERATORS,
    TemplateCheckIn,
    TemplateCheckOut,
    TemplateRoundOut,
    build_template_round,
    built_round_to_api,
    check_template_response,
    resolve_template_spec,
    retired,
    split_candidate_key,
)
from flashtap.templates.seed import DEFAULT_INPUT_SOURCES, build_verification_context
from flashtap.templates.unused_params import WARNING as UNUSED_WARNING
from flashtap.templates.unused_params import unused_params

if TYPE_CHECKING:
    from flashtap.templates.trials import TrialQueueOut

_MODE_VALUES = frozenset(m.value for m in Mode)


class PublishIn(SharedPublishIn):
    sync_legacy: bool = False
    verdict_reason: verdicts.Reason = ""  # why a strata-agent draft needed the edit being published


class PromoteTrialIn(SharedPromoteTrialIn):
    verdict_reason: verdicts.Reason = ""


class QuarantineTrialIn(SharedQuarantineTrialIn):
    verdict_reason: verdicts.Reason = ""


class RollbackLiveIn(SharedRollbackLiveIn):
    verdict_reason: verdicts.Reason = ""


class StatusIn(BaseModel):
    status: Literal["draft", "retired"]
    note: str = ""
    sync_legacy: bool = False
    verdict_reason: verdicts.Reason = ""


def _service(engine: Engine, *, voice_store: voice.Store | None = None) -> TemplateService:
    store = TemplateStore(engine, models.TEMPLATES)
    return TemplateService(
        store,
        default_registry(),
        lambda mode: build_verification_context(engine, voice_store=voice_store if mode == "publish" else None),
        input_sources=DEFAULT_INPUT_SOURCES,
    )


def _summary(row: StoredTemplate) -> TemplateSummary:
    return TemplateSummary(
        id=row.id,
        status=row.status,
        live_version=row.live_version,
        latest_version=row.latest_version,
        note=row.note,
        updated_at=row.updated_at,
        trial_version=row.trial_version,
        trial_meta=dict(row.trial_meta) if row.trial_meta is not None else None,
    )


def capabilities(engine: Engine) -> CapabilitiesOut:
    """What a template may be built from: retired generators are left out, so no author is offered one."""
    out = _service(engine).capabilities()
    out.generators = [g for g in out.generators if str(g.get("ref", "")).split("@")[0] not in RETIRED_GENERATORS]
    return out


def picture_names(engine: Engine) -> list[str]:
    """Every picture a template may name, as the verifier knows them."""
    return sorted(build_verification_context(engine).etch_assets or ())


def list_templates(engine: Engine, *, status: TemplateStatus | None = None) -> list[TemplateSummary]:
    return _service(engine).list_templates(status=status)


def live_ids(engine: Engine) -> list[str] | None:
    """Return live template IDs when `round_templates` is populated, else None (deferring to legacy `kindstatus`)."""
    return _service(engine).live_ids()


def list_versions(engine: Engine, template_id: str) -> list[TemplateVersionOut] | None:
    return _service(engine).list_versions(template_id)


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
    # The catalogue leaves retired templates out, but a kind's page asks for a stored one by id.
    base_id, _skill = split_candidate_key(template_id)
    if retired(resolve_template_spec(engine, base_id, version, include_draft=include_draft)[0]):
        raise ValueError(f"{base_id}: Flashtap plays no round that needs exact timing, drawing or speaking")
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
    verdict, extra = check_template_response(
        engine,
        template_id,
        version=body.version,
        level=body.level,
        choices=body.choices,
        seed=body.seed,
        response=body.response,
        include_draft=include_draft,
        attempt=body.attempt,
    )
    return TemplateCheckOut(correct=verdict.correct, score=verdict.score, reason=verdict.reason, **extra)


class TemplatePlayIn(BaseModel):
    """One step of a `game_engine` round: the round (as for a check), what has happened so far, and what to do next."""

    version: int | None = Field(default=None, ge=1)
    level: int | None = Field(default=None, ge=0)
    choices: int | None = None
    seed: int
    events: list[dict[str, Any]] = Field(max_length=5000)
    action: dict[str, Any]


class TemplatePlayOut(BaseModel):
    view: dict[str, Any]


def play_step(engine: Engine, template_id: str, body: TemplatePlayIn) -> TemplatePlayOut:
    """The next view of a game: the log is replayed from the round's seed, so nothing is kept here and a log that the
    rules would not produce is refused."""
    built = build_template_round(
        engine,
        template_id,
        version=body.version,
        level=body.level,
        choices=body.choices,
        seed=body.seed,
        include_draft=True,
    )
    if built.spec.generator.ref != "strata.maths.game_engine":
        raise ValueError(f"template {template_id} is not a game")
    params = games.GameParams.model_validate(built.built.key["params"])
    return TemplatePlayOut(view=games.play(params, body.events, body.action).view())


# A take is at most the board's ten seconds: under 1 MB of 16-bit mono at 48 kHz, with room to spare.
MAX_TAKE_BYTES = 3_000_000


class TemplateHeardOut(BaseModel):
    """What a take said; `text` is null when it could not be transcribed, so the board asks a grown-up instead."""

    text: str | None = None
    confidence: float = 0.0


def hear_take(
    engine: Engine,
    template_id: str,
    wav: bytes,
    *,
    version: int | None,
    level: int | None,
    seed: int,
) -> TemplateHeardOut:
    """Transcribe one take for a spoken round through strata-models. Nothing is kept here.

    Refused for a round with no turn to be heard, so the route cannot be used as a general transcriber."""
    if not wav or len(wav) > MAX_TAKE_BYTES:
        raise ValueError("a take is a short WAV recording")
    built = build_template_round(engine, template_id, version=version, level=level, seed=seed, include_draft=True)
    if built.spec.generator.ref != "strata.maths.spoken_answer":
        raise ValueError(f"template {template_id} does not take a spoken answer")
    params = SpokenAnswerParams.model_validate(built.built.key["params"])
    if params.capture == "adult" or all(t.private or t.rubric.input != "speech" for t in params.turns):
        raise ValueError("no turn of this round is transcribed")
    heard = strata_models_hear("flashtap")(wav)
    return TemplateHeardOut() if heard is None else TemplateHeardOut(text=heard.text, confidence=heard.confidence)


def get_template(engine: Engine, template_id: str) -> TemplateDetail | None:
    return _service(engine).get_template(template_id)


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
    ctx = wanted.with_stand_ins(spec, ctx, stand_in=mode != "publish")
    with use_overlay_pool(stories=ov_stories, lessons=ov_lessons):
        report = verify_template(
            wanted.for_verifier(spec),
            default_registry(),
            ctx,
            mode=mode,
            seeds=seeds,
            overlays=(*ov_stories, *ov_lessons),
        )
        unused = unused_params(wanted.for_verifier(spec), ctx)
    return _with_undescribed(report, spec, unused)


def _with_undescribed(
    report: VerificationReport, spec: dict[str, Any], unused: Sequence[VerificationIssue] = ()
) -> VerificationReport:
    if advice := [*unused, *(i for i in (only_adds_tiles(spec), answer_in_question(spec)) if i)]:
        report = report.model_copy(update={"issues": [*report.issues, *advice]})
    if undescribed := wanted.underspecified(spec):
        return report.model_copy(update={"ok": False, "issues": [*report.issues, *undescribed]})
    return report


CLIMB_WARNING = "STEPS_ONLY_ADD_TILES"
ANSWER_WARNING = "ANSWER_IN_QUESTION"
# Advice to the author: not a fault that holds a kind back from a trial.
ADVICE = (CLIMB_WARNING, ANSWER_WARNING, UNUSED_WARNING)


def summary_of(report: VerificationReport) -> dict[str, Any]:
    """`verification_summary` with advice left out of the warning count, which a clean review needs at zero."""
    summary = verification_summary(report)
    summary["warnings"] -= sum(1 for i in report.issues if i.code in ADVICE)
    return summary


def answer_in_question(spec: dict[str, Any]) -> VerificationIssue | None:
    """A warning for an `authored_choice` question that holds its answer and none of the other tiles. `say` replaces
    only what is spoken, so the question is printed all the same."""
    generator: Any = spec.get("generator")
    if not isinstance(generator, dict) or not str(cast("dict[str, Any]", generator).get("ref", "")).startswith(
        "flashtap.authored_choice@"
    ):
        return None
    base: Any = cast("dict[str, Any]", generator).get("params") or {}
    steps: Any = spec.get("steps") or []
    if not isinstance(base, dict) or not isinstance(steps, list):
        return None  # the schema check says what is wrong
    for step in cast("list[Any]", steps) or [{}]:
        over: Any = cast("dict[str, Any]", step).get("params") or {} if isinstance(step, dict) else {}
        if not isinstance(over, dict):
            return None
        params: dict[str, Any] = {**cast("dict[str, Any]", base), **cast("dict[str, Any]", over)}
        pool: Any = params.pop("one_of", None) or [{}]
        if not isinstance(pool, list):
            return None
        for entry in cast("list[Any]", pool):
            p: dict[str, Any] = {**params, **cast("dict[str, Any]", entry)} if isinstance(entry, dict) else params
            text = f"{p.get('question', '')} {p.get('say', '')}"

            def said(tile: object, text: str = text) -> bool:
                return re.search(rf"(?<!\w){re.escape(str(tile))}(?!\w)", text, re.IGNORECASE) is not None

            answer = str(p.get("answer", ""))
            others: Any = p.get("others") or []
            if answer and isinstance(others, list) and said(answer) and not any(map(said, cast("list[Any]", others))):
                return VerificationIssue(
                    code=ANSWER_WARNING,
                    severity="warning",
                    stage="distribution",
                    path="/generator/params",
                    message=f"The answer {answer!r} is in the question, so it can be picked by matching.",
                    hint="Reword `question`: `say` changes only what is spoken, and `question` is still printed.",
                )
    return None


def only_adds_tiles(spec: dict[str, Any]) -> VerificationIssue | None:
    """A warning for a kind whose steps differ in nothing but how many tiles there are: rounds reviews find such a
    ladder no harder at the top, since the learner is asked the same thing with the same help."""
    steps: Any = spec.get("steps")
    if not isinstance(steps, list) or not all(isinstance(s, dict) for s in cast("list[Any]", steps)):
        return None  # the schema check says what is wrong
    steps = cast("list[dict[str, Any]]", steps)
    asked = {json.dumps([s.get("params"), s.get("aids"), s.get("traps")], sort_keys=True) for s in steps}
    if len({s.get("choices") for s in steps}) < 2 or len(asked) > 1:
        return None
    return VerificationIssue(
        code=CLIMB_WARNING,
        severity="warning",
        stage="distribution",
        path="/steps",
        message="The steps differ only in how many tiles there are, so the top step is hardly harder.",
        hint="At upper steps ask with closer wrong answers or a wider range (the generator's params), or take a help "
        "away (`aids`).",
    )


def save_version(
    engine: Engine,
    template_id: str,
    body: SaveVersionIn,
) -> tuple[SaveVersionOut | None, VerificationReport]:
    """Verify `body.spec` in `draft` mode (with overlays) and persist a new immutable revision when `report.ok`."""
    report = verify_spec(engine, body.spec, mode="draft", seeds=body.seeds)
    if not report.ok:
        return None, report
    spec = RoundTemplate.model_validate(body.spec)
    if spec.id != template_id:
        raise ValueError(f"spec id {spec.id!r} does not match path template id {template_id!r}")
    if retired(spec):
        raise ValueError(f"{template_id}: Flashtap plays no round that needs exact timing, drawing or speaking")
    from sqlalchemy.exc import IntegrityError

    store = TemplateStore(engine, models.TEMPLATES)
    last_err: IntegrityError | None = None
    for _ in range(SAVE_RETRY_ATTEMPTS):
        try:
            stored = store.save_version(
                spec,
                author=body.author,
                author_run_id=body.author_run_id,
                review_summary=summary_of(report),
                note=body.note,
            )
            ver_out = TemplateVersionOut(
                template_id=stored.template_id,
                version=stored.version,
                content_hash=stored.content_hash,
                author=stored.author,
                author_run_id=stored.author_run_id,
                review_summary=stored.review_summary,
                spec=stored.spec.model_dump(mode="json"),
                created_at=stored.created_at,
            )
            return SaveVersionOut(version=ver_out, report=report), report
        except IntegrityError as exc:
            last_err = exc
    raise TemplateConflictError(f"concurrent version conflict for template {template_id}") from last_err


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
    spec = stored.spec.model_dump(mode="json")
    ctx = wanted.with_stand_ins(spec, ctx, stand_in=mode != "publish")
    with use_overlay_pool(stories=ov_stories, lessons=ov_lessons):
        report = verify_template(
            wanted.for_verifier(spec),
            default_registry(),
            ctx,
            mode=mode,
            seeds=seeds,
            overlays=(*ov_stories, *ov_lessons),
        )
        unused = unused_params(wanted.for_verifier(spec), ctx)
    return _with_undescribed(report, spec, unused)


def _restore_template_row(engine: Engine, prior: StoredTemplate, promoted: StoredTemplate) -> None:
    """Best-effort rollback of `round_templates` when a paired `kindstatus` write fails.

    Conditional on `promoted`'s exact `(status, live_version, trial_version, updated_at)` so a failed rollback never
    overwrites an intervening status change (for example another operator taking the kind back to draft).
    """
    import json

    with engine.begin() as conn:
        conn.execute(
            update(models.TEMPLATES.templates)
            .where(
                models.TEMPLATES.templates.c.id == prior.id,
                models.TEMPLATES.templates.c.status == promoted.status,
                models.TEMPLATES.templates.c.live_version == promoted.live_version,
                models.TEMPLATES.templates.c.trial_version == promoted.trial_version,
                models.TEMPLATES.templates.c.updated_at == promoted.updated_at,
            )
            .values(
                status=prior.status,
                live_version=prior.live_version,
                trial_version=prior.trial_version,
                trial_meta=json.dumps(prior.trial_meta) if prior.trial_meta is not None else None,
                note=prior.note,
                updated_at=prior.updated_at,
            )
        )


def sync_legacy_status(
    engine: Engine,
    db: Session,
    prior: StoredTemplate,
    promoted: StoredTemplate,
    target_mode: Mode,
    legacy_status: Literal["live", "draft"],
    note: str,
) -> None:
    try:
        kindstatus.set_status(db, [target_mode], legacy_status, note)
    except Exception:
        db.rollback()
        _restore_template_row(engine, prior, promoted)
        raise


def _refuse_retired(engine: Engine, template_id: str, version: int) -> None:
    """A stored version from before the rule may not be published or put on trial."""
    row = TemplateStore(engine, models.TEMPLATES).get_version(template_id, version)
    if row is not None and retired(row.spec):
        raise ValueError(f"{template_id}: Flashtap plays no round that needs exact timing, drawing or speaking")


def publish_version(
    engine: Engine,
    template_id: str,
    body: PublishIn,
    *,
    voice_store: voice.Store | None = None,
    db: Session | None = None,
) -> tuple[PublishOut | None, VerificationReport | None]:
    """Verify `body.version` in `publish` mode before promoting it to live.

    Reads `prior` after verification (right before `store.publish`) and guards rollback against intervening writes so
    a failed paired `kindstatus` write never undoes a concurrent withdrawal. `round_template_versions.review_summary`
    retains the draft summary recorded when the version was saved (per `TemplateStore.publish`); the publish-mode
    verification report is returned in `PublishOut.report`.
    """
    _refuse_retired(engine, template_id, body.version)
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
        review_summary=summary_of(report),
        note=body.note,
    )
    if body.sync_legacy and db is not None and template_id in _MODE_VALUES:
        sync_legacy_status(engine, db, prior, updated, Mode(template_id), "live", body.note)
    return PublishOut(template=_summary(updated), report=report), report


def set_template_status(
    engine: Engine,
    template_id: str,
    body: StatusIn,
    *,
    db: Session | None = None,
    seen: StoredTemplate | None = None,
) -> TemplateSummary | None:
    """`seen` is the row the caller will say something about: if another decision moved it since, nothing is changed."""
    store = TemplateStore(engine, models.TEMPLATES)
    prior = store.get_template(template_id)
    if prior is None:
        return None
    if seen is not None and version_in_question(seen) != version_in_question(prior):
        raise ValueError(f"Template {template_id!r} changed while this was being decided; look again.")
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
        sync_legacy_status(engine, db, prior, updated, sync_mode, "draft", body.note)
    return _summary(updated)


def judged_use(
    engine: Engine, template_id: str, version: int, reason: verdicts.Reason, note: str | None
) -> verdicts.Judged | None:
    """What making `version` live says of the strata-agent draft it is or was edited from."""
    versions = TemplateStore(engine, models.TEMPLATES).list_versions(template_id)
    text = next((verdicts.spec_text(v.spec.model_dump(mode="json")) for v in versions if v.version == version), "")
    return verdicts.used(versions, version, reason=reason, note=note or "", text=text)


def judged_withdrawal(
    engine: Engine, prior: StoredTemplate | None, version: int | None, reason: verdicts.Reason, note: str | None
) -> verdicts.Judged | None:
    """What taking `version` away from learners says of it. `prior` is the row as it stood before."""
    if prior is None:
        return None
    versions = TemplateStore(engine, models.TEMPLATES).list_versions(prior.id)
    return verdicts.turned_down(versions, version, reason=reason, note=note or "")


def stored_template(engine: Engine, template_id: str) -> StoredTemplate | None:
    return TemplateStore(engine, models.TEMPLATES).get_template(template_id)


def version_in_question(row: StoredTemplate) -> int:
    """The version a change of status is about: what learners are given, else what is on trial, else the draft."""
    if row.status == "live" and row.live_version is not None:
        return row.live_version
    return row.trial_version if row.trial_version is not None else row.latest_version


def trial_queue(engine: Engine) -> TrialQueueOut:
    from flashtap.templates import trials

    return trials.list_trial_queue(engine)


def rotate_trials(engine: Engine, *, db: Session | None = None) -> TrialQueueOut:
    from flashtap.templates import trials

    trials.rotate_trial_slots(engine, db=db)
    return trials.list_trial_queue(engine)


def start_trial(
    engine: Engine,
    template_id: str,
    body: StartTrialIn,
) -> TemplateSummary | None:
    """Explicit operator start; intentionally allows overriding automatic WIP caps enforced by `rotate_trial_slots`."""
    store = TemplateStore(engine, models.TEMPLATES)
    if store.get_template(template_id) is None:
        return None
    from flashtap.templates import trials

    _refuse_retired(engine, template_id, body.version)
    if trials.teaches_a_new_skill(engine, template_id, body.version):
        body = body.model_copy(update={"meta": {**(body.meta or {}), "stage": "ramp"}})
    return _service(engine).start_trial(template_id, body)


def promote_trial(
    engine: Engine,
    template_id: str,
    body: PromoteTrialIn,
    *,
    voice_store: voice.Store | None = None,
    db: Session | None = None,
    sync_legacy: bool = True,
) -> tuple[PublishOut | None, VerificationReport | None]:
    from flashtap.templates import trials

    store = TemplateStore(engine, models.TEMPLATES)
    prior = store.get_template(template_id)
    if prior is None or prior.trial_version is None:
        return None, None
    target_version = body.expected_version if body.expected_version is not None else prior.trial_version
    if target_version != prior.trial_version:
        raise ValueError(f"Expected trial version {target_version}, found {prior.trial_version}.")
    raw_run = (prior.trial_meta or {}).get("run_id")
    captured_run_id = body.expected_run_id or (raw_run if isinstance(raw_run, str) else None)
    report = verify_version(
        engine,
        template_id,
        target_version,
        mode="publish",
        seeds=body.seeds,
        voice_store=voice_store,
    )
    if report is None:
        return None, None
    if not report.ok:
        return None, report
    existing_ver = store.get_version(template_id, target_version)
    merged_summary = {
        **(existing_ver.review_summary if existing_ver is not None and existing_ver.review_summary else {}),
        **summary_of(report),
    }
    updated = store.promote_trial(
        template_id,
        review_summary=merged_summary,
        expected_version=target_version,
        expected_run_id=captured_run_id,
        note=body.note,
    )
    if sync_legacy and db is not None and template_id in _MODE_VALUES:
        sync_legacy_status(engine, db, prior, updated, Mode(template_id), "live", body.note or "")
    trials.rotate_trial_slots(engine, db=db)
    return PublishOut(template=_summary(updated), report=report), report


def quarantine_trial(
    engine: Engine,
    template_id: str,
    body: QuarantineTrialIn,
    *,
    db: Session | None = None,
) -> TemplateSummary | None:
    from flashtap.templates import trials

    store = TemplateStore(engine, models.TEMPLATES)
    prior = store.get_template(template_id)
    if prior is None or prior.trial_version is None:
        return None
    meta = dict(body.meta) if body.meta is not None else {}
    existing_meta = prior.trial_meta or {}
    meta.pop("samples", None)
    meta.pop("refinement_brief", None)
    meta.setdefault("quarantined_version", prior.trial_version)
    raw_stage = existing_meta.get("stage", "calibration")
    stage = "ramp" if raw_stage == "ramp" else "calibration"
    raw_samples = existing_meta.get("samples")
    samples: list[dict[str, Any]] = (
        [
            dict(cast("Mapping[str, Any]", item))
            for item in cast("list[object]", raw_samples)
            if isinstance(item, Mapping)
        ]
        if isinstance(raw_samples, list)
        else []
    )
    meta["refinement_brief"] = trials.build_refinement_brief(
        template_id, prior.trial_version, stage, body.reason, samples
    )
    raw_run = existing_meta.get("run_id")
    captured_run_id = body.expected_run_id or (raw_run if isinstance(raw_run, str) else None)
    captured_version = body.expected_version if body.expected_version is not None else prior.trial_version
    updated = store.quarantine_trial(
        template_id,
        reason=body.reason,
        meta=meta,
        expected_version=captured_version,
        expected_run_id=captured_run_id,
        note=body.note,
    )
    trials.rotate_trial_slots(engine, db=db)
    return _summary(updated)


def rollback_live(
    engine: Engine,
    template_id: str,
    body: RollbackLiveIn,
    *,
    voice_store: voice.Store | None = None,
    db: Session | None = None,
    sync_legacy: bool = True,
) -> tuple[PublishOut | None, VerificationReport | None]:
    store = TemplateStore(engine, models.TEMPLATES)
    prior = store.get_template(template_id)
    if prior is None:
        return None, None
    target_version = body.version
    if target_version is None:
        raw_prior = (prior.trial_meta or {}).get("prior_live_version")
        if isinstance(raw_prior, int) and not isinstance(raw_prior, bool) and raw_prior >= 1:
            target_version = raw_prior
    if target_version is None:
        raise ValueError(f"Template {template_id} has no prior_live_version recorded for rollback.")
    report = verify_version(
        engine,
        template_id,
        target_version,
        mode="publish",
        seeds=body.seeds,
        voice_store=voice_store,
    )
    if report is None:
        return None, None
    if not report.ok:
        return None, report
    captured_live = body.expected_live_version if body.expected_live_version is not None else prior.live_version
    updated = store.rollback_live(
        template_id,
        version=target_version,
        expected_live_version=captured_live,
        note=body.note,
    )
    if sync_legacy and db is not None and template_id in _MODE_VALUES:
        sync_legacy_status(engine, db, prior, updated, Mode(template_id), "live", body.note or "")
    return PublishOut(template=_summary(updated), report=report), report


__all__ = [
    "CapabilitiesOut",
    "PromoteTrialIn",
    "PublishIn",
    "PublishOut",
    "QuarantineTrialIn",
    "RollbackLiveIn",
    "SaveVersionIn",
    "SaveVersionOut",
    "StartTrialIn",
    "StatusIn",
    "TemplateCheckIn",
    "TemplateCheckOut",
    "TemplateConflictError",
    "TemplateDetail",
    "TemplatePlayIn",
    "TemplatePlayOut",
    "TemplateRoundOut",
    "TemplateService",
    "TemplateStatus",
    "TemplateSummary",
    "TemplateVersionOut",
    "VerificationReport",
    "VerifyIn",
    "VerifyMode",
    "VerifyVersionIn",
    "capabilities",
    "check_response",
    "get_template",
    "judged_use",
    "judged_withdrawal",
    "list_templates",
    "list_versions",
    "live_ids",
    "play_step",
    "promote_trial",
    "publish_version",
    "quarantine_trial",
    "rollback_live",
    "rotate_trials",
    "save_version",
    "set_template_status",
    "start_trial",
    "stored_template",
    "template_round",
    "trial_queue",
    "verification_summary",
    "verify_spec",
    "verify_version",
    "version_in_question",
]
