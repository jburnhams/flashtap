"""Runtime DB-backed template loading, candidate keying, round generation, and server-side checking.

Thin Flashtap adapter over `strata_python.templates.runtime`, keeping Flashtap's pack-skill aliases, BKT guess-count
helper, overlay-aware candidate expansion and round building, `candidate_key` / `SkillRole` HTTP response shape, and
typed `BuiltOption.clock` serialization.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, cast
from weakref import WeakKeyDictionary

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltRound,
    RoundTemplate,
    VerificationContext,
)
from strata_python.templates import (
    content_hash as template_hash,
)
from strata_python.templates import runtime as shared_runtime
from strata_python.templates.model import TemplateStatus
from strata_python.templates.runtime import (
    KEY_SEP,
    TemplateOptionOut,
    TemplatePieceOut,
    TemplatePlaceOut,
    blind_built_round,
    built_round_to_key,
    candidate_key,
    split_candidate_key,
    validate_round_bounds,
)
from strata_python.templates.runtime import (
    BuiltTemplateRound as SharedBuiltTemplateRound,
)
from strata_python.templates.runtime import (
    RuntimeTemplate as SharedRuntimeTemplate,
)
from strata_python.templates.runtime import (
    TemplateCheckOut as SharedTemplateCheckOut,
)
from strata_python.templates.store import TemplateStore

from flashtap import artwork, rounds, voice
from flashtap.learners import models
from flashtap.mechanics import PLACE, SEED_LIMIT, Heading, QRole, SkillRole
from flashtap.templates import nudges, wanted
from flashtap.templates.feedback import board_feedback
from flashtap.templates.helpers import catalogue_prefix_map, restore_display_prefixes, restore_icon_prefix
from flashtap.templates.quiet import QUIET_TILES, READ_TILES, names_said, tiles_of
from flashtap.templates.registry import default_registry
from flashtap.templates.seed import (
    build_verification_context,
    pack_skill,
)

_MODE_VALUES_RT = frozenset(m.value for m in rounds.Mode)
_PLACE_VALUES_RT = frozenset(m.value for m in PLACE)
_NO_GUESS_SCORING = frozenset({"arrangement_match", "verifier_check", "capture_only", "rubric"})


@dataclass(frozen=True, slots=True)
class RuntimeTemplate(SharedRuntimeTemplate):
    """Flashtap metadata view of a DB-backed `RoundTemplate` revision used by `utility@62+` and runtime serving."""

    trial_version: int | None = None
    trial_meta: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        SharedRuntimeTemplate.__post_init__(self)
        curr = self.spec.curriculum
        if self.spec.role == "transfer" and curr.dynamic_skills and self.primary_skill:
            object.__setattr__(self, "transfer_for", (self.primary_skill,))

    @property
    def pack_primary_skill(self) -> str:
        return pack_skill(self.primary_skill) if self.primary_skill else ""

    @property
    def pack_skills(self) -> tuple[str, ...]:
        return tuple(pack_skill(s) for s in self.skills)

    @property
    def pack_roles(self) -> tuple[tuple[str, str], ...]:
        return tuple((pack_skill(s), r) for s, r in self.roles)

    @property
    def pack_transfer_for(self) -> tuple[str, ...]:
        return tuple(pack_skill(s) for s in self.transfer_for)

    @property
    def pack_wait_on_skills(self) -> tuple[str, ...]:
        return tuple(pack_skill(s) for s in self.wait_on_skills)

    @property
    def _legacy_mode(self) -> rounds.Mode | None:
        return rounds.Mode(self.id) if self.target_skill is None and self.id in _MODE_VALUES_RT else None

    def options_for_guess(self, choices: int, level: int | None = None) -> int:
        """Return effective option count for BKT guess probability (`0` for arrangement/verifier checks)."""
        from flashtap.engine.model import SHAPE

        legacy = self._legacy_mode
        # A step a revised version added is none of the built-in kind's: the template's own tiles are counted.
        known = legacy is not None and (level is None or level < len(rounds.TEMPLATES[legacy].levels))
        if legacy is not None and known and legacy in SHAPE:
            return SHAPE[legacy].options(choices, level)
        if self.scoring in _NO_GUESS_SCORING or self.interaction in _PLACE_VALUES_RT:
            return 0
        return self.step_choices(level, choices)


def _to_flashtap_runtime(
    tpl: SharedRuntimeTemplate,
    *,
    trial_version: int | None = None,
    trial_meta: dict[str, Any] | None = None,
) -> RuntimeTemplate:
    return RuntimeTemplate(
        id=tpl.id,
        version=tpl.version,
        status=tpl.status,
        spec=tpl.spec,
        content_hash=tpl.content_hash,
        snapshots=dict(tpl.snapshots),
        target_skill=tpl.target_skill,
        trial_version=trial_version,
        trial_meta=dict(trial_meta) if trial_meta is not None else None,
    )


def has_db_templates(engine: Engine) -> bool:
    """Return True when `round_templates` holds at least one row (making the DB catalog authoritative)."""
    return shared_runtime.has_db_templates(TemplateStore(engine, models.TEMPLATES))


def templates_from_specs(
    specs: Sequence[RoundTemplate],
    *,
    status: TemplateStatus = "live",
    version: int = 1,
    snapshots: Mapping[str, str] | None = None,
) -> dict[str, RuntimeTemplate]:
    """Build a `RuntimeTemplate` dict from validated `RoundTemplate` specs (for tests or unseeded fallback)."""
    raw = shared_runtime.templates_from_specs(specs, status=status, version=version, snapshots=snapshots)
    return {k: _to_flashtap_runtime(v) for k, v in raw.items()}


# Flashtap shows knowledge by tapping, placing, picking and typing (the owner, 2026-12-29): no round rests on exact
# timing, a steady hand or speaking; drawing, cutting and ruler work belong to other apps. Typing is fine while nothing
# times it. A template on one of these generators, or asking for pen input, is left out of the catalogue (never chosen,
# trialled or served) and cannot be saved anew. The exported specs are in learning-research `nonflashtap-rounds/`.
RETIRED_GENERATORS = frozenset(
    {
        "flashtap.beat_tap",
        "strata.maths.draw_cut",
        "strata.maths.mirror_fold",
        "strata.maths.ruler",
        "strata.maths.spoken_answer",
    }
)


# The pen canvas and the rubric marker hold both kinds of round, so they are judged by what a template asks of them:
# these canvas tasks are taps and simple placing; every other one (trace, shade, shapes, portion, copy...) draws.
# `containers` and `clusters` count stamped counters or dots, and a tap makes one.
_TAPPED_TASKS = frozenset({"clusters", "colour", "containers", "join", "linesum", "place", "select"})
_BY_HAND_OR_VOICE = frozenset({"pen", "drawing", "speech"})


def _mappings(value: object) -> Iterator[Mapping[str, object]]:
    if isinstance(value, Mapping):
        items = cast("Mapping[str, object]", value)
        yield items
        for v in items.values():
            yield from _mappings(v)
    elif isinstance(value, list | tuple):
        for v in cast("list[object]", value):
            yield from _mappings(v)


def _variants(spec: RoundTemplate) -> Iterator[Mapping[str, object]]:
    """The params a round can really be built from: each step over the base, and each pool entry over that."""
    for over in [step.params for step in spec.steps] or [{}]:
        params: dict[str, object] = {**spec.generator.params, **over}
        pool = params.pop("one_of", None)
        if isinstance(pool, list | tuple) and pool:
            # An empty entry is valid and takes every default, so it is a variant like any other.
            for entry in cast("list[object]", pool):
                # A draft's entry that is no object is judged as asking for anything, so it fails closed.
                yield {**params, **cast("Mapping[str, object]", entry)} if isinstance(entry, Mapping) else {}
        else:
            yield params


def _draws_on_the_canvas(params: Mapping[str, object]) -> bool:
    """Whether a pen canvas round built from `params` can ask for more than a tap or a placing."""
    authored = params.get("authored")
    if not isinstance(authored, Mapping):
        # A generated round: "any" (the default) includes tracing.
        return params.get("task", "any") not in _TAPPED_TASKS
    tasks = cast("Mapping[str, object]", authored).get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return True
    for task in cast("list[object]", tasks):
        if not isinstance(task, Mapping):
            return True
        asked = cast("Mapping[str, object]", task)
        if asked.get("type") not in _TAPPED_TASKS:
            return True
        # A tap picks a thing only under the "any" mark: a ring, tick, cross or underline has to be drawn.
        if asked.get("type") == "select" and (asked.get("mark", "any") != "any" or asked.get("marks")):
            return True
        # `axis` asks which way each drawn stick lies.
        if asked.get("type") == "place" and asked.get("axis"):
            return True
    return False


def retired(spec: RoundTemplate) -> bool:
    """Whether `spec` asks for timing, drawing or speaking, which Flashtap no longer plays."""
    if spec.generator.ref in RETIRED_GENERATORS:
        return True
    asked: list[object] = [spec.generator.params, spec.generator.data, *(step.params for step in spec.steps)]
    # A draft's params are not yet checked, so `input` may hold anything.
    if any(isinstance(how := m.get("input"), str) and how in _BY_HAND_OR_VOICE for m in _mappings(asked)):
        return True
    return spec.generator.ref == "strata.maths.pen_canvas" and any(map(_draws_on_the_canvas, _variants(spec)))


# The last catalog built for each engine and pair of flags, with what it was built from. Building it reads and
# validates one row per template (0.6 s for 350), and every decision asks for it.
_LOADED: WeakKeyDictionary[Engine, dict[tuple[bool, bool], tuple[object, dict[str, RuntimeTemplate]]]] = (
    WeakKeyDictionary()
)


def _catalog_state(engine: Engine) -> tuple[object, ...]:
    """Everything the catalog depends on, short of the specs themselves, in two queries."""
    t, v = models.TEMPLATES.templates, models.TEMPLATES.versions
    with engine.connect() as c:
        templates = c.execute(select(t).order_by(t.c.id)).all()
        versions = c.execute(
            select(v.c.template_id, v.c.version, v.c.content_hash, v.c.created_at, v.c.review_summary).order_by(
                v.c.template_id, v.c.version
            )
        ).all()
    return (tuple(map(tuple, templates)), tuple(map(tuple, versions)))


def load_runtime_templates(
    engine: Engine | None,
    *,
    include_drafts: bool = True,
    include_retired: bool = False,
) -> dict[str, RuntimeTemplate]:
    """Load DB templates strictly from `round_templates` (`live_version` for live rows, `latest_version` otherwise).

    Returns `{}` when `engine` is None or `round_templates` has zero rows (no in-code template fallback).
    """
    if engine is None:
        return {}
    store = TemplateStore(engine, models.TEMPLATES)
    if not store.list_templates():
        return {}
    ctx_snaps = build_verification_context(engine).snapshots
    # Read before the rows and specs, so a change that lands while they load is seen by the next call.
    state = (_catalog_state(engine), tuple(sorted(ctx_snaps.items())))
    rows = store.list_templates()
    cached = _LOADED.setdefault(engine, {}).get((include_drafts, include_retired))
    if cached is not None and cached[0] == state:
        return dict(cached[1])
    meta_by_id = {r.id: (r.trial_version, r.trial_meta) for r in rows}
    raw = shared_runtime.load_runtime_templates(
        store,
        snapshots=ctx_snaps,
        fallback=None,
        include_drafts=include_drafts,
        include_retired=include_retired,
    )
    out = {
        k: _to_flashtap_runtime(
            v,
            trial_version=meta_by_id.get(v.id, (None, None))[0],
            trial_meta=meta_by_id.get(v.id, (None, None))[1],
        )
        for k, v in raw.items()
        if not retired(v.spec)
    }
    _LOADED[engine][(include_drafts, include_retired)] = (state, out)
    return dict(out)


def expand_candidates(
    catalog: Mapping[str, RuntimeTemplate],
    *,
    overlays: Sequence[Any] | None = None,
) -> list[RuntimeTemplate]:
    """Expand dynamic-skill templates into one `RuntimeTemplate` per `(template_id, target_skill)` candidate."""
    from strata_python.templates.overlay import bind_overlay, check_overlay_eligibility, extract_overlay_binding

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
                        snapshots=dict(tpl.snapshots),
                        target_skill=link.skill,
                        trial_version=tpl.trial_version,
                        trial_meta=dict(tpl.trial_meta) if tpl.trial_meta is not None else None,
                    )
                )
        elif tpl.dynamic_skills and (binding := extract_overlay_binding(tpl.spec)) is not None:
            if overlays is not None:
                pool: tuple[Any, ...] = tuple(overlays)
            else:
                from flashtap.templates.families import overlays as ov_fam

                if binding.overlay_kind == "story":
                    pool = ov_fam._active_story_cache().overlays  # pyright: ignore[reportPrivateUsage]
                elif binding.overlay_kind == "spoken_lesson":
                    pool = ov_fam._active_lesson_cache().overlays  # pyright: ignore[reportPrivateUsage]
                else:
                    pool = ()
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
                        snapshots=dict(tpl.snapshots),
                        target_skill=skill,
                        trial_version=tpl.trial_version,
                        trial_meta=dict(tpl.trial_meta) if tpl.trial_meta is not None else None,
                    )
                )
        else:
            out.append(tpl)
    return out


@dataclass(frozen=True)
class BuiltTemplateRound(SharedBuiltTemplateRound):
    """One round generated from a `RoundTemplate` revision and pinned snapshot context."""

    target_skill: str | None = None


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
    attempt: int = Field(default=1, ge=1, le=100)  # this learner's checks of this round, from 1


class RobotFrame(BaseModel):
    position: tuple[int, int]
    facing: Heading


class TemplateCheckOut(SharedTemplateCheckOut):
    """The shared verdict with what a maths board can show beside it (`flashtap.templates.feedback`)."""

    message: str | None = None
    highlight: list[str] = Field(default_factory=list)
    demo: Any = None
    act_out: dict[str, Any] | None = None
    # A `flashtap.robot_plan` run: where the robot is, and which way it faces, at the start and after each card.
    frames: list[RobotFrame] | None = None


def resolve_template_spec(
    engine: Engine | None,
    template_id: str,
    version: int | None = None,
    *,
    include_draft: bool = True,
) -> tuple[RoundTemplate, int, str, TemplateStatus, dict[str, str]]:
    """Resolve `(spec, version, content_hash, status, snapshots)` strictly from the DB store."""
    if engine is None:
        raise KeyError(f"Unknown template {template_id!r}.")
    store = TemplateStore(engine, models.TEMPLATES)
    ctx_snaps = build_verification_context(engine).snapshots
    return shared_runtime.resolve_template_spec(
        store,
        template_id,
        version,
        include_draft=include_draft,
        snapshots=ctx_snaps,
        fallback=None,
    )


def _variant(spec: RoundTemplate, level: int) -> str:
    """Which kind of its generator a template is (`variant`, `mode` or `kind` in its params): what picks its nudge."""
    base = spec.steps[level] if 0 <= level < len(spec.steps) else None
    # A template of its own names the kind once, on the generator, as often as on each step.
    params = {**spec.generator.params, **(base.params if base is not None else {})}
    return next((str(params[k]) for k in ("variant", "mode", "kind") if isinstance(params.get(k), str)), "")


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
    from flashtap.templates.families.overlays import use_overlay_pool
    from flashtap.templates.overlays import OVERLAY_SOURCE_LESSON, OVERLAY_SOURCE_STORY, load_db_overlays

    validate_round_bounds(
        choices=choices,
        seed=seed,
        min_choices=rounds.MIN_CHOICES,
        max_choices=rounds.MAX_CHOICES,
        seed_limit=SEED_LIMIT,
    )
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
    ctx = wanted.with_stand_ins(spec.model_dump(mode="json"), ctx, stand_in=False)  # the artwork strata-etch has now
    reg = default_registry()
    gen = reg.get(spec.generator.ref, spec.generator.version)
    gen_spec = spec
    step_idx = level if level is not None else 0
    if 0 <= step_idx < len(spec.steps):
        base = spec.steps[step_idx]
        updates: dict[str, Any] = {}
        if level is None and choices is not None and base.choices is None:
            updates["choices"] = choices
        if effective_skill is not None and "target_skill" in gen.ParamsModel.model_fields:
            updates["params"] = {**base.params, "target_skill": effective_skill}
        if updates:
            steps = list(spec.steps)
            steps[step_idx] = base.model_copy(update=updates)
            gen_spec = spec.model_copy(update={"steps": tuple(steps)})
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
            built_shared = shared_runtime.build_template_round(
                None,
                reg,
                ctx,
                base_id,
                version=ver,
                level=level,
                choices=choices,
                seed=seed,
                seed_limit=SEED_LIMIT,
                min_choices=rounds.MIN_CHOICES,
                max_choices=rounds.MAX_CHOICES,
                include_draft=include_draft,
                spec_override=gen_spec,
            )
    else:
        built_shared = shared_runtime.build_template_round(
            None,
            reg,
            ctx,
            base_id,
            version=ver,
            level=level,
            choices=choices,
            seed=seed,
            seed_limit=SEED_LIMIT,
            min_choices=rounds.MIN_CHOICES,
            max_choices=rounds.MAX_CHOICES,
            include_draft=include_draft,
            spec_override=gen_spec,
        )
    return BuiltTemplateRound(
        template_id=built_shared.template_id,
        template_version=built_shared.template_version,
        content_hash=digest,
        spec=spec,
        built=nudges.nudged(built_shared.template_id, built_shared.built, _variant(spec, built_shared.level or 0)),
        level=built_shared.level,
        choices=built_shared.choices,
        seed=built_shared.seed,
        snapshots=dict(ctx.snapshots),
        target_skill=effective_skill,
    )


_PATTERN_WRONG = "Not yet. Say the pattern out loud from the start, then carry it on."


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
    attempt: int = 1,
) -> tuple[Verdict, dict[str, Any]]:
    """Rebuild a template round deterministically, judge `response` via its `Generator.check`, and gather what its
    board is told about it."""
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
    verdict = gen.check(built_round.built.key, response)
    key, stimulus = built_round.built.key, built_round.built.stimulus
    extra = board_feedback(gen, key, stimulus, response, verdict, attempt)
    # A maths board's verdict carries only a code ("wrong_item"): say the template's own line, so no code is read out.
    ref = built_round.spec.generator.ref
    unmarked = verdict.reason in ("answered", "review", "unsure", "unscored")
    if not verdict.correct and not unmarked and ref.startswith("strata.maths.") and not extra.get("message"):
        own = built_round.spec.wording.wrong
        fallback = _PATTERN_WRONG if stimulus.get("kind") == "pattern_continue" else ""
        if line := own if isinstance(own, str) and own and "{" not in own else fallback:
            extra = {**extra, "message": line}
    return verdict, extra


def drawable(ref: str) -> str | None:
    """`ref` as a board draws it, or None for artwork not there yet, so that its tile shows its words instead."""
    kind, _, name = ref.partition(":")
    if kind in ("diagram", "scene"):
        return artwork.shown(ref) or None
    if kind == "picture":
        return catalogue_prefix_map().get(name) or artwork.shown(ref) or None
    return restore_icon_prefix(ref)


def drawn_chart(drawing: dict[str, Any]) -> dict[str, Any]:
    """A block diagram or table with the artwork of each row's picture, and no picture where there is none yet; any other
    drawing as it is. A chart's pictures are named inside its drawing, which nothing else looks into."""
    if drawing.get("kind") not in ("blocks", "table"):
        return drawing
    rows = cast("list[dict[str, Any]]", drawing["rows"])
    art = [drawable(row["picture"]) if row.get("picture") else None for row in rows]
    bare = [{k: v for k, v in row.items() if k != "picture"} for row in rows]
    return drawing | {"rows": [row | ({"picture": a} if a else {}) for row, a in zip(bare, art, strict=True)]}


def says_names(b: BuiltTemplateRound, authored: bool) -> bool:
    """`quiet.names_said` of a round built from a template; `authored` is its step's own `say_on_hover`."""
    r = b.built
    primary = next((link.skill for link in b.spec.curriculum.skills if link.role == "primary"), "")
    return names_said(
        quiet=bool(r.stimulus.get(QUIET_TILES)),
        authored=authored,
        skill=b.target_skill or primary,
        said=" ".join((*r.lead, r.say or r.prompt, r.hear)),
        answers=tiles_of([o for o in r.options if o.correct] or r.pieces, r.stimulus),
        tiles=tiles_of((*r.options, *r.pieces), r.stimulus),
    )


def built_round_to_api(b: BuiltTemplateRound, *, tries: int | None = None) -> TemplateRoundOut:
    """Convert a `BuiltTemplateRound` into Flashtap's HTTP response (`TemplateRoundOut`).

    Delegates stimulus stripping and option/piece/place projection to `strata_python.templates.runtime`,
    overlaying typed `BuiltOption.clock` (when present) ahead of legacy `stimulus["option_clocks"]`.
    """
    shared_out = shared_runtime.built_round_to_api(b, tries=tries, strip_stimulus_keys=("round",))
    if b.target_skill is not None and b.spec.curriculum.dynamic_skills:
        rest = [
            SkillRole(skill=link.skill, role=QRole.SECONDARY if link.role == "primary" else QRole(link.role))
            for link in b.spec.curriculum.skills
            if link.skill != b.target_skill
        ]
        skills = [SkillRole(skill=b.target_skill, role=QRole.PRIMARY), *rest]
    else:
        skills = [SkillRole(skill=link.skill, role=QRole(link.role)) for link in b.spec.curriculum.skills]
    built_by_id = {o.id: o for o in b.built.options}
    options = [
        opt.model_copy(update={"clock": asdict(src.clock)})
        if (src := built_by_id.get(opt.id)) is not None and src.clock is not None
        else opt
        for opt in shared_out.options
    ]
    pieces = list(shared_out.pieces)
    places = list(shared_out.places)
    stimulus = dict(shared_out.stimulus or {})
    shown = list(shared_out.pictures)
    # Imported here: `native_body` builds on this module.
    from flashtap.templates import native_body

    seen = native_body.as_learners_see(
        b.template_id,
        choices=shared_out.choices,
        seed=shared_out.seed,
        level=shared_out.level,
        skills=skills,
        built=b.built,
        mechanic=shared_out.interaction,
    )
    if seen is None:
        # A new template has no built-in mode to be drawn as, but its tiles, pieces and places still need their picture
        # set. Only what the generator called a picture, so a word tile ("cat") stays a word.
        def drawn_as(out: Any, sources: Mapping[str, str | None]) -> Any:
            src = sources.get(out.id)
            return out.model_copy(update={"picture": drawable(src)}) if src else out

        option_pictures = {o.id: o.picture for o in b.built.options}
        piece_pictures = {p.id: p.picture for p in b.built.pieces}
        place_pictures = {p.id: p.picture for p in b.built.places}
        options = [drawn_as(o, option_pictures) for o in options]
        # Tiles drawn by the board itself (`authored_choice`'s `drawings`): a built-in kind's are set from `seen`.
        tile_drawings = cast("dict[str, dict[str, Any]]", stimulus.pop("option_drawings", None) or {})
        options = [
            o.model_copy(update={"drawing": drawn_chart(tile_drawings[o.id])}) if o.id in tile_drawings else o
            for o in options
        ]
        pieces = [drawn_as(p, piece_pictures) for p in pieces]
        places = [drawn_as(p, place_pictures) for p in places]
        shown = [drawn for p in shared_out.pictures if (drawn := drawable(p))]
        # A `show` that is one of the round's pictures (a lesson's speaker) is drawn too: the board prints a bare name.
        if (show := stimulus.get("show")) in b.built.pictures and (drawn := drawable(str(show))):
            stimulus["show"] = drawn
        elif str(show).startswith("picture:") or (
            show in b.built.pictures and str(show).startswith(("diagram:", "scene:"))
        ):  # asked for by name: never printed, and gone when there is no art yet
            stimulus["show"] = drawable(str(show)) or ""
        elif show and (row := native_body.show_as_kind(b.built)):
            stimulus["show"] = row  # a row of pictures, which the board would print as words ("llama llama")
        if display := restore_display_prefixes(stimulus.get("display")):
            stimulus["display"] = display
    else:
        stimulus["show"] = seen.show
        if seen.display is not None:
            stimulus["display"] = seen.display.model_dump(mode="json")
        # the interactive mechanics list options of their own for a `Round`: only a like-for-like list is drawn from
        if len(seen.options) == len(options):
            options = [
                opt.model_copy(
                    update=drawn.model_dump(mode="json", include={"picture", "caption", "fraction", "drawing"})
                )
                for opt, drawn in zip(options, seen.options, strict=True)
            ]
            plates = {opt.id: drawn.plates for opt, drawn in zip(options, seen.options, strict=True) if drawn.plates}
            if plates:
                stimulus["option_plates"] = plates
        pieces = [
            # the caption too: a day card's first step is its number, and the card is only a word without it
            p.model_copy(update={"picture": d.picture, "caption": d.caption})
            for p, d in zip(pieces, seen.pieces, strict=True)
        ]
        places = [p.model_copy(update={"picture": d.picture}) for p, d in zip(places, seen.places, strict=True)]
    if drawing := stimulus.get("drawing"):
        stimulus["drawing"] = drawn_chart(cast("dict[str, Any]", drawing))
    return TemplateRoundOut(
        template_id=shared_out.template_id,
        template_version=shared_out.template_version,
        candidate_key=candidate_key(b.template_id, b.target_skill, dynamic=b.spec.curriculum.dynamic_skills),
        content_hash=shared_out.content_hash,
        snapshots=dict(shared_out.snapshots),
        seed=shared_out.seed,
        level=shared_out.level,
        choices=shared_out.choices,
        scoring=shared_out.scoring,
        interaction=shared_out.interaction,
        option_renderer=shared_out.option_renderer,
        skills=skills,
        prompt=shared_out.prompt,
        say=shared_out.say,
        lead=list(shared_out.lead),
        hear=shared_out.hear,
        pictures=shown,
        options=options,
        # A maths board is marked here and never reads the answer, so it is not sent ahead of the learner's try (nor
        # ahead of the `demo` and `act_out` that only a second miss shows).
        answer=None if b.spec.generator.ref.startswith("strata.maths.") else shared_out.answer,
        pieces=pieces,
        places=places,
        done_feedback=shared_out.done_feedback,
        stimulus=stimulus,
        read_aloud=(shared_out.read_aloud or bool(stimulus.get(READ_TILES))) and not stimulus.get(QUIET_TILES),
        say_on_hover=says_names(b, shared_out.say_on_hover),
        tries=shared_out.tries,
    )


__all__ = [
    "KEY_SEP",
    "BuiltRound",
    "BuiltTemplateRound",
    "RuntimeTemplate",
    "TemplateCheckIn",
    "TemplateCheckOut",
    "TemplateOptionOut",
    "TemplatePieceOut",
    "TemplatePlaceOut",
    "TemplateRoundOut",
    "blind_built_round",
    "build_template_round",
    "built_round_to_api",
    "built_round_to_key",
    "candidate_key",
    "check_template_response",
    "expand_candidates",
    "has_db_templates",
    "load_runtime_templates",
    "resolve_template_spec",
    "split_candidate_key",
    "templates_from_specs",
    "validate_round_bounds",
]
