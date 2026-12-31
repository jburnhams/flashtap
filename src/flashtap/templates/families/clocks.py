"""Native template generators and builders for analogue clock reading and setting rounds.

Migrates two families (12 modes):
- `flashtap.clock_set@1` (`set_clock`, `verifier_check`): `set_hours`, `set_quarters`, `set_fives`,
  `station_hours`, `station_quarters`, `station_fives`.
- `flashtap.clock_read@1` (`select_one`, `option_match`): `clock_hours`, `clock_quarters`, `clock_fives`,
  `read_hours`, `read_quarters`, `read_fives`.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltClock,
    BuiltOption,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)
from strata_python.templates.model import Text

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import Clock, ClockNumbers, Mode
from flashtap.templates.domains import clocks
from flashtap.templates.domains import timekeeping as tk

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
_NAMED_SET_REASONS = (dx.SWAPPED_HANDS, dx.PAST_TO, dx.NEAR_HOUR)


def _plain_text(text: Text) -> str:
    return text if isinstance(text, str) else next(iter(text.values()), "")


def _response_option(response: Mapping[str, Any]) -> str | None:
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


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
    own_minutes: bool = Field(
        default=False,
        description="Wrong times use only the minutes this step asks, so a time said another way ('twenty to one' "
        "among o’clocks) cannot give the answer away. Loses the swapped-hands and past-for-to slips where their times are not among them.",
    )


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
        shown = [(answer, ""), *clocks.wrong_times(rng, answer, choices, minutes, own_minutes=p.own_minutes)]
        rng.shuffle(shown)
        numbers = _CLOCK_NUMBERS[clocks.CUE_ALL_NUMBERS if p.cue is None else p.cue]
        prompt_text = _plain_text(wording.prompt).format(time=said)
        say_tpl = _plain_text(wording.say)
        say_text = say_tpl.format(time=said) if say_tpl else prompt_text
        success_tpl = _plain_text(wording.success)
        wrong_tpl = _plain_text(wording.wrong)
        reveal_tpl = _plain_text(wording.reveal) or "The right one was {time}."
        # A template that words no tap still answers one; `nudged` adds the question and a push to a wrong line.
        success_tpl = success_tpl or "Yes! That’s {time}."
        wrong_tpl = wrong_tpl or "No, that’s {option_time}."
        # Finding a clock needs the time asked for: "What time is it?" over four clocks asks nothing.
        if p.direction == "find":
            if "{time}" not in _plain_text(wording.prompt):
                prompt_text = f"Find {said}."
            # Each line is checked on its own: a printed "Find {time}." does nothing for a learner who only listens.
            if "{time}" not in say_tpl:
                say_text = prompt_text
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for t, why in shown:
            tid = tk.time_id(t)
            opt_said = clocks.words(*t)
            is_right = t == answer
            if not is_right:
                distractors[tid] = why
            opt_clock = BuiltClock(hours=t[0], minutes=t[1], numbers=numbers) if p.direction == "find" else None
            options.append(
                BuiltOption(
                    id=tid,
                    label=opt_said,
                    word=opt_said,
                    # Legacy sets `picture=_digits(t)` only as an internal tile key (never drawn).
                    picture=None,
                    correct=is_right,
                    feedback=success_tpl.format(time=said) if is_right else wrong_tpl.format(option_time=opt_said),
                    distractor=why or None,
                    reveal=reveal_tpl.format(time=said) if is_right else None,
                    clock=opt_clock,
                )
            )
        stimulus: dict[str, Any] = {"mode": p.mode, "mechanic": "select_one"}
        if p.direction == "read":
            stimulus["clock"] = Clock(hours=answer[0], minutes=answer[1], numbers=numbers).model_dump(mode="json")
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


GENERATORS: tuple[Generator, ...] = (
    ClockSetGenerator(),
    ClockReadGenerator(),
)
