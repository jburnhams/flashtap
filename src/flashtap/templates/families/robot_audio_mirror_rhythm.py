"""Native template generators and builders for Robot, Beats, Tones, Mirror & Rhythm.

Migrates 12 modes off `flashtap.legacy`:
- `steer_robot`, `robot_commands`, `robot_ends`, `robot_where` -> `flashtap.robot_grid@1` (`select_one`, `option_match`)
- `tap_beat` -> `flashtap.beat_tap@1` (`select_one`, `verifier_check`, reusing `strata_python.exercises.check_beat`)
- `which_steady` -> `flashtap.steady_beat@1` (`select_one`, `option_match`)
- `hear_higher`, `hear_louder` -> `flashtap.tone_compare@1` (`select_one`, `option_match`)
- `which_higher`, `which_louder` -> `flashtap.tone_words@1` (`select_one`, `option_match`)
- `mirror_side` -> `flashtap.mirror_side@1` (`select_one`, `option_match`)
- `which_rhythm` -> `flashtap.which_rhythm@1` (`select_one`, `option_match`)

Notes on `strata_python.exercises`:
- `tap_beat` reuses `check_beat` directly for timed `onsets_ms` responses (mapping `rushing`/`early` -> `tapped_early`
  and `dragging`/`late` -> `tapped_late`) while still accepting verdict `option_id`/`option` payloads sent by the
  existing `BeatTap` widget and `check_parity`.
- `robot_*` use cardinal grid moves (`up`/`down`/`left`/`right`) rather than turtle heading commands
  (`forward`/`left`/`right`), so they reuse `flashtap.kinds.robot` directly instead of `exercises.run` /
  `check_prediction` / `check_route`.
- `mirror_side` is a 1D integer column reflection (`n + 1 - c`) rather than a 2D boolean grid, so it does not use
  `exercises.check_symmetry`.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import product
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict, check_beat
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
from strata_python.templates.model import ScaffoldingStage, Text

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import BeatPicture, Cell, GridPicture, LadderPicture, LadderTone, Mode, QRole
from flashtap.templates import helpers
from flashtap.templates.registry import strip_icon_prefix
from flashtap.templates.seed import canonical_skill

_ROBOT_MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
_ROBOT_OTHER_WAY = {"up": "down", "down": "up", "left": "right", "right": "left"}
_RobotProgram = tuple[str, ...]


@dataclass(frozen=True)
class _RobotShape:
    width: int
    height: int
    moves: int
    walls: int


_ROBOT_SHAPES: dict[int, _RobotShape] = {
    helpers.ROBOT_SMALL: _RobotShape(3, 3, 2, 0),
    helpers.ROBOT_MIDDLE: _RobotShape(4, 4, 3, 0),
    helpers.ROBOT_LARGE: _RobotShape(5, 5, 4, 3),
}


def _robot_step(shape: _RobotShape, walls: frozenset[Cell], at: Cell, move: str) -> Cell:
    c, r = at[0] + _ROBOT_MOVES[move][0], at[1] + _ROBOT_MOVES[move][1]
    return (c, r) if 0 <= c < shape.width and 0 <= r < shape.height and (c, r) not in walls else at


def _robot_run(shape: _RobotShape, walls: frozenset[Cell], start: Cell, program: _RobotProgram) -> Cell:
    at = start
    for move in program:
        at = _robot_step(shape, walls, at, move)
    return at


def _robot_square(cell: Cell) -> str:
    return f"column {cell[0] + 1}, row {cell[1] + 1}"


_BEAT_STEPS: dict[int, tuple[int, int, int]] = {
    helpers.BEAT_SLOW_4: (1000, 4, 350),
    helpers.BEAT_SLOW_6: (900, 6, 330),
    helpers.BEAT_QUICK_8: (700, 8, 280),
}
_BEAT_VERDICTS = ("steady", "early", "late")
_TONE_HOW_MANY: dict[int, int] = {helpers.TONE_TWO_FAR: 2, helpers.TONE_TWO_NEAR: 2, helpers.TONE_THREE_NEAR: 3}
_TONE_PITCH_STEP: dict[int, float] = {
    helpers.TONE_TWO_FAR: 2.0,
    helpers.TONE_TWO_NEAR: 1.26,
    helpers.TONE_THREE_NEAR: 1.19,
}
_TONE_VOLUME_STEP: dict[int, float] = {
    helpers.TONE_TWO_FAR: 0.3,
    helpers.TONE_TWO_NEAR: 0.6,
    helpers.TONE_THREE_NEAR: 0.8,
}
_TONE_BASES = (220.0, 262.0, 330.0)
_TONE_HIGH = "high"
_TONE_HIGHER = (
    ("a mouse's squeak", "a lion's roar"),
    ("a bird's tweet", "a bear's growl"),
    ("a whistle", "a drum"),
    ("a flute", "a tuba"),
    ("a kitten's mew", "a big dog's bark"),
    ("a small bell", "a foghorn"),
)
_TONE_LOUDER = (
    ("a thunderclap", "a whisper"),
    ("a fire engine's siren", "a cat's purr"),
    ("a loud drum", "a feather landing"),
    ("a shout", "a sigh"),
    ("a jet plane", "a rustling leaf"),
    ("a car horn", "a ticking watch"),
)

_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}
_ROBOT_PLACEHOLDERS = frozenset({"told", "commands"})
_TONE_COMPARE_PLACEHOLDERS = frozenset({"word", "answer"})
_TONE_WORDS_PLACEHOLDERS = frozenset({"word", "option_cap"})
_MIRROR_SIDE_PLACEHOLDERS = frozenset({"width", "column", "answer"})
_RHYTHM_PLACEHOLDERS = frozenset({"steps", "listed", "said_right"})
_BEAT_REASON_MAP: Mapping[str, str] = {
    "early": dx.TAPPED_EARLY,
    "rushing": dx.TAPPED_EARLY,
    "late": dx.TAPPED_LATE,
    "dragging": dx.TAPPED_LATE,
}
_BEAT_FEEDBACK: Mapping[str, tuple[str, str]] = {
    "steady": ("Yes! Your taps kept the beat.", ""),
    "early": ("Not yet. Your taps came a little early. Wait for the light.", dx.TAPPED_EARLY),
    "late": ("Not yet. Your taps came a little late. Tap as the light comes on.", dx.TAPPED_LATE),
}


def _plain_text(text: Text) -> str:
    return text if isinstance(text, str) else next(iter(text.values()), "")


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _option_verdict(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    chosen = _response_option(response)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _scaffolding(idx: int, total: int, *, heard: bool) -> ScaffoldingStage:
    if heard or (idx == total - 1 and total >= 3):
        return "stretch" if idx == total - 1 and total >= 4 else "independent"
    return "supported" if idx == 0 else "independent"


def _template_base(
    mode: Mode,
    *,
    generator_ref: str,
    generator_params: dict[str, Any],
    wording: Wording,
    stimulus_stage: str = "none",
    scoring: Literal["option_match", "verifier_check"] = "option_match",
) -> RoundTemplate:
    tpl = rounds.TEMPLATES[mode]
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    total = len(tpl.levels)
    is_verifier = scoring == "verifier_check"
    steps = tuple(
        Step(
            label=lv.says,
            scaffolding=_scaffolding(idx, total, heard=lv.heard),
            choices=None if is_verifier else lv.choices,
            aids=StepAids(
                read_aloud=tpl.read_aloud and not lv.unaided,
                say_on_hover=(tpl.read_aloud or tpl.hover) and not lv.unaided,
                hide_cue=lv.heard,
                worked_example=False,
            ),
            params={"top": lv.top},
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
        area=tpl.mechanic.value,
        curriculum=CurriculumSpec(
            skills=skills,
            dynamic_skills=False,
            scales=(),
            misconceptions=(),
            transfer_for=(canonical_skill(primary),) if tpl.held_out else (),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage=stimulus_stage, exposure=None, prompt_modality="spoken_and_text"),
            interaction=tpl.mechanic.value,
            scoring=scoring,
            option_renderer=None if is_verifier else "picture_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref=generator_ref, version=1, params=generator_params, data={}),
        wording=wording,
        steps=steps,
        scheduling=SchedulingSpec(
            band_override=None,
            wait_on_skills=(),
            requires_audio_clips=False,
            manual_choices=None if is_verifier else ManualChoices(min=rounds.MIN_CHOICES, max=rounds.MAX_CHOICES),
        ),
        extensions={},
    )


def _robot_plan(rng: random.Random, shape: _RobotShape) -> tuple[Cell, frozenset[Cell], _RobotProgram, Cell]:
    cells = [(c, r) for c in range(shape.width) for r in range(shape.height)]
    while True:
        start = rng.choice(cells)
        walls = frozenset(rng.sample([c for c in cells if c != start], shape.walls))
        at = start
        program: list[str] = []
        for _ in range(shape.moves):
            open_moves = [m for m in _ROBOT_MOVES if _robot_step(shape, walls, at, m) != at]
            if not open_moves:
                break
            program.append(rng.choice(open_moves))
            at = _robot_step(shape, walls, at, program[-1])
        if len(program) == shape.moves and at != start:
            return start, walls, tuple(program), at


def _robot_wrong_runs(
    rng: random.Random,
    shape: _RobotShape,
    walls: frozenset[Cell],
    start: Cell,
    right: _RobotProgram,
    want: int,
) -> list[tuple[_RobotProgram, str]]:
    flip = rng.randrange(len(right))
    slips = [
        (right[:-1], dx.STOPS_SHORT),
        ((*right, right[-1]), dx.GOES_PAST),
        (tuple(_ROBOT_OTHER_WAY[m] if i == flip else m for i, m in enumerate(right)), dx.LEFT_FOR_RIGHT),
    ]
    goal = _robot_run(shape, walls, start, right)
    kept: list[tuple[_RobotProgram, str]] = []
    seen = {right}
    for program, why in slips:
        if program and program not in seen and _robot_run(shape, walls, start, program) != goal:
            seen.add(program)
            kept.append((program, why))
    for _ in range(200):
        if len(kept) >= want:
            break
        program = tuple(rng.choice(list(_ROBOT_MOVES)) for _ in range(len(right)))
        if program not in seen and _robot_run(shape, walls, start, program) != goal:
            seen.add(program)
            kept.append((program, dx.RANDOM))
    return kept[:want]


def _robot_grid(shape: _RobotShape, start: Cell, walls: frozenset[Cell], goal: Cell) -> GridPicture:
    return GridPicture(
        width=shape.width,
        height=shape.height,
        position=start,
        facing="east",
        goal=goal,
        walls=sorted(walls),
    )


def _robot_told(shape: _RobotShape, start: Cell, walls: frozenset[Cell], goal: Cell | None) -> str:
    text = f"A robot is at {_robot_square(start)} on a grid {shape.width} across and {shape.height} down."
    if goal is not None:
        text += f" The star is at {_robot_square(goal)}."
    if walls:
        verb = "is a wall" if len(walls) == 1 else "are walls"
        text += f" There {verb} at " + "; ".join(map(_robot_square, sorted(walls))) + "."
    return text


def _written_gaps(gaps: list[int]) -> str:
    return " ".join("tap" + " -" * g for g in gaps)


def _said_rhythm(pattern: str) -> str:
    return ", ".join("tap" if ch == "#" else "rest" for ch in pattern)


def _move_beat(pattern: str, src: int, dst: int) -> str:
    cells = list(pattern)
    cells[src], cells[dst] = ".", "#"
    return "".join(cells)


def _parse_number(raw: Any) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    val = float(raw)
    return val if math.isfinite(val) else None


def _parse_onsets(response: Mapping[str, Any]) -> tuple[list[float], float | None] | None:
    raw_onsets = response.get("onsets_ms")
    if not isinstance(raw_onsets, (list, tuple)):
        return None
    onsets: list[float] = []
    for item in cast("list[Any] | tuple[Any, ...]", raw_onsets):
        num = _parse_number(item)
        if num is None:
            return None
        onsets.append(num)
    start_ms: float | None = None
    if "start_ms" in response and response["start_ms"] is not None:
        start_ms = _parse_number(response["start_ms"])
        if start_ms is None:
            return None
    return onsets, start_ms


class RobotGridParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: Literal["commands", "ends"]
    drawn: bool
    top: int | None = None


class RobotGridGenerator:
    """Native generator for `steer_robot`, `robot_commands`, `robot_ends`, and `robot_where`."""

    ref = "flashtap.robot_grid"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return RobotGridParams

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
        return _ROBOT_PLACEHOLDERS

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
        p = cast("RobotGridParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        shape = _ROBOT_SHAPES[rng.choice(list(_ROBOT_SHAPES)) if p.top is None else p.top]
        start, walls, program, end = _robot_plan(rng, shape)
        success_text = _plain_text(wording.success)
        wrong_text = _plain_text(wording.wrong)
        reveal_text = _plain_text(wording.reveal)
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}

        if p.variant == "commands":
            wrong = _robot_wrong_runs(rng, shape, walls, start, program, max(1, choices - 1))
            shown = [(program, ""), *wrong]
            rng.shuffle(shown)
            answer_id = ",".join(program)
            for prog, why in shown:
                opt_id = ",".join(prog)
                label = ", ".join(prog)
                right = not why
                if why:
                    distractors[opt_id] = why
                options.append(
                    BuiltOption(
                        id=opt_id,
                        label=label,
                        word=label,
                        picture=None,
                        correct=right,
                        feedback=success_text if right else wrong_text,
                        distractor=why or None,
                        reveal=reveal_text if right else None,
                    )
                )
            fields = {"told": _robot_told(shape, start, walls, end), "commands": ", ".join(program)}
            mode = Mode.STEER_ROBOT if p.drawn else Mode.ROBOT_COMMANDS
            grid = _robot_grid(shape, start, walls, end) if p.drawn else None
        else:
            cells = [(c, r) for c in range(shape.width) for r in range(shape.height)]
            star = rng.choice([c for c in cells if c not in walls and c not in (start, end)])
            near = [c for c in cells if abs(c[0] - end[0]) + abs(c[1] - end[1]) == 1 and c not in walls]
            one_fewer = _robot_run(shape, walls, start, program[:-1])
            why_by_cell: dict[Cell, str] = {}
            for cell in near:
                why_by_cell.setdefault(cell, dx.NEXT_SQUARE)
            why_by_cell[one_fewer] = dx.STOPS_SHORT
            rest = [c for c in cells if c not in walls and c != end]
            rng.shuffle(rest)
            named = [c for c in why_by_cell if c != end]
            pool = named + [c for c in rest if c not in why_by_cell]
            shown_cells = [end, *pool[: max(1, choices - 1)]]
            rng.shuffle(shown_cells)
            answer_id = f"{end[0] + 1},{end[1] + 1}"
            for cell in shown_cells:
                opt_id = f"{cell[0] + 1},{cell[1] + 1}"
                label = _robot_square(cell)
                right = cell == end
                why = "" if right else why_by_cell.get(cell, dx.RANDOM)
                if why:
                    distractors[opt_id] = why
                options.append(
                    BuiltOption(
                        id=opt_id,
                        label=label,
                        word=label,
                        picture=None,
                        correct=right,
                        feedback=success_text if right else wrong_text,
                        distractor=why or None,
                        reveal=reveal_text if right else None,
                    )
                )
            fields = {"told": _robot_told(shape, start, walls, None), "commands": ", ".join(program)}
            mode = Mode.ROBOT_ENDS if p.drawn else Mode.ROBOT_WHERE
            grid = _robot_grid(shape, start, walls, star) if p.drawn else None

        prompt_text = _plain_text(wording.prompt).format(**fields)
        say_text = _plain_text(wording.say).format(**fields)
        stimulus: dict[str, Any] = {"mode": mode.value, "mechanic": "select_one"}
        if grid is not None:
            stimulus["grid"] = grid.model_dump(mode="json")
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": distractors},
            stimulus=stimulus,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class BeatTapParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None


class BeatTapGenerator:
    """Native generator for `tap_beat`, reusing `strata_python.exercises.check_beat` for timed tap checks."""

    ref = "flashtap.beat_tap"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return BeatTapParams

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
        return frozenset({"verifier_check"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return 1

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
        p = cast("BeatTapParams", params)
        pulse, beat_count, tolerance = _BEAT_STEPS[rng.choice(list(_BEAT_STEPS)) if p.top is None else p.top]
        prompt_text = _plain_text(wording.prompt)
        say_text = _plain_text(wording.say)
        reveal_text = _plain_text(wording.reveal)
        options = tuple(
            BuiltOption(
                id=verdict,
                label=verdict,
                word=verdict,
                picture=None,
                correct=verdict == "steady",
                feedback=_BEAT_FEEDBACK[verdict][0],
                distractor=_BEAT_FEEDBACK[verdict][1] or None,
                reveal=reveal_text if verdict == "steady" else None,
            )
            for verdict in _BEAT_VERDICTS
        )
        beat = BeatPicture(title="Tap with the beat", pulse=pulse, beats=beat_count, tolerance=tolerance)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=options,
            answer="steady",
            key={
                "option": "steady",
                "pulse": pulse,
                "beats": beat_count,
                "tolerance": tolerance,
                "distractors": {"early": dx.TAPPED_EARLY, "late": dx.TAPPED_LATE},
            },
            stimulus={"mode": Mode.TAP_BEAT.value, "mechanic": "select_one", "beat": beat.model_dump(mode="json")},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if "onsets_ms" in response:
            parsed = _parse_onsets(response)
            if parsed is None:
                return Verdict(False, 0.0, reason="invalid_onsets")
            onsets, start_ms = parsed
            pulse = int(key["pulse"])
            beat_count = int(key["beats"])
            tolerance = int(key["tolerance"])
            verdict = check_beat(onsets, 60000.0 / pulse, beat_count, float(tolerance), start_ms=start_ms)
            if verdict.correct:
                return Verdict(True, 1.0)
            mapped = _BEAT_REASON_MAP.get(verdict.reason or "", verdict.reason)
            return Verdict(False, verdict.score, reason=mapped)
        return _option_verdict(key, response)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        pulse = int(key["pulse"])
        beat_count = int(key["beats"])
        tolerance = int(key["tolerance"])
        shift = float(tolerance + 50)
        steady_onsets = [float(i * pulse) for i in range(beat_count)]
        early_onsets = [t - shift for t in steady_onsets]
        late_onsets = [t + shift for t in steady_onsets]
        return SampleResponses(
            valid=(
                {"onsets_ms": steady_onsets, "start_ms": 0.0},
                {"option_id": "steady"},
                {"option": "steady"},
            ),
            invalid=(
                {"onsets_ms": steady_onsets[:-1], "start_ms": 0.0},
                {"option_id": "early"},
                {"option_id": "late"},
                {"option_id": "unknown"},
            ),
            traps=(
                TrapResponse(response={"onsets_ms": early_onsets, "start_ms": 0.0}, misconception=dx.TAPPED_EARLY),
                TrapResponse(response={"onsets_ms": late_onsets, "start_ms": 0.0}, misconception=dx.TAPPED_LATE),
                TrapResponse(response={"option_id": "early"}, misconception=dx.TAPPED_EARLY),
                TrapResponse(response={"option_id": "late"}, misconception=dx.TAPPED_LATE),
            ),
        )


class SteadyBeatParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None


class SteadyBeatGenerator:
    """Native generator for `which_steady` (held-out written beat comparison)."""

    ref = "flashtap.steady_beat"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SteadyBeatParams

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
        return frozenset()

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return 2

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, params, data
        choices = step.choices or rounds.MIN_CHOICES
        gap = rng.choice((0, 1))
        steady = [gap] * 4
        off = [
            ([0, 0, 1 + gap, gap], dx.RANDOM),
            ([gap + 1, 0, gap + 1, 0], dx.RANDOM),
            ([0, gap + 2, 0, gap], dx.RANDOM),
            ([gap, gap + 1, gap, gap + 1], dx.RANDOM),
        ]
        rng.shuffle(off)
        shown = [(steady, ""), *off[: max(1, min(choices, 4) - 1)]]
        rng.shuffle(shown)
        answer_id = _written_gaps(steady)
        success_text = _plain_text(wording.success)
        wrong_text = _plain_text(wording.wrong)
        reveal_text = _plain_text(wording.reveal)
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for gaps, why in shown:
            label = _written_gaps(gaps)
            right = gaps == steady
            if why:
                distractors[label] = why
            options.append(
                BuiltOption(
                    id=label,
                    label=label,
                    word=label,
                    picture=None,
                    correct=right,
                    feedback=success_text if right else wrong_text,
                    distractor=why or None,
                    reveal=reveal_text if right else None,
                )
            )
        prompt_text = _plain_text(wording.prompt)
        say_text = _plain_text(wording.say)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": distractors},
            stimulus={"mode": Mode.WHICH_STEADY.value, "mechanic": "select_one"},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class ToneCompareParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["high", "loud"]
    top: int | None = None


class ToneCompareGenerator:
    """Native generator for `hear_higher` and `hear_louder` over `PitchLadder`."""

    ref = "flashtap.tone_compare"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ToneCompareParams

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
        return _TONE_COMPARE_PLACEHOLDERS

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        p = cast("ToneCompareParams", params)
        if p.top is not None:
            return _TONE_HOW_MANY[p.top]
        return min(step.choices or 3, 3)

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
        p = cast("ToneCompareParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        level_step = helpers.TONE_TWO_NEAR if p.top is None else p.top
        n = min(choices, 3) if p.top is None else _TONE_HOW_MANY[level_step]
        base = rng.choice(_TONE_BASES)
        if p.kind == _TONE_HIGH:
            values = [round(base * _TONE_PITCH_STEP[level_step] ** i, 1) for i in range(n)]
            raw_tones = [LadderTone(key="", frequency=v, volume=0.3, ms=700) for v in values]
            word, wrong_why, mode = "higher", dx.LOWER_SOUND, Mode.HEAR_HIGHER
        else:
            values = [round(0.15 * (1 / _TONE_VOLUME_STEP[level_step]) ** (n - 1 - i), 2) for i in range(n)]
            top_volume = max(values)
            values = [round(v / top_volume * 0.8, 2) for v in values]
            raw_tones = [LadderTone(key="", frequency=base, volume=max(v, 0.05), ms=700) for v in values]
            word, wrong_why, mode = "louder", dx.QUIETER_SOUND, Mode.HEAR_LOUDER
        order = list(range(n))
        rng.shuffle(order)
        shown_tones = [raw_tones[i].model_copy(update={"key": str(k + 1)}) for k, i in enumerate(order)]
        best = max(range(n), key=lambda k: shown_tones[k].frequency if p.kind == _TONE_HIGH else shown_tones[k].volume)
        answer_id = str(best + 1)
        fields = {"word": word, "answer": answer_id}
        success_text = _plain_text(wording.success).format(**fields)
        wrong_text = _plain_text(wording.wrong).format(**fields)
        reveal_text = _plain_text(wording.reveal).format(**fields)
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for tone in shown_tones:
            right = tone.key == answer_id
            if not right:
                distractors[tone.key] = wrong_why
            label = f"sound {tone.key}"
            options.append(
                BuiltOption(
                    id=tone.key,
                    label=label,
                    word=label,
                    picture=None,
                    correct=right,
                    feedback=success_text if right else wrong_text,
                    distractor=None if right else wrong_why,
                    reveal=reveal_text if right else None,
                )
            )
        prompt_text = _plain_text(wording.prompt).format(**fields)
        say_text = _plain_text(wording.say).format(**fields)
        ladder = LadderPicture(title=f"Which sound is {word}?", tones=shown_tones)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": distractors},
            stimulus={"mode": mode.value, "mechanic": "select_one", "ladder": ladder.model_dump(mode="json")},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class ToneWordsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["high", "loud"]
    top: int | None = None


class ToneWordsGenerator:
    """Native generator for `which_higher` and `which_louder` (held-out word comparisons)."""

    ref = "flashtap.tone_words"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ToneWordsParams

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
        return _TONE_WORDS_PLACEHOLDERS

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
        p = cast("ToneWordsParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        if p.kind == _TONE_HIGH:
            pairs, word, wrong_why, mode = _TONE_HIGHER, "higher", dx.LOWER_SOUND, Mode.WHICH_HIGHER
        else:
            pairs, word, wrong_why, mode = _TONE_LOUDER, "louder", dx.QUIETER_SOUND, Mode.WHICH_LOUDER
        right, _ = rng.choice(pairs)
        others = [low for high, low in pairs if high != right]
        rng.shuffle(others)
        shown = [right, *others[: max(1, min(choices, 4) - 1)]]
        rng.shuffle(shown)
        ask_fields = {"word": word, "option_cap": right.capitalize()}
        success_tpl = _plain_text(wording.success)
        wrong_tpl = _plain_text(wording.wrong)
        reveal_tpl = _plain_text(wording.reveal)
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for item in shown:
            is_right = item == right
            if not is_right:
                distractors[item] = wrong_why
            opt_fields = {"word": word, "option_cap": item.capitalize()}
            options.append(
                BuiltOption(
                    id=item,
                    label=item,
                    word=item,
                    picture=None,
                    correct=is_right,
                    feedback=(success_tpl if is_right else wrong_tpl).format(**opt_fields),
                    distractor=None if is_right else wrong_why,
                    reveal=reveal_tpl.format(**opt_fields) if is_right else None,
                )
            )
        prompt_text = _plain_text(wording.prompt).format(**ask_fields)
        say_text = _plain_text(wording.say).format(**ask_fields)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=tuple(options),
            answer=right,
            key={"option": right, "distractors": distractors},
            stimulus={"mode": mode.value, "mechanic": "select_one"},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class MirrorSideParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None


class MirrorSideGenerator:
    """Native generator for `mirror_side` (held-out column reflection across a vertical line)."""

    ref = "flashtap.mirror_side"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return MirrorSideParams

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
        return _MIRROR_SIDE_PLACEHOLDERS

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("MirrorSideParams", params)
        if p.top is not None:
            return helpers.MIRROR_WIDTHS[p.top] // 2
        return None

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
        p = cast("MirrorSideParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        width = helpers.MIRROR_WIDTHS[rng.choice(list(helpers.MIRROR_WIDTHS)) if p.top is None else p.top]
        column = rng.randint(1, width // 2)
        answer = width + 1 - column
        others = [k for k in range(1, width + 1) if k != answer]
        named = {column + width // 2: dx.MIRROR_COPIED, answer - 1: dx.NEXT_SQUARE, answer + 1: dx.NEXT_SQUARE}
        pool = [k for k in named if k in others and k != answer]
        pool += [k for k in others if k not in pool]
        shown = [answer, *pool[: max(1, min(choices, 4) - 1)]]
        rng.shuffle(shown)
        answer_id = str(answer)
        fields = {"width": width, "column": column, "answer": answer}
        success_text = _plain_text(wording.success).format(**fields)
        wrong_text = _plain_text(wording.wrong).format(**fields)
        reveal_text = _plain_text(wording.reveal).format(**fields)
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for col in shown:
            opt_id = str(col)
            label = f"column {col}"
            is_right = col == answer
            why = "" if is_right else named.get(col, dx.RANDOM)
            if why:
                distractors[opt_id] = why
            options.append(
                BuiltOption(
                    id=opt_id,
                    label=label,
                    word=label,
                    picture=None,
                    correct=is_right,
                    feedback=success_text if is_right else wrong_text,
                    distractor=why or None,
                    reveal=reveal_text if is_right else None,
                )
            )
        prompt_text = _plain_text(wording.prompt).format(**fields)
        say_text = _plain_text(wording.say).format(**fields)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": distractors},
            stimulus={"mode": Mode.MIRROR_SIDE.value, "mechanic": "select_one"},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class WhichRhythmParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None


class WhichRhythmGenerator:
    """Native generator for `which_rhythm` (held-out written beat pattern match)."""

    ref = "flashtap.which_rhythm"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return WhichRhythmParams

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
        return _RHYTHM_PLACEHOLDERS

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
        p = cast("WhichRhythmParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        steps = helpers.RHYTHM_STEPS[
            rng.choice((helpers.RHYTHM_FOUR, helpers.RHYTHM_SIX, helpers.RHYTHM_TWO_ROWS)) if p.top is None else p.top
        ]
        while True:
            right = "".join(rng.choice("#.") for _ in range(steps))
            if 1 < right.count("#") < steps:
                break
        on = [str(i + 1) for i, ch in enumerate(right) if ch == "#"]
        listed = ", ".join(on[:-1]) + f" and {on[-1]}"
        moved = [
            _move_beat(right, i, j) for i, a in enumerate(right) for j, b in enumerate(right) if a == "#" and b == "."
        ]
        others = list(dict.fromkeys(moved))
        rng.shuffle(others)
        named = [(m, dx.BEAT_MOVED) for m in others]
        pool = [pat for pat in ("".join(b) for b in product("#.", repeat=steps)) if pat != right and pat not in others]
        rng.shuffle(pool)
        named += [(m, dx.RANDOM) for m in pool]
        shown = [(right, ""), *named[: max(1, min(choices, 4) - 1)]]
        rng.shuffle(shown)
        fields = {"steps": steps, "listed": listed, "said_right": _said_rhythm(right)}
        success_text = _plain_text(wording.success).format(**fields)
        wrong_text = _plain_text(wording.wrong).format(**fields)
        reveal_text = _plain_text(wording.reveal).format(**fields)
        options: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for pat, why in shown:
            label = _said_rhythm(pat)
            is_right = pat == right
            if why:
                distractors[pat] = why
            options.append(
                BuiltOption(
                    id=pat,
                    label=label,
                    word=label,
                    picture=None,
                    correct=is_right,
                    feedback=success_text if is_right else wrong_text,
                    distractor=why or None,
                    reveal=reveal_text if is_right else None,
                )
            )
        prompt_text = _plain_text(wording.prompt).format(**fields)
        say_text = _plain_text(wording.say).format(**fields)
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            options=tuple(options),
            answer=right,
            key={"option": right, "distractors": distractors},
            stimulus={"mode": Mode.WHICH_RHYTHM.value, "mechanic": "select_one"},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


def build_steer_robot(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.robot_grid",
        generator_params={"variant": "commands", "drawn": True},
        stimulus_stage="grid_world",
        wording=Wording(
            prompt="Which commands take the robot to the star?",
            say="Which commands take the robot to the star?",
            success="Yes! Those commands take the robot to the star.",
            wrong="No, those commands do not end at the star.",
            reveal="The robot ends on the star.",
        ),
    )


def build_robot_commands(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.robot_grid",
        generator_params={"variant": "commands", "drawn": False},
        wording=Wording(
            prompt="{told} Which commands take the robot to the star?",
            say="Which commands take the robot to the star?",
            success="Yes! Those commands take the robot to the star.",
            wrong="No, those commands do not end at the star.",
            reveal="The robot ends on the star.",
        ),
    )


def build_robot_ends(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.robot_grid",
        generator_params={"variant": "ends", "drawn": True},
        stimulus_stage="grid_world",
        wording=Wording(
            prompt="The robot follows {commands}. Which square does it stop on?",
            say="Follow the commands. Which square does the robot stop on?",
            success="Yes! That is where the robot stops.",
            wrong="No, follow each command from where the robot starts.",
            reveal="Follow each command in turn.",
        ),
    )


def build_robot_where(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.robot_grid",
        generator_params={"variant": "ends", "drawn": False},
        wording=Wording(
            prompt="{told} The commands are {commands}. Which square does it stop on?",
            say="Follow the commands. Which square does the robot stop on?",
            success="Yes! That is where the robot stops.",
            wrong="No, follow each command from where the robot starts.",
            reveal="Follow each command in turn.",
        ),
    )


def build_tap_beat(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.beat_tap",
        generator_params={},
        stimulus_stage="beat_tap",
        scoring="verifier_check",
        wording=Wording(
            prompt="Tap along with the beat. Press Start, then tap each time a beat lights up.",
            say="Tap along with the beat. Press Start, then tap each time a beat lights up.",
            reveal="Keep your taps with the lights.",
        ),
    )


def build_which_steady(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.steady_beat",
        generator_params={},
        wording=Wording(
            prompt="A drum is tapped four times. Which one is a steady beat?",
            say="A drum is tapped four times. Which one is a steady beat?",
            success="Yes! A steady beat has the same gap between every tap.",
            wrong="No, a steady beat has the same gap between every tap.",
            reveal="The gaps are all the same.",
        ),
    )


def build_hear_higher(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.tone_compare",
        generator_params={"kind": "high"},
        stimulus_stage="pitch_ladder",
        wording=Wording(
            prompt="Listen to the sounds. Which one is {word}?",
            say="Listen to the sounds. Which one is {word}?",
            success="Yes! That sound is {word}.",
            wrong="No, listen again for the {word} one.",
            reveal="Sound {answer} is {word}.",
        ),
    )


def build_hear_louder(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.tone_compare",
        generator_params={"kind": "loud"},
        stimulus_stage="pitch_ladder",
        wording=Wording(
            prompt="Listen to the sounds. Which one is {word}?",
            say="Listen to the sounds. Which one is {word}?",
            success="Yes! That sound is {word}.",
            wrong="No, listen again for the {word} one.",
            reveal="Sound {answer} is {word}.",
        ),
    )


def build_which_higher(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.tone_words",
        generator_params={"kind": "high"},
        wording=Wording(
            prompt="Which one makes the {word} sound?",
            say="Which one makes the {word} sound?",
            success="Yes! {option_cap} is the {word} sound.",
            wrong="No, that one is not the {word} sound.",
            reveal="{option_cap} makes the {word} sound.",
        ),
    )


def build_which_louder(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.tone_words",
        generator_params={"kind": "loud"},
        wording=Wording(
            prompt="Which one makes the {word} sound?",
            say="Which one makes the {word} sound?",
            success="Yes! {option_cap} is the {word} sound.",
            wrong="No, that one is not the {word} sound.",
            reveal="{option_cap} makes the {word} sound.",
        ),
    )


def build_mirror_side(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.mirror_side",
        generator_params={},
        wording=Wording(
            prompt=(
                "A picture is {width} squares across with a line of symmetry down the middle. "
                "On the left, a star is in column {column}. Which column is its matching star in, on the right?"
            ),
            say=(
                "A picture is {width} squares across with a line of symmetry down the middle. "
                "On the left, a star is in column {column}. Which column is its matching star in, on the right?"
            ),
            success="Yes! The mirror puts it as far from the middle on the other side.",
            wrong="No, a mirror puts it the same way from the middle, on the other side.",
            reveal="The matching star is in column {answer}.",
        ),
    )


def build_which_rhythm(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.which_rhythm",
        generator_params={},
        wording=Wording(
            prompt="A rhythm has {steps} steps. The beats are switched on at {listed}. Which rhythm is that?",
            say="A rhythm has {steps} steps. Which rhythm has its beats where it says?",
            success="Yes! The beats are on those steps.",
            wrong="No, check which steps have a beat.",
            reveal="It is {said_right}.",
        ),
    )


GENERATORS: tuple[Generator, ...] = (
    RobotGridGenerator(),
    BeatTapGenerator(),
    SteadyBeatGenerator(),
    ToneCompareGenerator(),
    ToneWordsGenerator(),
    MirrorSideGenerator(),
    WhichRhythmGenerator(),
)

BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    Mode.STEER_ROBOT: build_steer_robot,
    Mode.ROBOT_COMMANDS: build_robot_commands,
    Mode.ROBOT_ENDS: build_robot_ends,
    Mode.ROBOT_WHERE: build_robot_where,
    Mode.TAP_BEAT: build_tap_beat,
    Mode.WHICH_STEADY: build_which_steady,
    Mode.HEAR_HIGHER: build_hear_higher,
    Mode.WHICH_HIGHER: build_which_higher,
    Mode.HEAR_LOUDER: build_hear_louder,
    Mode.WHICH_LOUDER: build_which_louder,
    Mode.MIRROR_SIDE: build_mirror_side,
    Mode.WHICH_RHYTHM: build_which_rhythm,
}
