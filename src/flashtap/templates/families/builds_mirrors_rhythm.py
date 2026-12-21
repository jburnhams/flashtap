"""Native template generators and builders for Charts, Mirrors & Rhythm.

Migrates four interactive `verifier_check` modes off `flashtap.legacy`:
- `make_tally`, `make_pictogram` -> `flashtap.chart_build@1` (`build_chart`, reusing `strata_python.exercises.check_counts`)
- `make_mirror` -> `flashtap.stamp_mirror@1` (`stamp_grid`, reusing `strata_python.exercises.check_symmetry` and `mirror`)
- `copy_rhythm` -> `flashtap.step_rhythm@1` (`step_pattern`, distractor reasons matching `flashtap.kinds.rhythm`)
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict, check_counts, check_symmetry
from strata_python.exercises import mirror as reflect_grid
from strata_python.templates import (
    BuiltRound,
    CurriculumSpec,
    EmptyModel,
    Generator,
    GeneratorSpec,
    IconRef,
    InputBinding,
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
from flashtap.mechanics import ChartCategory, ChartPicture, Mechanic, Mode, QRole, SequencerPicture, StampPicture
from flashtap.templates import helpers
from flashtap.templates.domains import charts
from flashtap.templates.domains.counting import word
from flashtap.templates.registry import strip_icon_prefix
from flashtap.templates.seed import canonical_skill, scaffolding

_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}
_MIRROR_HELP_KEY = "mirror_helps"
_MIRROR_FINISH_KEY = "finish"
_CHART_PLACEHOLDERS = frozenset({"n", "word_n", "counts_said"})
_MIRROR_PLACEHOLDERS = frozenset({"where"})
_RHYTHM_PLACEHOLDERS = frozenset({"told"})


def _pick_text(text: Text, variant: str) -> str:
    if isinstance(text, dict):
        return text[variant] if variant in text else next(iter(text.values()), "")
    return text


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _template_base(
    mode: Mode,
    *,
    generator_ref: str,
    generator_params: dict[str, Any],
    inputs: dict[str, InputBinding],
    wording: Wording,
) -> RoundTemplate:
    tpl = rounds.TEMPLATES[mode]
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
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
            params={"top": lv.top},
            traps=(),
        )
        for idx, lv in enumerate(tpl.levels)
    )
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="practice",
        title=tpl.name,
        description=tpl.description,
        icon=IconRef(picture=strip_icon_prefix(rounds.PICTURES[mode]), look="early"),
        area=tpl.mechanic.value,
        curriculum=CurriculumSpec(
            skills=skills,
            dynamic_skills=False,
            scales=(),
            misconceptions=(),
            transfer_for=(),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage=tpl.mechanic.value, exposure=None, prompt_modality="spoken_and_text"),
            interaction=tpl.mechanic.value,
            scoring="verifier_check",
            option_renderer=None,
        ),
        inputs=inputs,
        generator=GeneratorSpec(ref=generator_ref, version=1, params=generator_params, data={}),
        wording=wording,
        steps=steps,
        scheduling=SchedulingSpec(
            band_override=None,
            wait_on_skills=(),
            requires_audio_clips=False,
            manual_choices=None,
        ),
        extensions={},
    )


def _said_counts(counts: tuple[int, ...], things: list[tuple[str, str]]) -> str:
    return ", ".join(f"{n} {one if n == 1 else many}" for n, (one, many) in zip(counts, things, strict=True))


def _parse_counts(response: Mapping[str, Any]) -> list[int] | None:
    raw_counts = response.get("counts")
    if isinstance(raw_counts, list):
        parsed: list[int] = []
        for item in cast("list[Any]", raw_counts):
            if isinstance(item, bool):
                return None
            try:
                parsed.append(int(item))
            except (TypeError, ValueError):
                return None
        return parsed
    chosen = _response_option(response)
    if chosen is None or not chosen.strip():
        return None
    try:
        return [int(part) for part in chosen.split(",")]
    except ValueError:
        return None


def _rows_to_strings(grid: list[list[bool]]) -> list[str]:
    return ["".join("#" if cell else "." for cell in row) for row in grid]


def _parse_grid(response: Mapping[str, Any]) -> list[list[bool]] | None:
    raw_grid = response.get("grid")
    if isinstance(raw_grid, list):
        grid: list[list[bool]] = []
        for row in cast("list[Any]", raw_grid):
            if not isinstance(row, list):
                return None
            grid.append([bool(cell) for cell in cast("list[Any]", row)])
        return grid
    chosen = _response_option(response)
    if chosen is None or not chosen:
        return None
    rows = chosen.split("/")
    if any(not row or any(ch not in "#." for ch in row) for row in rows):
        return None
    return [[ch == "#" for ch in row] for row in rows]


def _valid_pattern(pattern: str, rows: int, steps: int) -> bool:
    parts = pattern.split("/")
    return len(parts) == rows and all(len(part) == steps and set(part) <= {"#", "."} for part in parts)


def _differs_by_one_move(a: str, b: str) -> bool:
    return a.count("#") == b.count("#") and sum(x != y for x, y in zip(a, b, strict=True)) == 2


class ChartBuildParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["tally", "pictogram"]
    top: int | None = None


class ChartBuildGenerator:
    """Native generator for `make_tally` and `make_pictogram` over `ChartBuilder`."""

    ref = "flashtap.chart_build"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ChartBuildParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.BUILD_CHART.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"verifier_check"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return _CHART_PLACEHOLDERS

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
        p = cast("ChartBuildParams", params)
        things: list[tuple[str, str]] | None = None
        if p.kind == "tally":
            high = helpers.TALLY_TO_30 if p.top is None else p.top
            n = rng.randint(1, high)
            answer = str(n)
            fields = {"n": answer, "word_n": word(n), "counts_said": ""}
            chart = ChartPicture(
                title="Tally",
                look="tally",
                categories=[ChartCategory(id="tally", label="Tally")],
                max=high,
            )
            mode = Mode.MAKE_TALLY
            target_counts = [n]
        else:
            rows, most = helpers.BUILD_SHAPES[rng.choice(list(helpers.BUILD_SHAPES)) if p.top is None else p.top]
            pics = charts.things(rng, rows)
            things = [(pic.title_singular.lower(), pic.title_plural.lower()) for pic in pics]
            target = tuple(rng.randint(1, most) for _ in range(rows))
            answer = helpers.counts_id(target)
            fields = {"n": "", "word_n": "", "counts_said": _said_counts(target, things)}
            chart = ChartPicture(
                title="Our pictogram",
                look="pictogram",
                categories=[
                    ChartCategory(id=pic.id, label=pic.title_plural.capitalize(), picture=pic.id) for pic in pics
                ],
                max=most,
            )
            mode = Mode.MAKE_PICTOGRAM
            target_counts = list(target)
        prompt_text = _pick_text(wording.prompt, p.kind).format(**fields)
        say_text = _pick_text(wording.say, p.kind).format(**fields)
        key: dict[str, Any] = {
            "kind": p.kind,
            "answer": answer,
            "target_counts": target_counts,
            "max": chart.max,
        }
        if things is not None:
            key["things"] = [[one, many] for one, many in things]
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            answer=answer,
            key=key,
            stimulus={
                "mode": mode.value,
                "mechanic": Mechanic.BUILD_CHART.value,
                "chart": chart.model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        counts = _parse_counts(response)
        if counts is None:
            return Verdict(False, 0.0, reason="invalid_counts")
        target_counts = [int(x) for x in cast("list[Any]", key["target_counts"])]
        got = {str(i): val for i, val in enumerate(counts)}
        target = {str(i): val for i, val in enumerate(target_counts)}
        verdict = check_counts(got, target)
        if verdict.correct:
            return verdict
        if verdict.reason in ("missing_category", "extra_category"):
            return verdict
        if key.get("kind") == "tally" and len(counts) == 1 and len(target_counts) == 1:
            n = target_counts[0]
            gates = n // 5 + n % 5
            if counts[0] == gates and gates != n:
                return Verdict(False, verdict.score, reason=dx.GATES_COUNTED)
            return Verdict(False, verdict.score, reason=dx.NEAR_NUMBER if abs(counts[0] - n) == 1 else dx.RANDOM)
        if verdict.reason == "swapped":
            return Verdict(False, verdict.score, reason=dx.ROWS_SWAPPED)
        if verdict.reason == "off_by_one":
            return Verdict(False, verdict.score, reason=dx.ONE_ROW_OFF)
        return Verdict(False, verdict.score, reason=dx.RANDOM)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        answer = str(key["answer"])
        target = [int(x) for x in cast("list[Any]", key["target_counts"])]
        off = [target[0] + 1 if target[0] < int(key["max"]) else target[0] - 1, *target[1:]]
        near_reason = dx.NEAR_NUMBER if key.get("kind") == "tally" else dx.ONE_ROW_OFF
        traps: list[TrapResponse] = [TrapResponse(response={"counts": off}, misconception=near_reason)]
        if key.get("kind") == "tally":
            gates = target[0] // 5 + target[0] % 5
            if gates != target[0]:
                traps.append(TrapResponse(response={"counts": [gates]}, misconception=dx.GATES_COUNTED))
        return SampleResponses(
            valid=({"counts": target}, {"option_id": answer}, {"option": answer}),
            invalid=({"counts": off}, {"option_id": "invalid"}),
            traps=tuple(traps),
        )


class StampMirrorParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None


class StampMirrorGenerator:
    """Native generator for `make_mirror` over `StampGrid`."""

    ref = "flashtap.stamp_mirror"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return StampMirrorParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.STAMP_GRID.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"verifier_check"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return _MIRROR_PLACEHOLDERS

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
        p = cast("StampMirrorParams", params)
        level_step = (
            rng.choice((helpers.MIRROR_HELPS, helpers.FINISH_SMALL, helpers.FINISH_LARGE)) if p.top is None else p.top
        )
        vertical = level_step != helpers.FINISH_LARGE or rng.random() < 0.5
        axis: Literal["vertical", "horizontal"] = "vertical" if vertical else "horizontal"
        rows, columns = (2, 4) if level_step != helpers.FINISH_LARGE else ((3, 4) if vertical else (4, 3))
        half_rows, half_columns = (rows, columns // 2) if vertical else (rows // 2, columns)
        given = [[rng.random() < 0.5 for _ in range(half_columns)] for _ in range(half_rows)]
        if not any(cell for row in given for cell in row):
            given = [[True for _ in range(half_columns)], *given[1:]]
        picture, label = rng.choice(helpers.MIRROR_STAMPS)
        reflected = [[bool(cell) for cell in row] for row in reflect_grid(given, axis)]
        if vertical:
            target_grid = [a + b for a, b in zip(given, reflected, strict=True)]
            copied_grid = [a + a for a in given]
        else:
            target_grid = [*given, *reflected]
            copied_grid = [*given, *given]
        target_rows = _rows_to_strings(target_grid)
        answer = helpers.grid_id(target_rows)
        where = "down the middle" if vertical else "across the middle"
        empty = ["." * columns] * rows
        keep = _rows_to_strings(given)
        mirror_helps = level_step == helpers.MIRROR_HELPS
        if mirror_helps:
            variant = _MIRROR_HELP_KEY
            start = empty
            shown_target = target_rows
        else:
            variant = _MIRROR_FINISH_KEY
            start = (
                [row + "." * (columns - half_columns) for row in keep]
                if vertical
                else [*keep, *empty[: rows - half_rows]]
            )
            shown_target = []
        prompt_text = _pick_text(wording.prompt, variant).format(where=where)
        say_text = _pick_text(wording.say, variant).format(where=where)
        stamps = StampPicture(
            title="Your picture",
            rows=rows,
            columns=columns,
            stamp=picture,
            label=label,
            mirror=axis if mirror_helps else None,
            start=start,
            target=shown_target,
        )
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            answer=answer,
            key={
                "answer": answer,
                "target_grid": target_grid,
                "copied_grid": copied_grid,
                "mirror_helps": mirror_helps,
                "axis": axis,
                "rows": rows,
                "columns": columns,
            },
            stimulus={
                "mode": Mode.MAKE_MIRROR.value,
                "mechanic": Mechanic.STAMP_GRID.value,
                "stamps": stamps.model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        got_grid = _parse_grid(response)
        if got_grid is None:
            return Verdict(False, 0.0, reason="invalid_grid")
        rows = int(key["rows"])
        columns = int(key["columns"])
        if len(got_grid) != rows or any(len(row) != columns for row in got_grid):
            return Verdict(False, 0.0, reason="wrong_shape")
        target_grid = [[bool(cell) for cell in row] for row in cast("list[list[Any]]", key["target_grid"])]
        if got_grid == target_grid:
            return Verdict(True, 1.0)
        axis: Literal["vertical", "horizontal"] = "vertical" if key.get("axis") == "vertical" else "horizontal"
        sym = check_symmetry(got_grid, axis)
        mirror_helps = bool(key.get("mirror_helps"))
        copied_grid = [[bool(cell) for cell in row] for row in cast("list[list[Any]]", key["copied_grid"])]
        score = sym.score if not sym.correct else 0.0
        if not mirror_helps and got_grid == copied_grid:
            return Verdict(False, score, reason=dx.MIRROR_COPIED)
        off = sum(a != b for ra, rb in zip(got_grid, target_grid, strict=True) for a, b in zip(ra, rb, strict=True))
        want_off = 2 if mirror_helps else 1
        return Verdict(False, score, reason=dx.ONE_CELL_OFF if off == want_off else dx.RANDOM)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        answer = str(key["answer"])
        target = [[bool(cell) for cell in row] for row in cast("list[list[Any]]", key["target_grid"])]
        flipped = [list(row) for row in target]
        flipped[0][0] = not flipped[0][0]
        traps: list[TrapResponse] = []
        if not key.get("mirror_helps"):
            copied = [[bool(cell) for cell in row] for row in cast("list[list[Any]]", key["copied_grid"])]
            if copied != target:
                traps.append(TrapResponse(response={"grid": copied}, misconception=dx.MIRROR_COPIED))
        return SampleResponses(
            valid=({"grid": target}, {"option_id": answer}, {"option": answer}),
            invalid=({"grid": flipped}, {"option_id": "invalid"}),
            traps=tuple(traps),
        )


class StepRhythmParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None


class StepRhythmGenerator:
    """Native generator for `copy_rhythm` over `StepSequencer`."""

    ref = "flashtap.step_rhythm"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return StepRhythmParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.STEP_PATTERN.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"verifier_check"})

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
        del ctx, data, step
        p = cast("StepRhythmParams", params)
        rows, steps = helpers.RHYTHM_SHAPES[rng.choice(list(helpers.RHYTHM_SHAPES)) if p.top is None else p.top]
        while True:
            target = ["".join(rng.choice("#.") for _ in range(steps)) for _ in range(rows)]
            beats = sum(row.count("#") for row in target)
            if 1 <= beats < rows * steps:
                break
        answer = "/".join(target)
        told = (
            "; ".join(f"{helpers.RHYTHM_ROWS[i].label}: {_said_row(row)}" for i, row in enumerate(target))
            if rows > 1
            else _said_row(target[0])
        )
        prompt_text = _pick_text(wording.prompt, "default").format(told=told)
        say_text = _pick_text(wording.say, "default").format(told=told)
        sequencer = SequencerPicture(
            title="Make a rhythm", rows=list(helpers.RHYTHM_ROWS[:rows]), steps=steps, target=target
        )
        return BuiltRound(
            prompt=prompt_text,
            say=say_text,
            answer=answer,
            key={
                "target_pattern": answer,
                "rows": rows,
                "steps": steps,
            },
            stimulus={
                "mode": Mode.COPY_RHYTHM.value,
                "mechanic": Mechanic.STEP_PATTERN.value,
                "sequencer": sequencer.model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        raw_pattern = response.get("pattern")
        chosen = raw_pattern if isinstance(raw_pattern, str) else _response_option(response)
        if chosen is None:
            return Verdict(False, 0.0, reason="wrong_pattern")
        target = str(key["target_pattern"])
        rows = int(key["rows"])
        steps = int(key["steps"])
        if not _valid_pattern(chosen, rows, steps):
            return Verdict(False, 0.0, reason="wrong_pattern")
        if chosen == target:
            return Verdict(True, 1.0)
        reason = dx.BEAT_MOVED if _differs_by_one_move(chosen.replace("/", ""), target.replace("/", "")) else dx.RANDOM
        return Verdict(False, 0.0, reason=reason)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        pat = str(key["target_pattern"])
        flipped_first = ("." if pat[0] == "#" else "#") + pat[1:]
        chars = list(pat)
        on_idx = next(i for i, ch in enumerate(chars) if ch == "#")
        off_idx = next(i for i, ch in enumerate(chars) if ch == ".")
        chars[on_idx], chars[off_idx] = ".", "#"
        moved = "".join(chars)
        return SampleResponses(
            valid=({"pattern": pat}, {"option_id": pat}, {"option": pat}),
            invalid=({"pattern": flipped_first}, {"option_id": "invalid"}),
            traps=(TrapResponse(response={"pattern": moved}, misconception=dx.BEAT_MOVED),),
        )


def _said_row(row: str) -> str:
    return ", ".join("tap" if ch == "#" else "rest" for ch in row)


def build_make_tally(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.chart_build",
        generator_params={"kind": "tally"},
        inputs={"items": InputBinding(source="procedural")},
        wording=Wording(
            prompt="Make a tally of {n}.",
            say="Make a tally of {word_n}. Add one stroke at a time.",
        ),
    )


def build_make_pictogram(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.chart_build",
        generator_params={"kind": "pictogram"},
        inputs={
            "items": InputBinding(source="procedural"),
            "pictures": InputBinding(source="etch", look="early"),
        },
        wording=Wording(
            prompt="Make a pictogram: {counts_said}.",
            say="Make the pictogram. Add one picture for each one.",
        ),
    )


def build_make_mirror(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.stamp_mirror",
        generator_params={},
        inputs={
            "items": InputBinding(source="procedural"),
            "pictures": InputBinding(source="etch", look="early"),
        },
        wording=Wording(
            prompt={
                _MIRROR_HELP_KEY: "Copy the picture. The mirror {where} stamps both sides.",
                _MIRROR_FINISH_KEY: "Finish the picture so it is the same each side of the line {where}.",
            },
            say={
                _MIRROR_HELP_KEY: "Copy the picture. The mirror {where} stamps both sides.",
                _MIRROR_FINISH_KEY: "Finish the picture so it is the same each side of the line {where}.",
            },
        ),
    )


def build_copy_rhythm(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        generator_ref="flashtap.step_rhythm",
        generator_params={},
        inputs={"items": InputBinding(source="procedural")},
        wording=Wording(
            prompt="Switch on the beats to make this rhythm: {told}.",
            say="Switch on the beats to make the rhythm.",
        ),
    )


GENERATORS: tuple[Generator, ...] = (
    ChartBuildGenerator(),
    StampMirrorGenerator(),
    StepRhythmGenerator(),
)

BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    Mode.MAKE_TALLY: build_make_tally,
    Mode.MAKE_PICTOGRAM: build_make_pictogram,
    Mode.MAKE_MIRROR: build_make_mirror,
    Mode.COPY_RHYTHM: build_copy_rhythm,
}
