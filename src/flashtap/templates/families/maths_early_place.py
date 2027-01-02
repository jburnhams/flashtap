"""Native template generators and builders for early maths, calculation, equations, counting, and place value.

Migrates 36 modes across six generators:
- `flashtap.structured_maths@1` (`select_one`, `option_match`): `ten_frame`, `rekenrek`, `number_bond`, `tens_ones`,
  `number_line`, `groups_of`, `blocks_for_number`, `line_for_number`, `groups_sum`, `tally_for_number`.
- `flashtap.calculation@1` (`select_one`, `option_match`): `more_fewer`, `bonds_5`, `bonds_10`, `doubles`, `odd_even`,
  `add`, `take_away`.
- `flashtap.equations@1` (`select_one`, `option_match`): `sign`, `which_true`, `sum_gap`, `ten_more`.
- `flashtap.counting_sequence@1` (`fill_missing`/`select_one`, `option_match`): `count_on`, `count_steps`,
  `number_words`.
- `flashtap.early_quantity@1` (`select_one`, `option_match`): `match_number`, `how_many_more`, `count_none`,
  `two_parts`, `five_and`, `same_number_group`, `same_number`.
- `flashtap.arrangement_maths@1` (`give_n`/`sequence`/`match_pairs`, `arrangement_match`): `give`, `number_card`,
  `order`, `frames_and_numbers`, `number_twins`.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Mapping
from typing import Any, Literal, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict, check_labels, check_order, check_pairs
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)

from flashtap import kinds, rounds
from flashtap.kinds import Body
from flashtap.mechanics import PLATE_HOLDS, Mechanic, Mode, unsolved
from flashtap.templates import helpers
from flashtap.templates.domains import calculation, counting, early, equations, place, quantity, starter, structured
from flashtap.templates.registry import normalize_show, picture_or_none

StructuredVariant = Literal[
    "ten_frame",
    "rekenrek",
    "number_bond",
    "tens_ones",
    "number_line",
    "groups_of",
    "blocks_for_number",
    "line_for_number",
    "groups_sum",
    "tally_for_number",
]
CalculationVariant = Literal[
    "more_fewer",
    "bonds_5",
    "bonds_10",
    "doubles",
    "odd_even",
    "add",
    "take_away",
    "more_or_same",
    "pairs_5",
    "pairs_10",
    "double_what",
    "find_even",
    "add_missing",
    "take_missing",
]
EquationVariant = Literal[
    "sign",
    "which_true",
    "sum_gap",
    "ten_more",
    "sign_words",
    "make_balance",
    "gap_filled",
    "ten_apart",
]
CountingVariant = Literal[
    "count_on",
    "count_steps",
    "number_words",
    "next_number",
    "count_groups",
    "word_to_number",
]
EarlyQuantityVariant = Literal[
    "match_number",
    "how_many_more",
    "count_none",
    "two_parts",
    "five_and",
    "same_number_group",
    "same_number",
    "empty_frame",
    "which_bond",
    "five_frame",
    "same_or_more",
    "frame_for_number",
    "frame_needs",
    "same_letter",
]
ArrangementVariant = Literal[
    "give",
    "number_card",
    "order",
    "frames_and_numbers",
    "number_twins",
    "capitals",
    "sort_sounds",
    "colour_box",
    "shape_box",
    "letter_box",
    "first_sounds",
    "picture_twins",
    "colour_twins",
    "shape_twins",
    "letter_twins",
]


def _plain_body(fn: Callable[[random.Random, int], Body]) -> Callable[[random.Random, int, int | None], Body]:
    return lambda rng, choices, _top: fn(rng, choices)


_RAW_ICON_PREFIX_RE = re.compile(r"(?i)(?<![a-z0-9])(?:noto|lucide):")

_STRUCTURED_BUILDERS: Mapping[StructuredVariant, Callable[[random.Random, int, int | None], Body]] = {
    "ten_frame": structured.ten_frame_count,
    "rekenrek": structured.rekenrek_count,
    "number_bond": structured.number_bond,
    "tens_ones": structured.tens_ones,
    "number_line": structured.number_line,
    "groups_of": structured.groups_of,
    "blocks_for_number": structured.blocks_for_number,
    "line_for_number": structured.line_for_number,
    "groups_sum": structured.groups_sum,
    "tally_for_number": structured.tally_for_number,
}
# `add`, `take_away` and `doubles` take a size of their own (`most`), so `CalculationGenerator` calls them itself.
_CALCULATION_BUILDERS: Mapping[CalculationVariant, Callable[[random.Random, int, int | None], Body]] = {
    "more_fewer": calculation.more_fewer,
    "bonds_5": calculation.bonds_5,
    "bonds_10": calculation.bonds_10,
    "odd_even": calculation.odd_even,
    "more_or_same": _plain_body(calculation.more_or_same),
    "pairs_5": calculation.pairs_5,
    "pairs_10": calculation.pairs_10,
    "double_what": _plain_body(calculation.double_what),
    "find_even": _plain_body(calculation.find_even),
    "add_missing": calculation.add_missing,
    "take_missing": calculation.take_missing,
}
_FAIR_CALCULATION: Mapping[str, Callable[..., Body]] = {
    "bonds_5": calculation.bonds_5,
    "bonds_10": calculation.bonds_10,
    "pairs_5": calculation.pairs_5,
    "pairs_10": calculation.pairs_10,
}
_EQUATION_BUILDERS: Mapping[EquationVariant, Callable[[random.Random, int, int | None], Body]] = {
    "sign": equations.sign,
    "which_true": equations.true_sentence,
    "sum_gap": equations.sum_gap,
    "ten_more": equations.ten_more,
    "sign_words": _plain_body(equations.sign_words),
    "make_balance": equations.make_balance,
    "gap_filled": _plain_body(equations.gap_filled),
    "ten_apart": _plain_body(equations.ten_apart),
}
_COUNTING_BUILDERS: Mapping[CountingVariant, Callable[[random.Random, int, int | None], Body]] = {
    "count_on": counting.count_on,
    "count_steps": counting.count_steps,
    "number_words": counting.number_words,
    "next_number": counting.next_number,
    "count_groups": _plain_body(counting.count_groups),
    "word_to_number": counting.word_to_number,
}
_EARLY_QUANTITY_BUILDERS: Mapping[EarlyQuantityVariant, Callable[[random.Random, int, int | None], Body]] = {
    "match_number": quantity.match_number,
    "how_many_more": quantity.how_many_more,
    "count_none": early.count_none,
    "two_parts": early.two_parts,
    "five_and": early.five_and,
    "same_number_group": early.same_number,
    "same_number": starter.same_number,
    "empty_frame": _plain_body(early.empty_frame),
    "which_bond": early.which_bond,
    "five_frame": _plain_body(early.five_frame),
    "same_or_more": _plain_body(early.same_or_more),
    "frame_for_number": quantity.frame_for_number,
    "frame_needs": _plain_body(quantity.frame_needs),
    "same_letter": _plain_body(starter.same_letter),
}
_ARRANGEMENT_BUILDERS: Mapping[ArrangementVariant, Callable[[random.Random, int, int | None], Body]] = {
    "give": place.give,
    "number_card": place.number_card,
    "order": place.order,
    "frames_and_numbers": quantity.frames_and_numbers,
    "number_twins": starter.number_twins,
    "capitals": _plain_body(place.capitals),
    "sort_sounds": _plain_body(place.sort_sounds),
    "colour_box": place.colour_box,
    "shape_box": _plain_body(place.shape_box),
    "letter_box": _plain_body(place.letter_box),
    "first_sounds": place.first_sounds,
    "picture_twins": _plain_body(starter.picture_twins),
    "colour_twins": _plain_body(starter.colour_twins),
    "shape_twins": _plain_body(starter.shape_twins),
    "letter_twins": _plain_body(starter.letter_twins),
}

_DRAWING_OPTION_VARIANTS = frozenset({"blocks_for_number", "line_for_number", "tally_for_number"})
_MULTI_PICTURE_OPTION_MODES = frozenset({"more_fewer", "match_number", "same_number_group"})
_BLANK_LABEL_MODES = frozenset({"same_number_group"})


# The variants each param below changes. Another variant refuses it, so it is never dropped without a word.
_FAIR = frozenset(
    {
        "ten_frame",
        "number_bond",
        "bonds_5",
        "doubles",
        "bonds_10",
        "pairs_5",
        "pairs_10",
        "count_steps",
        "count_on",
        "add",
        "take_away",
    }
)
_ONLY_TEN = frozenset({"bonds_10", "pairs_10"})
_SMALL = frozenset({"add", "take_away"})
_COUNT_STEPS = frozenset({"count_steps"})
_COUNT_ON = frozenset({"count_on"})
_GIVE = frozenset({"give"})


def _fair_field() -> Any:
    return Field(
        default=False,
        description=(
            "No tile can be ruled out without the maths. Bonds: none is the part shown, the whole or more, and the answer is no more often the middle tile. Ten frame: the same. Pairs: no "
            "two wrong tiles are one pair turned round. Count in steps: every tile is a multiple of the step. Add and "
            "take away: the answer is no more often the biggest or smallest tile than any other. Only for "
            f"{', '.join(sorted(_FAIR))}."
        ),
    )


def _only_for(variant: str, name: str, variants: frozenset[str]) -> None:
    if variant not in variants:
        raise ValueError(f"{variant} takes no `{name}`: it is for {', '.join(sorted(variants))}.")


def _strip_all_icon_prefixes(raw: str) -> str:
    """Strip every `noto:` / `lucide:` prefix while preserving layout spaces (such as em-spaces) and markers."""
    return _RAW_ICON_PREFIX_RE.sub("", raw)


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


def _build_option_round(mode_value: str, mechanic: str, body: Body) -> BuiltRound:
    """Convert a `kinds.Body` with `options` into a `BuiltRound` without leaking answers or raw icon prefixes."""
    show_pic = picture_or_none(body.show)
    norm_show = normalize_show(body.show) if body.show else ""
    stimulus: dict[str, Any] = {"mode": mode_value, "mechanic": mechanic}
    if norm_show:
        stimulus["show"] = norm_show
        display_show = _strip_all_icon_prefixes(body.show)
        if display_show != norm_show:
            stimulus["show_display"] = display_show
    if body.drawing is not None:
        stimulus["drawing"] = body.drawing.model_dump(mode="json")
    if body.display is not None:
        stimulus["display"] = helpers.strip_display_prefixes(body.display.model_dump(mode="json"))
    if body.run:
        stimulus["run"] = list(body.run)
    option_drawings = {o.id: o.drawing.model_dump(mode="json") for o in body.options if o.drawing is not None}
    if option_drawings:
        stimulus["option_drawings"] = option_drawings
    is_multi_pic = mode_value in _MULTI_PICTURE_OPTION_MODES
    helpers.populate_option_media(
        stimulus,
        body.options,
        picture_or_none,
        include_pictures=not is_multi_pic,
        exclude_id=True,
        exclude_drawing=True,
        include_drawing_pics=True,
    )
    if is_multi_pic:
        stimulus["option_pictures"] = {o.id: _strip_all_icon_prefixes(o.picture) for o in body.options}
    blank_labels = mode_value in _BLANK_LABEL_MODES
    options = tuple(
        BuiltOption(
            id=o.id,
            label="" if blank_labels else (o.word or picture_or_none(o.picture) or ""),
            word=o.word,
            picture=picture_or_none(o.picture),
            correct=o.correct,
            feedback=o.feedback,
            distractor=o.distractor or None,
            reveal=o.reveal or None,
        )
        for o in body.options
    )
    return BuiltRound(
        prompt=body.prompt,
        say=body.say or body.prompt,
        lead=tuple(body.lead),
        hear=body.hear,
        pictures=(show_pic,) if show_pic is not None else (),
        options=options,
        answer=body.answer,
        key={
            "kind": "option",
            "option": body.answer,
            "distractors": {o.id: o.distractor for o in body.options if o.distractor},
        },
        stimulus=stimulus,
    )


def canonical_solution(key: Mapping[str, Any]) -> dict[str, str]:
    """Return one canonical `piece_id -> place_id` solution from an `arrangement_maths` key."""
    placement: dict[str, str] = {}
    used: set[str] = set()
    for plc in cast("list[dict[str, Any]]", key["places"]):
        holds = int(plc["holds"])
        takes = [str(pid) for pid in cast("list[Any]", plc["takes"])]
        for pid in [t for t in takes if t not in used][:holds]:
            placement[pid] = str(plc["id"])
            used.add(pid)
    return placement


class StructuredMathsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: StructuredVariant
    top: int | None = None
    fair: bool = _fair_field()
    most_part: int | None = Field(
        default=None,
        ge=1,
        description="The largest missing part, so a bigger whole comes in before a bigger answer. Only for number_bond.",
    )

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.most_part is not None:
            _only_for(self.variant, "most_part", frozenset({"number_bond"}))
        if self.fair:
            _only_for(self.variant, "fair", _FAIR)
            if self.top is not None and self.top < 2:
                raise ValueError("fair needs a top of 2 or more: a smaller whole has no two parts")
        return self


class StructuredMathsGenerator:
    """Native generator for the 10 structured representation rounds in `flashtap.kinds.structured`."""

    ref = "flashtap.structured_maths"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return StructuredMathsParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("StructuredMathsParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = (
            structured.number_bond(rng, choices, p.top, fair=p.fair, most_part=p.most_part)
            if p.variant == "number_bond"
            else structured.ten_frame_count(rng, choices, p.top, fair=True)
            if p.fair
            else _STRUCTURED_BUILDERS[p.variant](rng, choices, p.top)
        )
        return _build_option_round(p.variant, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        p = cast("StructuredMathsParams", params)
        # Drawn-option modes label tiles by ordinal position ("the first", "the second", ...),
        # so the verifier's answer-word cardinality equals the step's choice count (2 at step 0).
        if p.variant in _DRAWING_OPTION_VARIANTS:
            return step.choices or rounds.MIN_CHOICES
        if p.top is None:
            return None
        if p.variant == "ten_frame":
            return p.top
        if p.variant == "number_bond" and p.most_part is not None:
            return min(p.most_part, p.top - 1) if p.fair else min(p.most_part, p.top) + 1
        if p.variant in ("rekenrek", "number_bond"):
            return p.top + 1
        return None


class CalculationParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: CalculationVariant
    top: int | None = None
    fair: bool = _fair_field()
    only_ten: bool = Field(
        default=False, description="Every question makes 10, with no smaller total. Only for bonds_10 and pairs_10."
    )
    most: int | None = Field(
        default=None,
        ge=2,
        le=20,
        description="The largest total to add to, or number to take from, under the step's own limit. "
        "For doubles, the largest double. Only for add, take_away and doubles.",
    )
    most_second: int | None = Field(
        default=None, ge=1, le=9, description="The largest number added on or taken away. Only for add and take_away."
    )

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.fair:
            _only_for(self.variant, "fair", _FAIR)
        if self.only_ten:
            _only_for(self.variant, "only_ten", _ONLY_TEN)
        if self.most is not None:
            _only_for(self.variant, "most", _SMALL | {"doubles"})
        if self.most_second is not None:
            _only_for(self.variant, "most_second", _SMALL)
        return self


class CalculationGenerator:
    """Native generator for the 7 arithmetic and comparison rounds in `flashtap.kinds.calculation`."""

    ref = "flashtap.calculation"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return CalculationParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("CalculationParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        codes = range(calculation.NUMERALS_TO_20 + 1)
        if (
            p.variant in ("add", "take_away", "add_missing", "take_missing")
            and p.top is not None
            and p.top not in codes
        ):
            # `top` is a code here, not the largest number: 10 used to mean "to 20" without a word.
            raise ValueError(
                f"{p.variant}: `top` is 0 (pictures to 5), 1 (pictures to 10), 2 (numerals to 10) or 3 (numerals to 20), not {p.top}."
            )
        if p.only_ten:
            make = calculation.bonds_10 if p.variant == "bonds_10" else calculation.pairs_10
            body = make(rng, choices, p.top, fair=p.fair, only_ten=True)
        elif p.variant in _SMALL:
            sum_of = calculation.add if p.variant == "add" else calculation.take_away
            body = sum_of(rng, choices, p.top, fair=p.fair, most=p.most, most_second=p.most_second)
        elif p.variant == "doubles":
            body = calculation.doubles(rng, choices, p.top, fair=p.fair, most=p.most)
        elif p.fair:
            body = _FAIR_CALCULATION[p.variant](rng, choices, p.top, fair=True)
        else:
            body = _CALCULATION_BUILDERS[p.variant](rng, choices, p.top)
        return _build_option_round(p.variant, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("CalculationParams", params)
        if p.variant == "odd_even":
            return 2
        if p.variant == "more_or_same":
            return 3
        return None


class EquationsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: EquationVariant
    top: int | None = None


class EquationsGenerator:
    """Native generator for the 4 equation and place-value comparison rounds in `flashtap.kinds.equations`."""

    ref = "flashtap.equations"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return EquationsParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("EquationsParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _EQUATION_BUILDERS[p.variant](rng, choices, p.top)
        return _build_option_round(p.variant, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        p = cast("EquationsParams", params)
        if p.variant == "sign":
            if p.top == equations.SIGN_TO_10 or (step.choices is not None and step.choices < 3):
                return 2
            return 3
        return None


class CountingSequenceParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: CountingVariant
    top: int | None = None
    fair: bool = _fair_field()
    most: int | None = Field(
        default=None,
        ge=8,
        le=100,
        description="The largest number in the run, so counting in a new step starts small. Never under one whole run (8 in 2s, 20 in 5s, 40 in 10s). For count_on, whole tens from 20. Only for count_steps and count_on.",
    )
    back: bool | None = Field(
        default=None,
        description="Always (true) or never (false) counted back; left out, only the mixed step is, half the time. Only for count_steps.",
    )
    at_end: bool = Field(
        default=False,
        description="The number missing is always the last of the run: what comes next. Only for count_on, and not with the ten missing (top 3).",
    )

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.fair:
            _only_for(self.variant, "fair", _FAIR)
        if self.back is not None:
            _only_for(self.variant, "back", _COUNT_STEPS)
        if self.most is not None:
            _only_for(self.variant, "most", _COUNT_STEPS | _COUNT_ON)
            if self.variant == "count_on" and (self.most < 20 or self.most % 10):
                raise ValueError("most for count_on is whole tens from 20: every run crosses a ten")
        if self.at_end:
            _only_for(self.variant, "at_end", _COUNT_ON)
            if self.top in (None, counting.THE_TEN):
                raise ValueError("at_end needs a top of 0, 1 or 2: the ten is missing from inside the run")
        return self


class CountingSequenceGenerator:
    """Native generator for the 3 counting-run and number-word rounds in `flashtap.kinds.counting`."""

    ref = "flashtap.counting_sequence"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return CountingSequenceParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.FILL_MISSING.value, Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("CountingSequenceParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        mechanic = (
            Mechanic.FILL_MISSING.value if p.variant in ("count_on", "count_steps") else Mechanic.SELECT_ONE.value
        )
        body = (
            counting.count_steps(rng, choices, p.top, fair=p.fair, most=p.most, back=p.back)
            if p.variant == "count_steps"
            else counting.count_on(rng, choices, p.top, fair=p.fair, most=p.most, at_end=p.at_end)
            if p.variant == "count_on"
            else _COUNTING_BUILDERS[p.variant](rng, choices, p.top)
        )
        return _build_option_round(p.variant, mechanic, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


class EarlyQuantityParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: EarlyQuantityVariant
    top: int | None = None
    none_share: float | None = Field(
        default=None,
        gt=0,
        lt=1,
        description="How often the frame is empty, as a share of rounds; half when left out. Only for count_none.",
    )
    plate: bool = Field(
        default=False,
        description=f"Things on a plate, or an empty one, in place of counters on a frame. Needs a `top` of {PLATE_HOLDS} at most. Only for count_none.",
    )

    @model_validator(mode="after")
    def _fits(self) -> Self:
        if self.none_share is not None:
            _only_for(self.variant, "none_share", frozenset({"count_none"}))
        if self.plate:
            _only_for(self.variant, "plate", frozenset({"count_none"}))
            if self.top is None or not 1 <= self.top <= PLATE_HOLDS:
                raise ValueError(f"plate needs a top from 1 to {PLATE_HOLDS}: more things do not fit on it")
        return self


class EarlyQuantityGenerator:
    """Native generator for early quantity, conservation, subitising, and numeral-matching `select_one` rounds."""

    ref = "flashtap.early_quantity"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return EarlyQuantityParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("EarlyQuantityParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = (
            early.count_none(rng, choices, p.top, none_share=p.none_share or 0.5, plate=p.plate)
            if p.variant == "count_none"
            else _EARLY_QUANTITY_BUILDERS[p.variant](rng, choices, p.top)
        )
        return _build_option_round(p.variant, Mechanic.SELECT_ONE.value, body)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("EarlyQuantityParams", params)
        if p.variant == "count_none":
            return (early.NONE_TO_10 if p.top is None else p.top) + 1
        if p.variant == "five_and":
            return (early.FIVE_TO_10 if p.top is None else p.top) - 5
        if p.variant == "how_many_more":
            return (quantity.MAKE_TEN if p.top is None else p.top) - 1
        if p.variant == "same_number" and p.top is not None:
            return p.top
        if p.variant == "empty_frame":
            return 1
        if p.variant == "same_or_more":
            return 3
        if p.variant == "five_frame":
            return 5
        if p.variant == "which_bond":
            return 6 if p.top is None else p.top - 2
        return None


class ArrangementMathsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: ArrangementVariant
    choices: int
    top: int | None = None
    cue: int | None = None
    least: int | None = Field(
        default=None,
        ge=1,
        description="The smallest number asked for, so a later step never asks less than an easier one. No more than `top` (5 without one). Only for give.",
    )

    @model_validator(mode="after")
    def _least_fits(self) -> ArrangementMathsParams:
        if self.least is not None:
            _only_for(self.variant, "least", _GIVE)
            most = place.GIVE_MOST if self.top is None else self.top
            if self.least > most:
                raise ValueError(f"least ({self.least}) is more than the most asked for ({most})")
        return self


class ArrangementMathsGenerator:
    """Native generator for maths and starter arrangement rounds (`give_n`, `sequence`, `match_pairs`, `sort`)."""

    ref = "flashtap.arrangement_maths"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ArrangementMathsParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset(
            {Mechanic.GIVE_N.value, Mechanic.SEQUENCE.value, Mechanic.MATCH_PAIRS.value, Mechanic.SORT.value}
        )

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"arrangement_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("ArrangementMathsParams", params)
        # A step's `choices` was ignored for the generator's: a step's own params still win over it.
        choices = p.choices if "choices" in step.params else step.choices or p.choices
        body = (
            place.give(rng, choices, p.top, least=p.least)
            if p.least is not None
            else _ARRANGEMENT_BUILDERS[p.variant](rng, choices, p.top)
        )
        if p.variant == "sort_sounds":
            body = kinds.words(body, p.cue)
        pieces = unsolved(rng, body.pieces, body.places)
        mechanic = rounds.TEMPLATES[Mode(p.variant)].mechanic.value
        stimulus: dict[str, Any] = {"mode": p.variant, "mechanic": mechanic}
        if body.show:
            stimulus["show"] = normalize_show(body.show)
        if body.miss:
            stimulus["miss"] = body.miss
        piece_drawings = {pc.id: pc.drawing.model_dump(mode="json") for pc in pieces if pc.drawing is not None}
        if piece_drawings:
            stimulus["piece_drawings"] = piece_drawings
        piece_pictures = {
            pc.id: pc.picture for pc in pieces if picture_or_none(pc.picture) is None and pc.picture != pc.word
        }
        if piece_pictures:
            stimulus["piece_pictures"] = piece_pictures
        place_pictures = {
            plc.id: plc.picture
            for plc in body.places
            if picture_or_none(plc.picture) is None and plc.picture != plc.word
        }
        if place_pictures:
            stimulus["place_pictures"] = place_pictures
        captions = {pc.id: pc.caption for pc in pieces if pc.caption}
        if captions:
            stimulus["captions"] = captions
        key: dict[str, Any] = {
            "kind": mechanic,
            "piece_ids": [pc.id for pc in pieces],
            "places": [{"id": plc.id, "takes": list(plc.takes), "holds": plc.holds} for plc in body.places],
        }
        if mechanic == Mechanic.SEQUENCE.value:
            key["expected_order"] = [plc.takes[0] for plc in body.places]
        elif mechanic == Mechanic.MATCH_PAIRS.value:
            key["expected_pairs"] = [[plc.takes[0], plc.id] for plc in body.places]
        elif mechanic == Mechanic.SORT.value and len(body.places) >= 2:
            key["expected_labels"] = {pid: plc.id for plc in body.places for pid in plc.takes}
        return BuiltRound(
            prompt=body.prompt,
            say=body.say or body.prompt,
            lead=tuple(body.lead),
            hear=body.hear,
            pieces=tuple(
                BuiltPiece(
                    id=pc.id,
                    label=pc.word or picture_or_none(pc.picture) or "",
                    word=pc.word,
                    picture=picture_or_none(pc.picture),
                )
                for pc in pieces
            ),
            places=tuple(
                BuiltPlace(
                    id=plc.id,
                    label=plc.word or picture_or_none(plc.picture) or "",
                    word=plc.word,
                    picture=picture_or_none(plc.picture),
                    takes=tuple(plc.takes),
                    holds=plc.holds,
                )
                for plc in body.places
            ),
            done_feedback=body.done_feedback,
            key=key,
            stimulus=stimulus,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        kind = str(key.get("kind", ""))
        if kind == Mechanic.SEQUENCE.value and isinstance(response.get("order"), (list, tuple)):
            placed = [str(item) for item in cast("list[Any] | tuple[Any, ...]", response["order"])]
            expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
            return check_order(placed, expected)
        if kind == Mechanic.MATCH_PAIRS.value and isinstance(response.get("pairs"), (list, tuple)):
            raw_pairs = cast("list[Any] | tuple[Any, ...]", response["pairs"])
            chosen: list[tuple[str, str]] = []
            for item in raw_pairs:
                if not isinstance(item, (list, tuple)) or len(cast("list[Any] | tuple[Any, ...]", item)) != 2:
                    return Verdict(False, 0.0, reason="invalid_pair")
                pair_seq = cast("list[Any] | tuple[Any, ...]", item)
                chosen.append((str(pair_seq[0]), str(pair_seq[1])))
            expected_pairs = [(str(a), str(b)) for a, b in cast("list[list[str]]", key["expected_pairs"])]
            return check_pairs(chosen, expected_pairs)
        raw_placement = response.get("placement")
        if not isinstance(raw_placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
        places_raw = cast("list[dict[str, Any]]", key["places"])
        place_ids = [str(plc["id"]) for plc in places_raw]
        piece_ids = set(cast("list[str]", key["piece_ids"]))
        if not set(placement) <= piece_ids or not set(placement.values()) <= set(place_ids):
            return Verdict(False, 0.0, reason="unknown_piece_or_place")
        if kind == Mechanic.SEQUENCE.value:
            expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
            by_place: dict[str, list[str]] = {pid: [] for pid in place_ids}
            for pc_id, plc_id in placement.items():
                by_place[plc_id].append(pc_id)
            if any(len(by_place[pid]) != 1 for pid in place_ids):
                reason = "missing" if len(placement) < len(expected) else "wrong_place"
                return Verdict(False, 0.0, reason=reason)
            return check_order([by_place[pid][0] for pid in place_ids], expected)
        if kind == Mechanic.MATCH_PAIRS.value:
            expected_pairs = [(str(a), str(b)) for a, b in cast("list[list[str]]", key["expected_pairs"])]
            return check_pairs(list(placement.items()), expected_pairs)
        if kind == Mechanic.SORT.value and "expected_labels" in key:
            expected_labels = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", key["expected_labels"]).items()}
            return check_labels(placement, expected_labels)
        for plc in places_raw:
            plc_id = str(plc["id"])
            holds = int(plc["holds"])
            takes = set(cast("list[str]", plc["takes"]))
            inside = [k for k, at in placement.items() if at == plc_id]
            if any(k not in takes for k in inside):
                return Verdict(False, 0.0, reason="wrong_place")
            if len(inside) < holds:
                return Verdict(False, 0.0, reason="too_few")
            if len(inside) > holds:
                return Verdict(False, 0.0, reason="too_many")
        return Verdict(True, 1.0)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        kind = str(key.get("kind", ""))
        canonical = canonical_solution(key)
        if kind == Mechanic.SEQUENCE.value:
            expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
            return SampleResponses(
                valid=({"placement": canonical}, {"order": expected}),
                invalid=({"placement": {}},),
                traps=(TrapResponse(response={"order": list(reversed(expected))}, misconception="reversed"),),
            )
        if kind == Mechanic.MATCH_PAIRS.value:
            expected_pairs = [(str(a), str(b)) for a, b in cast("list[list[str]]", key["expected_pairs"])]
            if len(expected_pairs) == 1:  # nothing to cross: the wrong answer is a piece that has no place
                paired, at = expected_pairs[0]
                wrong = {spare: at for spare in cast("list[str]", key["piece_ids"]) if spare != paired}
                crossed = dict(list(wrong.items())[:1])
                misconception = "extra"
            else:
                crossed = {
                    expected_pairs[0][0]: expected_pairs[1][1],
                    expected_pairs[1][0]: expected_pairs[0][1],
                    **dict(expected_pairs[2:]),
                }
                misconception = "crossed"
            return SampleResponses(
                valid=({"placement": canonical}, {"pairs": [list(pair) for pair in expected_pairs]}),
                invalid=({"placement": {}},),
                traps=(TrapResponse(response={"placement": crossed}, misconception=misconception),),
            )
        if kind == Mechanic.SORT.value and "expected_labels" in key:
            expected_labels = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", key["expected_labels"]).items()}
            groups = sorted(set(expected_labels.values()))
            first_in_a = next(pc for pc, g in expected_labels.items() if g == groups[0])
            first_in_b = next(pc for pc, g in expected_labels.items() if g == groups[1])
            swapped_labels = dict(expected_labels)
            swapped_labels[first_in_a], swapped_labels[first_in_b] = groups[1], groups[0]
            return SampleResponses(
                valid=({"placement": expected_labels},),
                invalid=({"placement": {}},),
                traps=(TrapResponse(response={"placement": swapped_labels}, misconception="swapped"),),
            )
        place_id = str(cast("list[dict[str, Any]]", key["places"])[0]["id"])
        all_in = {str(pid): place_id for pid in cast("list[str]", key["piece_ids"])}
        trap_reason = "wrong_place" if kind == Mechanic.SORT.value else "too_many"
        return SampleResponses(
            valid=({"placement": canonical},),
            invalid=({"placement": {}},),
            traps=(TrapResponse(response={"placement": all_in}, misconception=trap_reason),),
        )


GENERATORS: tuple[Generator, ...] = (
    StructuredMathsGenerator(),
    CalculationGenerator(),
    EquationsGenerator(),
    CountingSequenceGenerator(),
    EarlyQuantityGenerator(),
    ArrangementMathsGenerator(),
)
