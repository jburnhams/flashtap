"""Native template generators and builders for analogue clock reading and setting rounds.

Migrates two families (12 modes):
- `flashtap.clock_set@1` (`set_clock`, `verifier_check`): `set_hours`, `set_quarters`, `set_fives`,
  `station_hours`, `station_quarters`, `station_fives`.
- `flashtap.clock_read@1` (`select_one`, `option_match`): `clock_hours`, `clock_quarters`, `clock_fives`,
  `read_hours`, `read_quarters`, `read_fives`.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    CurriculumSpec,
    EmptyModel,
    Generator,
    GeneratorSpec,
    IconRef,
    InputBinding,
    ManualChoices,
    MechanicsSpec,
    RoundTemplate,
    SampleResponses,
    SchedulingSpec,
    SkillLink,
    Step,
    StepAids,
    StimulusSpec,
    TrapResponse,
    VerificationContext,
    Wording,
)
from strata_python.templates.model import Text

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import Clock, ClockNumbers, Mode, QRole
from flashtap.templates.domains import clocks
from flashtap.templates.domains import timekeeping as tk
from flashtap.templates.registry import strip_icon_prefix
from flashtap.templates.seed import canonical_skill, scaffolding

TimeSet = Literal["hours", "quarters", "fives"]
ClockFaceKind = Literal["teaching", "railway"]
ClockReadDirection = Literal["find", "read"]

_TIME_SETS: Mapping[TimeSet, tuple[Sequence[int], Sequence[int]]] = {
    "hours": clocks.HOUR_MINUTES,
    "quarters": clocks.QUARTER_MINUTES,
    "fives": clocks.FIVE_MINUTES,
}
_CLOCK_NUMBERS: Mapping[int, ClockNumbers] = {
    clocks.CUE_NO_NUMBERS: "none",
    clocks.CUE_QUARTERS: "quarters",
    clocks.CUE_ALL_NUMBERS: "all",
}
_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}
_NAMED_SET_REASONS = (dx.SWAPPED_HANDS, dx.PAST_TO, dx.NEAR_HOUR)


def _plain_text(text: Text) -> str:
    return text if isinstance(text, str) else next(iter(text.values()), "")


def _response_option(response: Mapping[str, Any]) -> str | None:
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _curriculum(mode: Mode) -> CurriculumSpec:
    tpl = rounds.TEMPLATES[mode]
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    return CurriculumSpec(
        skills=skills,
        dynamic_skills=False,
        scales=(),
        misconceptions=(),
        transfer_for=(canonical_skill(primary),) if tpl.held_out else (),
    )


class ClockSetParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: str
    time_set: TimeSet
    top: int | None = None
    cue: int | None = None
    face: ClockFaceKind = "teaching"


class ClockSetGenerator:
    """Native generator for interactive `set_clock` rounds (`set_*` and `station_*`)."""

    ref = "flashtap.clock_set"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ClockSetParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"set_clock"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"verifier_check"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset({"time", "option_time"})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, step
        p = cast("ClockSetParams", params)
        sets = _TIME_SETS[p.time_set]
        step_minutes = tk.STEPS[p.time_set]
        minutes = sets[0] if p.top == 0 else sets[1]
        answer: clocks.Time = (rng.choice(clocks.HOURS), rng.choice(minutes))
        said = clocks.words(*answer)
        h, m = answer
        named: dict[clocks.Time, str] = {}
        for t, why in (
            (clocks.swapped(answer), dx.SWAPPED_HANDS),
            (clocks.past_to(answer), dx.PAST_TO),
            ((tk.wrap(h + 1), m), dx.NEAR_HOUR),
            ((tk.wrap(h - 1), m), dx.NEAR_HOUR),
        ):
            if t is not None and t != answer and t not in named:
                named[t] = why
        every = [(hh, mm) for hh in clocks.HOURS for mm in range(0, 60, step_minutes)]
        distractors = {
            tk.time_id(t): named.get(t, dx.NEAR_MINUTES if t[0] == h else dx.RANDOM) for t in every if t != answer
        }
        start: clocks.Time = (6, 0) if answer == (12, 0) else (12, 0)
        clock = Clock(hours=start[0], minutes=start[1], face=p.face, step=step_minutes)
        if p.cue is not None:
            numbers: ClockNumbers = "all" if p.cue >= tk.SET_ALL else "quarters" if p.cue == tk.SET_QUARTERS else "none"
            clock = clock.model_copy(
                update={
                    "digits": p.cue >= tk.SET_DIGITS,
                    "numbers": numbers,
                    "minute_numbers": step_minutes == tk.STEPS["fives"] and p.cue >= tk.SET_DIGITS,
                }
            )
        prompt_text = _plain_text(wording.prompt).format(time=said)
        say_tpl = _plain_text(wording.say)
        say_text = say_tpl.format(time=said) if say_tpl else prompt_text
        answer_id = tk.time_id(answer)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            answer=answer_id,
            key={
                "mechanic": "set_clock",
                "answer": answer_id,
                "step": step_minutes,
                "target_hours": h,
                "target_minutes": m,
                "distractors": distractors,
            },
            stimulus={
                "mode": p.mode,
                "mechanic": "set_clock",
                "clock": clock.model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        if "hours" in response and "minutes" in response:
            opt_id = tk.time_id((int(response["hours"]), int(response["minutes"])))
            if opt_id == key.get("answer"):
                return Verdict(True, 1.0)
            return Verdict(False, 0.0, reason=distractors.get(opt_id) or "wrong_time")
        chosen = _response_option(response)
        if chosen is not None and chosen == key.get("answer"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        th, tm = int(key["target_hours"]), int(key["target_minutes"])
        step_minutes = int(key["step"])
        answer = str(key["answer"])
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        wrong_m = (tm + step_minutes) % 60
        trap_id, trap_reason = next(
            (tid, reason) for tid, reason in distractors.items() if reason in _NAMED_SET_REASONS
        )
        return SampleResponses(
            valid=({"hours": th, "minutes": tm}, {"option_id": answer}, {"option": answer}),
            invalid=({"hours": th, "minutes": wrong_m},),
            traps=(
                TrapResponse(
                    response={"hours": int(trap_id[2:4]), "minutes": int(trap_id[4:6])},
                    misconception=trap_reason,
                ),
            ),
        )


class ClockReadParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: str
    time_set: TimeSet
    direction: ClockReadDirection
    top: int | None = None
    cue: int | None = None


class ClockReadGenerator:
    """Native generator for `select_one` analogue clock rounds (`clock_*` and `read_*`)."""

    ref = "flashtap.clock_read"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ClockReadParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset({"time", "option_time"})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("ClockReadParams", params)
        sets = _TIME_SETS[p.time_set]
        choices = step.choices or rounds.MIN_CHOICES
        minutes = sets[0] if p.top == 0 else sets[1]
        answer: clocks.Time = (rng.choice(clocks.HOURS), rng.choice(minutes))
        said = clocks.words(*answer)
        shown = [(answer, ""), *clocks.wrong_times(rng, answer, choices, minutes)]
        rng.shuffle(shown)
        numbers = _CLOCK_NUMBERS[clocks.CUE_ALL_NUMBERS if p.cue is None else p.cue]
        prompt_text = _plain_text(wording.prompt).format(time=said)
        say_tpl = _plain_text(wording.say)
        say_text = say_tpl.format(time=said) if say_tpl else prompt_text
        success_tpl = _plain_text(wording.success)
        wrong_tpl = _plain_text(wording.wrong)
        reveal_tpl = _plain_text(wording.reveal)
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        option_clocks: dict[str, dict[str, Any]] = {}
        for t, why in shown:
            tid = tk.time_id(t)
            opt_said = clocks.words(*t)
            is_right = t == answer
            if not is_right:
                distractors[tid] = why
            if p.direction == "find":
                option_clocks[tid] = Clock(hours=t[0], minutes=t[1], numbers=numbers).model_dump(mode="json")
            options.append(
                BuiltOption(
                    id=tid,
                    label=opt_said,
                    word=opt_said,
                    # Legacy sets `picture=_digits(t)` only as an internal tile key (never drawn).
                    # `strata_python.templates.BuiltOption` (1.0.14) has no `clock` field, so per-option
                    # analogue clock faces are preserved in `stimulus["option_clocks"][tid]` for Phase 4.
                    picture=None,
                    correct=is_right,
                    feedback=success_tpl.format(time=said) if is_right else wrong_tpl.format(option_time=opt_said),
                    distractor=why or None,
                    reveal=reveal_tpl.format(time=said) if is_right else None,
                )
            )
        stimulus: dict[str, Any] = {"mode": p.mode, "mechanic": "select_one"}
        if p.direction == "read":
            stimulus["clock"] = Clock(hours=answer[0], minutes=answer[1], numbers=numbers).model_dump(mode="json")
        else:
            stimulus["option_clocks"] = option_clocks
        answer_id = tk.time_id(answer)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=tuple(options),
            answer=answer_id,
            key={"kind": "option", "option": answer_id, "distractors": distractors},
            stimulus=stimulus,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        chosen = _response_option(response)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


_SET_SPECS: Mapping[Mode, tuple[TimeSet, ClockFaceKind]] = {
    Mode.SET_HOURS: ("hours", "teaching"),
    Mode.SET_QUARTERS: ("quarters", "teaching"),
    Mode.SET_FIVES: ("fives", "teaching"),
    Mode.STATION_HOURS: ("hours", "railway"),
    Mode.STATION_QUARTERS: ("quarters", "railway"),
    Mode.STATION_FIVES: ("fives", "railway"),
}
_READ_SPECS: Mapping[Mode, tuple[TimeSet, ClockReadDirection]] = {
    Mode.CLOCK_HOURS: ("hours", "find"),
    Mode.CLOCK_QUARTERS: ("quarters", "find"),
    Mode.CLOCK_FIVES: ("fives", "find"),
    Mode.READ_HOURS: ("hours", "read"),
    Mode.READ_QUARTERS: ("quarters", "read"),
    Mode.READ_FIVES: ("fives", "read"),
}


def _step_params(top: int | None, cue: int | None) -> dict[str, Any]:
    params: dict[str, Any] = {}
    if top is not None:
        params["top"] = top
    if cue is not None:
        params["cue"] = cue
    return params


def _build_clock_set(mode: Mode) -> RoundTemplate:
    time_set, face = _SET_SPECS[mode]
    tpl = rounds.TEMPLATES[mode]
    total = len(tpl.levels)
    steps = tuple(
        Step(
            label=lv.says,
            scaffolding=scaffolding(idx, total, heard=lv.heard),
            choices=None,
            aids=StepAids(
                read_aloud=tpl.read_aloud and not lv.unaided,
                say_on_hover=(tpl.read_aloud or tpl.hover) and not lv.unaided,
                hide_cue=lv.heard,
                worked_example=False,
            ),
            params=_step_params(lv.top, lv.cue),
            traps=(),
        )
        for idx, lv in enumerate(tpl.levels)
    )
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="transfer" if tpl.held_out else "practice",
        title=tpl.name,
        description=tpl.description,
        icon=IconRef(picture=strip_icon_prefix(rounds.PICTURES[mode]), look="early"),
        area="clocks",
        curriculum=_curriculum(mode),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="set_clock", prompt_modality="spoken_and_text"),
            interaction="set_clock",
            scoring="verifier_check",
            option_renderer=None,
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(
            ref="flashtap.clock_set",
            version=1,
            params={"mode": mode.value, "time_set": time_set, "face": face},
            data={},
        ),
        wording=Wording(
            prompt="Set the clock to {time}.",
            success="Yes! That’s {time}.",
            wrong="No, that’s {option_time}.",
            reveal="This is {time}.",
        ),
        steps=steps,
        scheduling=SchedulingSpec(manual_choices=None),
        extensions={},
    )


def _build_clock_read(mode: Mode) -> RoundTemplate:
    time_set, direction = _READ_SPECS[mode]
    tpl = rounds.TEMPLATES[mode]
    total = len(tpl.levels)
    steps = tuple(
        Step(
            label=lv.says,
            scaffolding=scaffolding(idx, total, heard=lv.heard),
            choices=lv.choices,
            aids=StepAids(
                read_aloud=tpl.read_aloud and not lv.unaided,
                say_on_hover=(tpl.read_aloud or tpl.hover) and not lv.unaided,
                hide_cue=lv.heard,
                worked_example=False,
            ),
            params=_step_params(lv.top, lv.cue),
            traps=(),
        )
        for idx, lv in enumerate(tpl.levels)
    )
    wording = (
        Wording(
            prompt="Find {time}.",
            success="Yes! That’s {time}.",
            wrong="No, that’s {option_time}.",
            reveal="The right one was {time}.",
        )
        if direction == "find"
        else Wording(
            prompt="What time does the clock say?",
            success="Yes! It’s {time}.",
            wrong="No, that’s {option_time}.",
            reveal="The right one was {time}.",
        )
    )
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="transfer" if tpl.held_out else "practice",
        title=tpl.name,
        description=tpl.description,
        icon=IconRef(picture=strip_icon_prefix(rounds.PICTURES[mode]), look="early"),
        area="clocks",
        curriculum=_curriculum(mode),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="none", prompt_modality="spoken_and_text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="picture_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(
            ref="flashtap.clock_read",
            version=1,
            params={"mode": mode.value, "time_set": time_set, "direction": direction},
            data={},
        ),
        wording=wording,
        steps=steps,
        scheduling=SchedulingSpec(
            manual_choices=ManualChoices(min=rounds.MIN_CHOICES, max=rounds.MAX_CHOICES),
        ),
        extensions={},
    )


GENERATORS: tuple[Generator, ...] = (
    ClockSetGenerator(),
    ClockReadGenerator(),
)

BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    **dict.fromkeys(_SET_SPECS, _build_clock_set),
    **dict.fromkeys(_READ_SPECS, _build_clock_read),
}
