"""Runtime DB-backed template loading, candidate keying, round generation, and server-side checking.

Bridges `strata_python.templates` storage (`round_templates` / `round_template_versions`) to the adaptive engine
(`utility@62+`), HTTP routes (`/api/v1/templates/{id}/round` and `/check`), review-kit generation, and attempt judging.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from typing import Any, Literal, cast

from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltRound,
    RoundTemplate,
    Step,
    VerificationContext,
    strip_answer,
)
from strata_python.templates.model import TemplateStatus
from strata_python.templates.store import StoredVersion, TemplateStore

from flashtap import rounds, voice
from flashtap.learners import models
from flashtap.mechanics import PLACE, SEED_LIMIT, QRole, SkillRole
from flashtap.templates.registry import default_registry
from flashtap.templates.seed import (
    NATIVE_BUILDERS,
    _apply_engine_defaults,  # pyright: ignore[reportPrivateUsage]
    build_verification_context,
    pack_skill,
)

KEY_SEP = ":"


def candidate_key(template_id: str, target_skill: str | None = None, *, dynamic: bool = False) -> str:
    """Return the engine candidate and stair key for `(template_id, target_skill)`.

    Collapses to `template_id` when `dynamic` is False or no `target_skill` is supplied (`round-templates.md` §6).
    """
    if dynamic and target_skill:
        return f"{template_id}{KEY_SEP}{target_skill}"
    return template_id


def split_candidate_key(key: str) -> tuple[str, str | None]:
    """Split a candidate key into `(template_id, target_skill)`."""
    if KEY_SEP in key:
        tid, skill = key.split(KEY_SEP, 1)
        return tid, skill
    return key, None


_MODE_VALUES_RT = frozenset(m.value for m in rounds.Mode)
_PLACE_VALUES_RT = frozenset(m.value for m in PLACE)
_NO_GUESS_SCORING = frozenset({"arrangement_match", "verifier_check", "capture_only", "rubric"})


@dataclass(frozen=True, slots=True)
class RuntimeTemplate:
    """Metadata view of a DB-backed `RoundTemplate` revision used by `utility@62+` and runtime serving."""

    id: str
    version: int
    status: TemplateStatus
    spec: RoundTemplate
    content_hash: str
    snapshots: dict[str, str]
    target_skill: str | None = None
    key: str = ""
    primary_skill: str = ""
    pack_primary_skill: str = ""
    skills: tuple[str, ...] = ()
    pack_skills: tuple[str, ...] = ()
    roles: tuple[tuple[str, str], ...] = ()
    pack_roles: tuple[tuple[str, str], ...] = ()
    transfer_for: tuple[str, ...] = ()
    pack_transfer_for: tuple[str, ...] = ()
    wait_on_skills: tuple[str, ...] = ()
    pack_wait_on_skills: tuple[str, ...] = ()
    steps_count: int = 0
    _legacy_mode: rounds.Mode | None = None

    def __post_init__(self) -> None:
        curr = self.spec.curriculum
        spec_links = curr.skills
        if self.target_skill is not None:
            primary = self.target_skill
            rest_skills = tuple(s.skill for s in spec_links if s.skill != self.target_skill)
            skills = (primary, *rest_skills)
            rest_roles = tuple((s.skill, s.role) for s in spec_links if s.skill != self.target_skill)
            roles: tuple[tuple[str, str], ...] = ((primary, "primary"), *rest_roles)
        elif spec_links:
            primary = next((link.skill for link in spec_links if link.role == "primary"), spec_links[0].skill)
            skills = tuple(s.skill for s in spec_links)
            roles = tuple((s.skill, s.role) for s in spec_links)
        else:
            primary = ""
            skills = ()
            roles = ()
        key = candidate_key(self.id, self.target_skill, dynamic=curr.dynamic_skills)
        legacy = rounds.Mode(self.id) if self.target_skill is None and self.id in _MODE_VALUES_RT else None
        object.__setattr__(self, "key", key)
        object.__setattr__(self, "primary_skill", primary)
        object.__setattr__(self, "pack_primary_skill", pack_skill(primary) if primary else "")
        object.__setattr__(self, "skills", skills)
        object.__setattr__(self, "pack_skills", tuple(pack_skill(s) for s in skills))
        object.__setattr__(self, "roles", roles)
        object.__setattr__(self, "pack_roles", tuple((pack_skill(s), r) for s, r in roles))
        transfer_for = (
            (primary,) if self.spec.role == "transfer" and curr.dynamic_skills and primary else curr.transfer_for
        )
        object.__setattr__(self, "transfer_for", transfer_for)
        object.__setattr__(self, "pack_transfer_for", tuple(pack_skill(s) for s in transfer_for))
        waits = self.spec.scheduling.wait_on_skills
        object.__setattr__(self, "wait_on_skills", waits)
        object.__setattr__(self, "pack_wait_on_skills", tuple(pack_skill(s) for s in waits))
        object.__setattr__(self, "steps_count", len(self.spec.steps))
        object.__setattr__(self, "_legacy_mode", legacy)

    @property
    def role(self) -> Literal["practice", "transfer", "placement", "diagnostic"]:
        return self.spec.role

    @property
    def title(self) -> str:
        return self.spec.title

    @property
    def description(self) -> str:
        return self.spec.description

    @property
    def icon_picture(self) -> str:
        return self.spec.icon.picture

    @property
    def area(self) -> str:
        return self.spec.area

    @property
    def band_override(self) -> str | None:
        return self.spec.scheduling.band_override

    @property
    def requires_audio_clips(self) -> bool:
        return self.spec.scheduling.requires_audio_clips

    @property
    def dynamic_skills(self) -> bool:
        return self.spec.curriculum.dynamic_skills

    @property
    def interaction(self) -> str:
        return self.spec.mechanics.interaction

    @property
    def scoring(self) -> str:
        return self.spec.mechanics.scoring

    @property
    def option_renderer(self) -> str | None:
        return self.spec.mechanics.option_renderer

    def step_choices(self, level: int | None, fallback: int) -> int:
        if level is not None and 0 <= level < self.steps_count:
            ch = self.spec.steps[level].choices
            if ch is not None:
                return ch
        return fallback

    def step_label(self, level: int | None) -> str:
        if level is not None and 0 <= level < self.steps_count:
            return self.spec.steps[level].label
        return ""

    def options_for_guess(self, choices: int, level: int | None = None) -> int:
        """Return effective option count for BKT guess probability (`0` for arrangement/verifier checks)."""
        from flashtap.engine.model import SHAPE

        if self._legacy_mode is not None and self._legacy_mode in SHAPE:
            return SHAPE[self._legacy_mode].options(choices, level)
        if self.scoring in _NO_GUESS_SCORING or self.interaction in _PLACE_VALUES_RT:
            return 0
        return self.step_choices(level, choices)


def _snapshots_of(stored: StoredVersion, fallback: Mapping[str, str]) -> dict[str, str]:
    summary = stored.review_summary
    if isinstance(summary, Mapping):
        raw = summary.get("snapshots")
        if isinstance(raw, Mapping):
            return {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw).items()}
    return dict(fallback)


def has_db_templates(engine: Engine) -> bool:
    """Return True when `round_templates` holds at least one row (making the DB catalog authoritative)."""
    store = TemplateStore(engine, models.TEMPLATES)
    return bool(store.list_templates())


def templates_from_specs(
    specs: Sequence[RoundTemplate],
    *,
    status: TemplateStatus = "live",
    version: int = 1,
    snapshots: Mapping[str, str] | None = None,
) -> dict[str, RuntimeTemplate]:
    """Build a `RuntimeTemplate` dict from validated `RoundTemplate` specs (for tests or unseeded fallback)."""
    from strata_python.templates import content_hash as template_hash

    snap = dict(snapshots or {})
    out: dict[str, RuntimeTemplate] = {}
    for spec in specs:
        out[spec.id] = RuntimeTemplate(
            id=spec.id,
            version=version,
            status=status,
            spec=spec,
            content_hash=template_hash(spec),
            snapshots=dict(snap),
        )
    return dict(sorted(out.items()))


@cache
def fallback_runtime_templates() -> dict[str, RuntimeTemplate]:
    """Cached in-memory catalog of all native templates (262 + 22 story + 4 reusable lesson), used when DB is empty."""
    from flashtap.templates.families import LESSON_BUILDERS

    ctx = build_verification_context()
    specs: list[RoundTemplate] = [
        _apply_engine_defaults(mode, builder(mode))
        for mode in rounds.PLAYABLE
        if (builder := NATIVE_BUILDERS.get(mode)) is not None
    ]
    out = templates_from_specs(specs, status="live", snapshots=ctx.snapshots)
    # Dynamic overlay-backed lesson templates stay `draft` in the unseeded fallback (matching `template-overlays.md`)
    # so legacy Mode-keyed runners (`simulate`, `compare`, `utility@62` fallback) only offer Mode-addressable rounds.
    lesson_specs = [builder() for _, builder in sorted(LESSON_BUILDERS.items())]
    out.update(templates_from_specs(lesson_specs, status="draft", snapshots=ctx.snapshots))
    return dict(sorted(out.items()))


def load_runtime_templates(
    engine: Engine | None,
    *,
    include_drafts: bool = True,
    include_retired: bool = False,
) -> dict[str, RuntimeTemplate]:
    """Load DB templates from `round_templates` (`live_version` for live rows, `latest_version` otherwise).

    When `engine` is None or `round_templates` has zero rows, falls back to `fallback_runtime_templates()` so fresh
    installs and unit tests without seeded DB rows keep running. Once any row exists in `round_templates`, the DB is
    strictly authoritative and drafts are never auto-promoted.
    """
    if engine is None:
        return fallback_runtime_templates()
    store = TemplateStore(engine, models.TEMPLATES)
    rows = store.list_templates()
    if not rows:
        return fallback_runtime_templates()
    ctx_snaps = build_verification_context(engine).snapshots
    out: dict[str, RuntimeTemplate] = {}
    for row in sorted(rows, key=lambda r: r.id):
        if row.status == "retired" and not include_retired:
            continue
        if row.status == "live" and row.live_version is not None:
            ver_num = row.live_version
        elif include_drafts:
            ver_num = row.latest_version
        else:
            continue
        stored = store.get_version(row.id, ver_num)
        if stored is None:
            continue
        out[row.id] = RuntimeTemplate(
            id=row.id,
            version=stored.version,
            status=row.status,
            spec=stored.spec,
            content_hash=stored.content_hash,
            snapshots=_snapshots_of(stored, ctx_snaps),
        )
    return out


def expand_candidates(
    catalog: Mapping[str, RuntimeTemplate],
    *,
    overlays: Sequence[Any] | None = None,
) -> list[RuntimeTemplate]:
    """Expand dynamic-skill templates into one `RuntimeTemplate` per `(template_id, target_skill)` candidate."""
    from strata_python.templates.overlay import bind_overlay, check_overlay_eligibility, extract_overlay_binding

    from flashtap.templates.overlays import load_pack_overlays

    out: list[RuntimeTemplate] = []
    for tpl in catalog.values():
        if tpl.dynamic_skills and len(tpl.spec.curriculum.skills) > 1:
            for link in tpl.spec.curriculum.skills:
                out.append(
                    RuntimeTemplate(
                        id=tpl.id,
                        version=tpl.version,
                        status=tpl.status,
                        spec=tpl.spec,
                        content_hash=tpl.content_hash,
                        snapshots=tpl.snapshots,
                        target_skill=link.skill,
                    )
                )
        elif tpl.dynamic_skills and extract_overlay_binding(tpl.spec) is not None:
            pool = tuple(overlays) if overlays is not None else (*load_pack_overlays()[0], *load_pack_overlays()[1])
            seen_skills: list[str] = []
            for ov in pool:
                if check_overlay_eligibility(tpl.spec, ov).eligible:
                    bound = bind_overlay(tpl.spec, ov)
                    if bound.target_skill and bound.target_skill not in seen_skills:
                        seen_skills.append(bound.target_skill)
            for skill in sorted(seen_skills):
                out.append(
                    RuntimeTemplate(
                        id=tpl.id,
                        version=tpl.version,
                        status=tpl.status,
                        spec=tpl.spec,
                        content_hash=tpl.content_hash,
                        snapshots=tpl.snapshots,
                        target_skill=skill,
                    )
                )
        else:
            out.append(tpl)
    return out


@dataclass(frozen=True)
class BuiltTemplateRound:
    """One round generated from a `RoundTemplate` revision and pinned snapshot context."""

    template_id: str
    template_version: int
    content_hash: str
    spec: RoundTemplate
    built: BuiltRound
    level: int | None
    choices: int
    seed: int
    snapshots: dict[str, str]
    target_skill: str | None = None


class TemplateOptionOut(BaseModel):
    id: str
    label: str
    word: str
    picture: str | None = None
    correct: bool
    feedback: str = ""
    distractor: str | None = None
    reveal: str | None = None
    caption: str = ""
    clock: dict[str, Any] | None = None
    fraction: dict[str, Any] | None = None
    drawing: dict[str, Any] | None = None


class TemplatePieceOut(BaseModel):
    id: str
    label: str
    word: str
    picture: str | None = None
    caption: str = ""
    drawing: dict[str, Any] | None = None


class TemplatePlaceOut(BaseModel):
    id: str
    label: str
    word: str
    picture: str | None = None
    takes: list[str]
    holds: int = 1


class TemplateRoundOut(BaseModel):
    """Learner-facing round built directly from a DB-backed `RoundTemplate` (no `Mode` enum required)."""

    template_id: str
    template_version: int
    candidate_key: str = ""
    content_hash: str
    snapshots: dict[str, str]
    seed: int
    level: int | None
    choices: int
    scoring: str
    interaction: str
    option_renderer: str | None = None
    skills: list[SkillRole]
    prompt: str
    say: str
    lead: list[str] = Field(default_factory=list)
    hear: str = ""
    pictures: list[str] = Field(default_factory=list)
    options: list[TemplateOptionOut] = Field(default_factory=list[TemplateOptionOut])
    answer: str | None = None
    pieces: list[TemplatePieceOut] = Field(default_factory=list[TemplatePieceOut])
    places: list[TemplatePlaceOut] = Field(default_factory=list[TemplatePlaceOut])
    done_feedback: str = ""
    stimulus: dict[str, Any] = Field(default_factory=dict)
    read_aloud: bool = False
    say_on_hover: bool = False
    tries: int | None = None


class TemplateCheckIn(BaseModel):
    version: int | None = Field(default=None, ge=1)
    level: int | None = Field(default=None, ge=0)
    choices: int | None = Field(default=None, ge=rounds.MIN_CHOICES, le=rounds.MAX_CHOICES)
    seed: int = Field(ge=0, lt=SEED_LIMIT)
    response: dict[str, Any]


class TemplateCheckOut(BaseModel):
    correct: bool
    score: float
    reason: str | None = None


def resolve_template_spec(
    engine: Engine | None,
    template_id: str,
    version: int | None = None,
    *,
    include_draft: bool = True,
) -> tuple[RoundTemplate, int, str, TemplateStatus, dict[str, str]]:
    """Resolve `(spec, version, content_hash, status, snapshots)` from the DB store (or fallback catalog)."""
    if engine is not None:
        store = TemplateStore(engine, models.TEMPLATES)
        row = store.get_template(template_id)
        if row is not None:
            if row.status == "retired" and not include_draft:
                raise KeyError(f"Template {template_id!r} is retired.")
            target = (
                version
                if version is not None
                else (row.live_version if row.status == "live" and row.live_version is not None else row.latest_version)
            )
            if not include_draft and row.status != "live" and version is None:
                raise KeyError(f"Template {template_id!r} has no live version.")
            stored = store.get_version(template_id, target)
            if stored is None:
                raise KeyError(f"No version {target} for template {template_id!r}.")
            ctx_snaps = build_verification_context(engine).snapshots
            return stored.spec, stored.version, stored.content_hash, row.status, _snapshots_of(stored, ctx_snaps)
        if store.list_templates():
            raise KeyError(f"Unknown template {template_id!r}.")
    fallback = fallback_runtime_templates().get(template_id)
    if fallback is not None and (version is None or version == fallback.version):
        return fallback.spec, fallback.version, fallback.content_hash, fallback.status, dict(fallback.snapshots)
    raise KeyError(f"Unknown template {template_id!r}.")


def _effective_step(spec: RoundTemplate, level: int | None, choices: int | None) -> tuple[Step, int]:
    if level is not None:
        if not 0 <= level < len(spec.steps):
            raise ValueError(f"Step {level} is out of range for {spec.id} (0..{len(spec.steps) - 1}).")
        step = spec.steps[level]
        effective_choices = step.choices or rounds.MIN_CHOICES
        if step.choices != effective_choices:
            step = step.model_copy(update={"choices": effective_choices})
        return step, effective_choices
    base = spec.steps[0]
    effective_choices = choices or base.choices or rounds.MIN_CHOICES
    if base.choices != effective_choices:
        return base.model_copy(update={"choices": effective_choices}), effective_choices
    return base, effective_choices


def build_template_round(
    engine: Engine | None,
    template_id: str,
    *,
    version: int | None = None,
    level: int | None = None,
    choices: int | None = None,
    seed: int | None = None,
    include_draft: bool = True,
    spec_override: RoundTemplate | None = None,
    voice_store: voice.Store | None = None,
    target_skill: str | None = None,
    snapshot_hashes: Mapping[str, str] | None = None,
) -> BuiltTemplateRound:
    """Build one round deterministically from a DB template (or `spec_override`) and pinned snapshot context."""
    from strata_python.templates import content_hash as template_hash

    from flashtap.templates.families.overlays import use_overlay_pool
    from flashtap.templates.overlays import OVERLAY_SOURCE_LESSON, OVERLAY_SOURCE_STORY, load_db_overlays

    if level is not None and choices is not None:
        raise ValueError("A step of difficulty sets the number of choices: send level or choices, not both.")
    base_id, split_skill = split_candidate_key(template_id)
    effective_skill = target_skill if target_skill is not None else split_skill
    if spec_override is not None:
        spec = spec_override
        ver = version or 1
        digest = template_hash(spec)
        ctx: VerificationContext = build_verification_context(
            engine, voice_store=voice_store, snapshot_hashes=snapshot_hashes
        )
    else:
        spec, ver, digest, _status, resolved_snaps = resolve_template_spec(
            engine, base_id, version, include_draft=include_draft
        )
        ctx = build_verification_context(
            engine, voice_store=voice_store, snapshot_hashes=snapshot_hashes or resolved_snaps
        )
    step, eff_choices = _effective_step(spec, level, choices)
    chosen_seed = random.SystemRandom().randrange(SEED_LIMIT) if seed is None else seed
    reg = default_registry()
    gen = reg.get(spec.generator.ref, spec.generator.version)
    merged_params = {**spec.generator.params, **step.params}
    if level is None and choices is not None and "choices" in gen.ParamsModel.model_fields:
        merged_params["choices"] = choices
    if effective_skill is not None and "target_skill" in gen.ParamsModel.model_fields:
        merged_params["target_skill"] = effective_skill
    params = gen.ParamsModel.model_validate(merged_params)
    data = gen.DataModel.model_validate(spec.generator.data)
    if spec.generator.ref in ("flashtap.story_overlay", "flashtap.lesson_overlay"):
        ov_stories = (
            load_db_overlays(engine, overlay_kind="story", snapshot_hash=ctx.snapshots.get(OVERLAY_SOURCE_STORY))
            if spec.generator.ref == "flashtap.story_overlay"
            else None
        )
        ov_lessons = (
            load_db_overlays(
                engine, overlay_kind="spoken_lesson", snapshot_hash=ctx.snapshots.get(OVERLAY_SOURCE_LESSON)
            )
            if spec.generator.ref == "flashtap.lesson_overlay"
            else None
        )
        with use_overlay_pool(stories=ov_stories, lessons=ov_lessons):
            built = gen.generate(ctx, params, data, spec.wording, step, random.Random(chosen_seed))
    else:
        built = gen.generate(ctx, params, data, spec.wording, step, random.Random(chosen_seed))
    return BuiltTemplateRound(
        template_id=spec.id,
        template_version=ver,
        content_hash=digest,
        spec=spec,
        built=built,
        level=level,
        choices=eff_choices,
        seed=chosen_seed,
        snapshots=dict(ctx.snapshots),
        target_skill=effective_skill,
    )


def check_template_response(
    engine: Engine | None,
    template_id: str,
    *,
    version: int | None = None,
    level: int | None = None,
    choices: int | None = None,
    seed: int,
    response: Mapping[str, Any],
    include_draft: bool = True,
) -> Verdict:
    """Rebuild a template round deterministically and judge `response` via its `Generator.check`."""
    built_round = build_template_round(
        engine,
        template_id,
        version=version,
        level=level,
        choices=choices,
        seed=seed,
        include_draft=include_draft,
    )
    gen = default_registry().get(built_round.spec.generator.ref, built_round.spec.generator.version)
    return gen.check(built_round.built.key, response)


def blind_built_round(built: BuiltRound) -> dict[str, Any]:
    """Return a blind learner-facing view with all answer keys and nested `mixer.mixes` stripped."""
    data = strip_answer(built)
    stim = data.get("stimulus")
    if isinstance(stim, dict):
        stim_copy = dict(cast("dict[str, Any]", stim))
        mixer = stim_copy.get("mixer")
        if isinstance(mixer, dict):
            stim_copy["mixer"] = {k: v for k, v in cast("dict[str, Any]", mixer).items() if k != "mixes"}
        stim_copy.pop("round", None)
        data["stimulus"] = stim_copy
    return data


def built_round_to_key(b: BuiltTemplateRound) -> dict[str, Any]:
    """Return the review-kit key payload for a `BuiltTemplateRound`."""
    built = b.built
    if b.spec.mechanics.scoring == "option_match":
        return {
            "kind": "choose",
            "scoring": b.spec.mechanics.scoring,
            "answer": built.answer,
            "options": [
                {
                    "id": o.id,
                    "correct": o.correct,
                    "feedback": o.feedback,
                    "distractor": o.distractor or "",
                    "reveal": o.reveal or "",
                }
                for o in built.options
            ],
            "done_feedback": built.done_feedback,
        }
    if b.spec.mechanics.scoring == "arrangement_match":
        return {
            "kind": "place",
            "scoring": b.spec.mechanics.scoring,
            "places": [{"id": p.id, "word": p.word, "takes": list(p.takes), "holds": p.holds} for p in built.places],
            "done_feedback": built.done_feedback,
        }
    return {
        "kind": b.spec.mechanics.scoring,
        "scoring": b.spec.mechanics.scoring,
        "answer": built.answer,
        "key": dict(built.key),
        "done_feedback": built.done_feedback,
    }


def built_round_to_api(b: BuiltTemplateRound, *, tries: int | None = None) -> TemplateRoundOut:
    """Convert a `BuiltTemplateRound` into its typed HTTP response (`TemplateRoundOut`)."""
    built = b.built
    step = b.spec.steps[b.level] if b.level is not None and 0 <= b.level < len(b.spec.steps) else b.spec.steps[0]
    if b.target_skill is not None and b.spec.curriculum.dynamic_skills:
        rest = [
            SkillRole(skill=link.skill, role=QRole.SECONDARY if link.role == "primary" else QRole(link.role))
            for link in b.spec.curriculum.skills
            if link.skill != b.target_skill
        ]
        skills = [SkillRole(skill=b.target_skill, role=QRole.PRIMARY), *rest]
    else:
        skills = [SkillRole(skill=link.skill, role=QRole(link.role)) for link in b.spec.curriculum.skills]
    stim = dict(built.stimulus)
    mixer = stim.get("mixer")
    if isinstance(mixer, dict):
        # Never leak mixer answer map before checking; frontend checks via `/check`.
        stim["mixer"] = {k: v for k, v in cast("dict[str, Any]", mixer).items() if k != "mixes"}
    # Strip any nested `round` dump if present in a stored stimulus payload.
    stim.pop("round", None)
    opt_captions: Mapping[str, str] = (
        cast("Mapping[str, str]", stim.get("option_captions", {}))
        if isinstance(stim.get("option_captions"), Mapping)
        else {}
    )
    opt_clocks: Mapping[str, dict[str, Any]] = (
        cast("Mapping[str, dict[str, Any]]", stim.get("option_clocks", {}))
        if isinstance(stim.get("option_clocks"), Mapping)
        else {}
    )
    opt_fractions: Mapping[str, dict[str, Any]] = (
        cast("Mapping[str, dict[str, Any]]", stim.get("option_fractions", {}))
        if isinstance(stim.get("option_fractions"), Mapping)
        else {}
    )
    opt_drawings: Mapping[str, dict[str, Any]] = (
        cast("Mapping[str, dict[str, Any]]", stim.get("option_drawings", {}))
        if isinstance(stim.get("option_drawings"), Mapping)
        else {}
    )
    piece_captions: Mapping[str, str] = (
        cast("Mapping[str, str]", stim.get("piece_captions", {}))
        if isinstance(stim.get("piece_captions"), Mapping)
        else {}
    )
    piece_drawings: Mapping[str, dict[str, Any]] = (
        cast("Mapping[str, dict[str, Any]]", stim.get("piece_drawings", {}))
        if isinstance(stim.get("piece_drawings"), Mapping)
        else {}
    )
    return TemplateRoundOut(
        template_id=b.template_id,
        template_version=b.template_version,
        candidate_key=candidate_key(b.template_id, b.target_skill, dynamic=b.spec.curriculum.dynamic_skills),
        content_hash=b.content_hash,
        snapshots=dict(b.snapshots),
        seed=b.seed,
        level=b.level,
        choices=b.choices,
        scoring=b.spec.mechanics.scoring,
        interaction=b.spec.mechanics.interaction,
        option_renderer=b.spec.mechanics.option_renderer,
        skills=skills,
        prompt=built.prompt,
        say=built.say,
        lead=list(built.lead),
        hear=built.hear,
        pictures=list(built.pictures),
        options=[
            TemplateOptionOut(
                id=o.id,
                label=o.label,
                word=o.word,
                picture=o.picture,
                correct=o.correct,
                feedback=o.feedback,
                distractor=o.distractor,
                reveal=o.reveal,
                caption=opt_captions.get(o.id, ""),
                clock=opt_clocks.get(o.id),
                fraction=opt_fractions.get(o.id),
                drawing=opt_drawings.get(o.id),
            )
            for o in built.options
        ],
        answer=built.answer,
        pieces=[
            TemplatePieceOut(
                id=pc.id,
                label=pc.label,
                word=pc.word,
                picture=pc.picture,
                caption=piece_captions.get(pc.id, ""),
                drawing=piece_drawings.get(pc.id),
            )
            for pc in built.pieces
        ],
        places=[
            TemplatePlaceOut(
                id=pl.id,
                label=pl.label,
                word=pl.word,
                picture=pl.picture,
                takes=list(pl.takes),
                holds=pl.holds if pl.holds is not None else len(pl.takes),
            )
            for pl in built.places
        ],
        done_feedback=built.done_feedback,
        stimulus=stim,
        read_aloud=step.aids.read_aloud,
        say_on_hover=step.aids.say_on_hover,
        tries=tries,
    )
