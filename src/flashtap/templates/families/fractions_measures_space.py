"""Native template generators and builders for Fractions, Measures, Everyday, Position & Sizes.

Migrates 19 practice modes off `flashtap.legacy`:
- `flashtap.fraction_shape@1`: `halves`, `quarters`
- `flashtap.fraction_give@1`: `half_of`, `quarter_of` (`give_n`, `arrangement_match`)
- `flashtap.fair_share@1`: `fair_share`
- `flashtap.measure_pick@1`: `longer`, `heavier`, `fuller`
- `flashtap.money_pick@1`: `find_coin`, `worth_more`, `pay_exactly`
- `flashtap.solid_pick@1`: `shapes_3d`
- `flashtap.turn_pick@1`: `turns`
- `flashtap.pattern_next@1`: `what_next`
- `flashtap.row_position@1`: `next_to`, `left_right`, `hop`
- `flashtap.size_arrange@1`: `order_sizes`, `sort_in_two` (`sequence` / `sort`, `arrangement_match`, reusing
  `strata_python.exercises.check_order` and `check_labels`)
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from itertools import pairwise
from typing import Any, Literal, TypeVar, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict, check_labels, check_order
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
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
from strata_python.templates.model import ScaffoldingStage

from flashtap import distractors as dx
from flashtap import lexicon, rounds
from flashtap.kinds import Body
from flashtap.mechanics import (
    BalanceDown,
    BalanceDrawing,
    CoinsDrawing,
    Facing,
    FillDrawing,
    Fraction,
    FractionCut,
    FractionOutline,
    InvalidRound,
    LengthDrawing,
    LengthLook,
    Mechanic,
    Mode,
    MoneyDrawing,
    MoneyValue,
    Piece,
    Place,
    QRole,
    SolidDrawing,
    SolidShape,
    TurnDrawing,
    unsolved,
)
from flashtap.templates import helpers
from flashtap.templates.domains import everyday, fractions, measures, position, sizes
from flashtap.templates.registry import normalize_show, picture_or_none, strip_icon_prefix
from flashtap.templates.seed import canonical_skill

_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}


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


def _scaffolding(idx: int, total: int, *, heard: bool = False) -> ScaffoldingStage:
    if heard or (idx == total - 1 and total >= 3):
        return "stretch" if idx == total - 1 and total >= 4 else "independent"
    return "supported" if idx == 0 else "independent"


def _template_base(
    mode: Mode,
    *,
    area: str,
    stage: str,
    scoring: Literal["option_match", "arrangement_match"],
    option_renderer: str | None,
    generator_ref: str,
    generator_params: dict[str, Any],
    inputs: dict[str, InputBinding],
    use_count_param: bool = False,
) -> RoundTemplate:
    tpl = rounds.TEMPLATES[mode]
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    total = len(tpl.levels)
    steps: list[Step] = []
    for idx, lv in enumerate(tpl.levels):
        step_params: dict[str, Any] = {"top": lv.top}
        if use_count_param:
            step_params["count"] = lv.choices
        steps.append(
            Step(
                label=lv.says,
                scaffolding=_scaffolding(idx, total, heard=lv.heard),
                choices=None if scoring == "arrangement_match" else lv.choices,
                aids=StepAids(
                    read_aloud=tpl.read_aloud and not lv.unaided,
                    say_on_hover=(tpl.read_aloud or tpl.hover) and not lv.unaided,
                    hide_cue=lv.heard,
                    worked_example=False,
                ),
                params=step_params,
                traps=(),
            )
        )
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="transfer" if tpl.held_out else "practice",
        title=tpl.name,
        description=tpl.description,
        icon=IconRef(picture=strip_icon_prefix(rounds.PICTURES[mode]), look="early"),
        area=area,
        curriculum=CurriculumSpec(
            skills=skills,
            dynamic_skills=False,
            scales=(),
            misconceptions=(),
            transfer_for=(canonical_skill(primary),) if tpl.held_out else (),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage=stage, exposure=None, prompt_modality="spoken_and_text"),
            interaction=tpl.mechanic.value,
            scoring=scoring,
            option_renderer=option_renderer,
        ),
        inputs=inputs,
        generator=GeneratorSpec(ref=generator_ref, version=1, params=generator_params, data={}),
        wording=Wording(),
        steps=tuple(steps),
        scheduling=SchedulingSpec(
            band_override=None,
            wait_on_skills=(),
            requires_audio_clips=False,
            manual_choices=(
                None if scoring == "arrangement_match" else ManualChoices(min=rounds.MIN_CHOICES, max=tpl.most)
            ),
        ),
        extensions={},
    )


def _opt(
    opt_id: str,
    word: str,
    *,
    label: str | None = None,
    picture: str | None = None,
    correct: bool,
    feedback: str,
    distractor: str = "",
    reveal: str = "",
) -> BuiltOption:
    return BuiltOption(
        id=opt_id,
        label=word if label is None else label,
        word=word,
        picture=picture,
        correct=correct,
        feedback=feedback,
        distractor=None if correct else (distractor or None),
        reveal=(reveal or None) if correct else None,
    )


def _distractor_map(options: Sequence[BuiltOption]) -> dict[str, str]:
    return {o.id: o.distractor for o in options if o.distractor}


def _body_to_option_round(mode_value: str, body: Body, *, blank_labels: bool = False) -> BuiltRound:
    """Convert a `kinds.Body` with options into a `BuiltRound` matching `legacy_stimulus`."""
    show_pic = picture_or_none(body.show)
    stimulus: dict[str, Any] = {"mode": mode_value, "mechanic": Mechanic.SELECT_ONE.value}
    if body.show:
        norm_show = normalize_show(body.show)
        stimulus["show"] = norm_show
        if "  " in body.show:
            stimulus["show_display"] = "  ".join(strip_icon_prefix(part) for part in body.show.split("  "))
    if body.drawing is not None:
        stimulus["drawing"] = body.drawing.model_dump(mode="json")
    if body.fraction is not None:
        stimulus["fraction"] = body.fraction.model_dump(mode="json")
    if body.display is not None:
        stimulus["display"] = helpers.strip_display_prefixes(body.display.model_dump(mode="json"))
    option_drawings = {o.id: o.drawing.model_dump(mode="json") for o in body.options if o.drawing is not None}
    if option_drawings:
        stimulus["option_drawings"] = option_drawings
    option_fractions = {o.id: o.fraction.model_dump(mode="json") for o in body.options if o.fraction is not None}
    if option_fractions:
        stimulus["option_fractions"] = option_fractions
    option_groups = {o.id: o.group.model_dump(mode="json") for o in body.options if o.group is not None}
    if option_groups:
        stimulus["option_groups"] = option_groups
    non_asset_pics = {
        o.id: o.picture
        for o in body.options
        if o.fraction is None and picture_or_none(o.picture) is None and o.picture != o.word and o.picture != o.id
    }
    if non_asset_pics:
        stimulus["option_pictures"] = non_asset_pics
    drawing_pics = {o.id: o.picture for o in body.options if o.drawing is not None and o.picture != o.id}
    if drawing_pics:
        stimulus.setdefault("option_pictures", {}).update(drawing_pics)
    options = tuple(
        _opt(
            o.id,
            o.word,
            label="" if blank_labels else o.word,
            picture=picture_or_none(o.picture),
            correct=o.correct,
            feedback=o.feedback,
            distractor=o.distractor,
            reveal=o.reveal,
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
        key={"option": body.answer, "distractors": _distractor_map(options)},
        stimulus=stimulus,
    )


# ------------------------------------------------------------------------------------------------ fractions: shapes


def _fraction_id(f: Fraction) -> str:
    return f"{f.shape}_{f.parts}_{f.cut}_{'.'.join(map(str, f.shaded))}"


def _fraction_word(f: Fraction) -> str:
    size = "equal" if f.cut != "unequal" or f.parts == 1 else "unequal"
    return f"a {f.shape} cut in {f.parts} {size} part{'s' if f.parts > 1 else ''}, {len(f.shaded)} shaded"


def _fraction_said(f: Fraction) -> str:
    if f.cut == "unequal" and f.parts > 1:
        return "those parts are not the same size"
    words = fractions.fraction_words(len(f.shaded), f.parts)
    return "that’s none shaded" if words == "none" else f"that’s {words}"


def _cut_for(rng: random.Random, shape: FractionOutline, parts: int, top: int | None) -> FractionCut:
    if top == fractions.FIRST_SHAPES or shape == "circle":
        return "strips"
    able: list[FractionCut] = [
        c
        for c in fractions.EQUAL_CUTS
        if c in ("strips", "rows") or (c == "grid" and parts == 4) or (c == "diagonal" and parts in (2, 4))
    ]
    if shape == "triangle":
        able = ["strips", "grid"] if parts == 4 else ["strips"]
    return rng.choice(able)


def _wrong_shapes(rng: random.Random, answer: Fraction, choices: int, top: int | None) -> list[tuple[Fraction, str]]:
    n = answer.parts

    def shape() -> FractionOutline:
        return rng.choice(fractions.OUTLINES) if top in (fractions.MIXED_SHAPES, None) else answer.shape

    def equal(parts: int, shaded: int) -> Fraction:
        s = shape()
        return Fraction(shape=s, parts=parts, shaded=list(range(shaded)), cut=_cut_for(rng, s, parts, top))

    unequal = Fraction(shape=shape(), parts=n, shaded=[rng.randrange(n)], cut="unequal")
    others = [equal(4, 1), equal(2, 1), equal(3, 1), equal(n, n), equal(4, 3), equal(n, 0)]
    others = [f for f in others if (f.parts, len(f.shaded)) != (n, 1)]
    rng.shuffle(others)
    preferred = [(unequal, dx.UNEQUAL_PARTS), *((f, dx.OTHER_FRACTION) for f in others)]
    out: list[tuple[Fraction, str]] = []
    seen = {_fraction_id(answer)}
    for f, why in preferred:
        if len(out) == choices - 1:
            break
        fid = _fraction_id(f)
        if fid not in seen:
            seen.add(fid)
            out.append((f, why))
    return out


class FractionShapeParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    parts: Literal[2, 4]
    top: int | None = None
    variant: Literal["find", "name_half", "name_quarter"] = "find"


class FractionShapeGenerator:
    """Native generator for `halves` and `quarters` over `FractionShape` tiles."""

    ref = "flashtap.fraction_shape"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return FractionShapeParams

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

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("FractionShapeParams", params)
        if p.variant in ("name_half", "name_quarter"):
            return 2
        return 2 if p.top == fractions.FIRST_SHAPES else None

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
        p = cast("FractionShapeParams", params)
        choices = min(step.choices or rounds.MIN_CHOICES, fractions.MOST)
        if p.variant == "name_half":
            return _body_to_option_round(p.variant, fractions.name_half(rng, choices))
        if p.variant == "name_quarter":
            return _body_to_option_round(p.variant, fractions.name_quarter(rng, choices))
        outline = rng.choice(fractions.FIRST_OUTLINES if p.top == fractions.FIRST_SHAPES else fractions.OUTLINES)
        answer = Fraction(
            shape=outline,
            parts=p.parts,
            shaded=[rng.randrange(p.parts)],
            cut=_cut_for(rng, outline, p.parts, p.top),
        )
        name = fractions.fraction_words(1, p.parts).removeprefix("one ")
        shown = [(answer, ""), *_wrong_shapes(rng, answer, choices, p.top)]
        rng.shuffle(shown)
        prompt = f"Find the shape with {'half' if p.parts == 2 else 'a quarter'} shaded."
        options: list[BuiltOption] = []
        option_fractions: dict[str, dict[str, Any]] = {}
        for f, why in shown:
            fid = _fraction_id(f)
            is_right = f is answer
            option_fractions[fid] = f.model_dump(mode="json")
            options.append(
                _opt(
                    fid,
                    _fraction_word(f),
                    correct=is_right,
                    feedback=f"Yes! One {name} is shaded." if is_right else f"No, {_fraction_said(f)}.",
                    distractor=why,
                    reveal=f"The right one was one {name}.",
                )
            )
        answer_id = _fraction_id(answer)
        mode = Mode.HALVES if p.parts == 2 else Mode.QUARTERS
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": _distractor_map(options)},
            stimulus={
                "mode": mode.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "option_fractions": option_fractions,
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ fractions: give_n


class FractionGiveParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    parts: Literal[2, 4]
    top: int | None = None
    count: int | None = None


class FractionGiveGenerator:
    """Native generator for `half_of` and `quarter_of` (`give_n`, `arrangement_match`)."""

    ref = "flashtap.fraction_give"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return FractionGiveParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.GIVE_N.value})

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
        del ctx, data, wording, step
        p = cast("FractionGiveParams", params)
        first = fractions.HALF_FIRST if p.parts == 2 else fractions.QUARTER_FIRST
        whole = rng.choice(range(p.parts, (first if p.top is None else p.top) + 1, p.parts))
        thing = rng.choice(lexicon.words().countable)
        n = whole // p.parts
        part = "half" if p.parts == 2 else "a quarter"
        raw_pieces = [Piece(id=f"{thing.id}{i + 1}", picture=thing.picture, word=thing.word) for i in range(whole)]
        raw_places = [
            Place(
                id="plate",
                picture="noto:fork-and-knife-with-plate",
                word="the plate",
                takes=[pc.id for pc in raw_pieces],
                holds=n,
            )
        ]
        ordered_pieces = unsolved(rng, raw_pieces, raw_places)
        piece_ids = tuple(pc.id for pc in ordered_pieces)
        prompt = f"Put {part} of the {whole} {thing.many} on the plate."
        mode = Mode.HALF_OF if p.parts == 2 else Mode.QUARTER_OF
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            pieces=tuple(
                BuiltPiece(id=pc.id, label=pc.word, word=pc.word, picture=strip_icon_prefix(pc.picture))
                for pc in ordered_pieces
            ),
            places=(
                BuiltPlace(
                    id="plate",
                    label="the plate",
                    word="the plate",
                    picture="fork-and-knife-with-plate",
                    takes=piece_ids,
                    holds=n,
                ),
            ),
            done_feedback=f"Yes! {part.capitalize()} of {whole} is {n}.",
            key={"piece_ids": list(piece_ids), "place_id": "plate", "holds": n},
            stimulus={"mode": mode.value, "mechanic": Mechanic.GIVE_N.value},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        raw_placement = response.get("placement")
        if not isinstance(raw_placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
        piece_ids = set(cast("list[str]", key["piece_ids"]))
        place_id = str(key["place_id"])
        if not set(placement) <= piece_ids or not set(placement.values()) <= {place_id}:
            return Verdict(False, 0.0, reason="unknown_piece_or_place")
        holds = int(key["holds"])
        placed = sum(1 for v in placement.values() if v == place_id)
        if placed == holds:
            return Verdict(True, 1.0)
        if placed == len(piece_ids):
            return Verdict(False, 0.0, reason=dx.WHOLE_AMOUNT)
        if abs(placed - holds) == 1:
            return Verdict(False, 0.0, reason=dx.NEAR_NUMBER)
        return Verdict(False, 0.0, reason="wrong_count")

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        piece_ids = list(cast("list[str]", key["piece_ids"]))
        place_id = str(key["place_id"])
        holds = int(key["holds"])
        traps: list[TrapResponse] = [
            TrapResponse(response={"placement": dict.fromkeys(piece_ids, place_id)}, misconception=dx.WHOLE_AMOUNT)
        ]
        near_count = holds + 1 if holds + 1 < len(piece_ids) else holds - 1
        traps.append(
            TrapResponse(
                response={"placement": dict.fromkeys(piece_ids[:near_count], place_id)},
                misconception=dx.NEAR_NUMBER,
            )
        )
        return SampleResponses(
            valid=({"placement": dict.fromkeys(piece_ids[:holds], place_id)},),
            invalid=({"placement": {}},),
            traps=tuple(traps),
        )


# ------------------------------------------------------------------------------------------------ fractions: fair_share


def _share_amount(rng: random.Random, top: int | None, remainder: bool = False) -> tuple[int, int]:
    most = fractions.SHARE_FIRST if top is None else top
    plates = 3 if most > fractions.SHARE_TWO else 2
    if remainder:
        return rng.choice([n for n in range(plates * 2 + 1, most + 1) if n % plates]), plates
    return rng.choice(range(plates * 2, most + 1, plates)), plates


def _fair_shares(rng: random.Random, whole: int, plates: int, choices: int) -> list[tuple[tuple[int, ...], str]]:
    each = whole // plates
    fair = (each,) * plates
    unfair = [tuple(each + d * (1 if i == 0 else -1 if i == 1 else 0) for i in range(plates)) for d in (1, 2)]
    short = [tuple(each - 1 if i == 0 else each for i in range(plates)), (each - 1,) * plates]
    preferred = [
        *((u, dx.UNEQUAL_SHARE) for u in unfair if min(u) > 0),
        *((s, dx.LEFT_OVER) for s in short if min(s) > 0),
    ]
    rng.shuffle(preferred)
    pool: Sequence[tuple[int, ...]] = [tuple(rng.randint(1, whole) for _ in range(plates)) for _ in range(20)]
    return [(fair, ""), *dx.fill(rng, choices - 1, preferred, [p for p in pool if p != fair], {fair})]


def _uneven_shares(rng: random.Random, whole: int, plates: int, count: int) -> list[tuple[tuple[int, ...], str]]:
    even_left = (whole // plates,) * plates
    if plates == 2:
        unique = [(a, whole - a) for a in range(1, whole // 2 + 1) if a != whole - a]
    else:
        unique = [(a, b, whole - a - b) for a in range(1, whole) for b in range(a, whole) if whole - a - b >= b]
    rng.shuffle(unique)
    near = [u for u in unique if max(u) - min(u) <= 2] or unique
    shown: list[tuple[tuple[int, ...], str]] = [(even_left, dx.LEFT_OVER)]
    for u in [*near, *unique]:
        if len(shown) >= count:
            break
        if all(u != s for s, _ in shown):
            shown.append((u, dx.UNEQUAL_SHARE))
    return shown[:count]


class FairShareParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["fair_share", "half_count", "quarter_count", "share_count"] = "fair_share"
    top: int | None = None


_FRACTION_COUNT_BUILDERS: Mapping[str, Callable[[random.Random, int], Body]] = {
    "half_count": fractions.half_count,
    "quarter_count": fractions.quarter_count,
    "share_count": fractions.share_count,
}


class FairShareGenerator:
    """Native generator for `fair_share`."""

    ref = "flashtap.fair_share"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return FairShareParams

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

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        p = cast("FairShareParams", params)
        if p.kind == "half_count":
            return 4
        if p.kind in ("quarter_count", "share_count"):
            return 3
        most = fractions.SHARE_FIRST if p.top is None else p.top
        if most <= fractions.SHARE_TWO and (step.choices or rounds.MIN_CHOICES) == 2:
            return len(range(4, most + 1, 2))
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
        del ctx, data, wording
        p = cast("FairShareParams", params)
        choices = min(step.choices or rounds.MIN_CHOICES, fractions.MOST)
        if p.kind in _FRACTION_COUNT_BUILDERS:
            return _body_to_option_round(p.kind, _FRACTION_COUNT_BUILDERS[p.kind](rng, choices))
        none_tile = choices >= 3
        cannot = none_tile and rng.random() < 1 / fractions.CANT_SHARE_ONE_IN
        whole, plates = _share_amount(rng, p.top, cannot)
        thing = rng.choice(lexicon.words().countable)
        fair = (whole // plates,) * plates
        wanted = choices - 1 if none_tile else choices
        shown = _uneven_shares(rng, whole, plates, wanted) if cannot else _fair_shares(rng, whole, plates, wanted)
        rng.shuffle(shown)

        def said(share: tuple[int, ...]) -> str:
            return " and ".join(map(str, share)) if len(set(share)) > 1 else f"{share[0]} on each"

        def wrong_msg(s: tuple[int, ...]) -> str:
            left = f" It leaves {whole - sum(s)} over." if sum(s) < whole else ""
            if len(set(s)) > 1:
                return f"No, that’s not the same on each plate.{left}"
            return f"No, that leaves {whole - sum(s)} over." if left else "No, that’s not the same on each plate."

        option_shows: dict[str, str] = {}
        option_plates: dict[str, list[list[str]]] = {}
        options: list[BuiltOption] = []
        for s, why in shown:
            oid = "s" + "_".join(map(str, s))
            is_right = (not cannot) and s == fair
            tile_raw = fractions.GAP.join(" ".join([thing.picture] * k) for k in s)
            option_shows[oid] = normalize_show(tile_raw)
            option_plates[oid] = [[strip_icon_prefix(thing.picture)] * k for k in s]
            options.append(
                _opt(
                    oid,
                    said(s),
                    picture=picture_or_none(tile_raw),
                    correct=is_right,
                    feedback=f"Yes! {whole // plates} on each plate." if is_right else wrong_msg(s),
                    distractor=why,
                    reveal=f"The right one was {whole // plates} on each plate.",
                )
            )
        if none_tile:
            option_shows[fractions.NONE_ID] = fractions.NONE_TILE
            options.append(
                _opt(
                    fractions.NONE_ID,
                    fractions.NONE_TILE.lower(),
                    correct=cannot,
                    feedback=(
                        f"Yes! {whole} {thing.many} cannot be shared equally between {plates} plates: some are left over."
                        if cannot
                        else f"No, {whole} can be shared: {whole // plates} on each plate."
                    ),
                    distractor="" if cannot else dx.CANT_SHARE,
                    reveal="Some are always left over, so it cannot be shared equally.",
                )
            )
            rng.shuffle(options)
        answer_id = fractions.NONE_ID if cannot else "s" + "_".join(map(str, fair))
        prompt = (
            f"Which shares the {whole} {thing.many} fairly between {plates} plates?"
            if not none_tile
            else f"Which shares the {whole} {thing.many} fairly between {plates} plates, or can’t they be shared equally?"
        )
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.FAIR_SHARE.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "show": normalize_show(" ".join([thing.picture] * whole)),
                "option_shows": option_shows,
                "option_plates": option_plates,
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ measures: length/mass/capacity


def _pick_lengths(rng: random.Random, n: int, gap: int) -> list[int]:
    while True:
        picked = sorted(rng.sample(range(1, measures.FRAME + 1), n))
        if all(b - a >= gap for a, b in pairwise(picked)):
            return picked


def _deal_options(rng: random.Random, right: T_item, wrong: Sequence[T_item], choices: int) -> list[T_item]:
    out = [right, *wrong[: choices - 1]]
    rng.shuffle(out)
    return out


T_item = TypeVar("T_item")


class MeasurePickParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal[
        "longer",
        "heavier",
        "fuller",
        "how_many_cubes",
        "which_balance",
        "how_full",
        "next_longer",
        "long_or_short",
    ]
    top: int | None = None


_EXTRA_MEASURE_BUILDERS: Mapping[str, Callable[[random.Random, int], Body]] = {
    "how_many_cubes": measures.how_many_cubes,
    "which_balance": measures.which_balance,
    "how_full": measures.how_full,
    "next_longer": sizes.next_longer,
    "long_or_short": sizes.long_or_short,
}


class MeasurePickGenerator:
    """Native generator for `longer`, `heavier`, and `fuller`."""

    ref = "flashtap.measure_pick"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return MeasurePickParams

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

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("MeasurePickParams", params)
        if p.kind == "which_balance":
            return 1
        if p.kind == "long_or_short":
            return 2
        if p.kind in ("how_full", "next_longer"):
            return 5
        if p.kind == "fuller":
            if p.top in (measures.FULL_EMPTY, measures.FULL_AMONG):
                return 2
            if p.top == measures.HALF_FULL:
                return 1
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
        del ctx, data, wording
        p = cast("MeasurePickParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        if p.kind in _EXTRA_MEASURE_BUILDERS:
            return _body_to_option_round(p.kind, _EXTRA_MEASURE_BUILDERS[p.kind](rng, choices))
        if p.kind == "longer":
            return self._longer(rng, choices, p.top)
        if p.kind == "heavier":
            return self._heavier(rng, choices, p.top)
        return self._fuller(rng, choices, p.top)

    def _longer(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        choices = min(choices, measures.MOST)
        level = measures.CUBES_CLOSE if top is None else top
        upright = level == measures.TALL or (level == measures.CUBES_CLOSE and rng.random() < 0.5)
        looks: list[LengthLook] = (
            ["cubes"] if level == measures.CUBES_CLOSE else ["pencil", "cubes"] if upright else ["ribbon", "pencil"]
        )
        look = rng.choice(looks)
        most = level == measures.LONG_FAR or rng.random() < 0.5
        sizes_list = _pick_lengths(
            rng, choices, 1 if level == measures.CUBES_CLOSE else 3 if level == measures.LONG_FAR else 2
        )
        big, small = (
            ("taller", "tallest") if upright and most else ("longer", "longest") if most else ("shorter", "shortest")
        )
        asked = big if choices == 2 else small
        answer = max(sizes_list) if most else min(sizes_list)
        other_end = min(sizes_list) if most else max(sizes_list)
        noun = "tower" if upright and look == "cubes" else "row" if look == "cubes" else look
        option_drawings: dict[str, dict[str, Any]] = {}
        options: list[BuiltOption] = []
        for n in sizes_list:
            cubes = f"{n} cube{'s' if n > 1 else ''}"
            word = f"a {noun} of {cubes}" if look == "cubes" else f"a {look} {cubes} {'tall' if upright else 'long'}"
            if n == answer:
                feedback, why = f"Yes! That one is the {small if choices > 2 else asked}.", ""
            elif n == other_end:
                opposite = ("shortest" if most else "tallest" if upright else "longest") if choices > 2 else ""
                feedback = f"No, that one is the {opposite}." if opposite else "No, look at the other one."
                why = dx.OTHER_END
            else:
                feedback = f"No, there is a {asked if choices == 2 else small.replace('est', 'er')} one."
                why = dx.NOT_THE_MOST
            oid = f"length{n}"
            option_drawings[oid] = LengthDrawing(length=n, max=measures.FRAME, look=look, upright=upright).model_dump(
                mode="json"
            )
            options.append(
                _opt(
                    oid,
                    word,
                    correct=n == answer,
                    feedback=feedback,
                    distractor=why,
                    reveal=f"The {asked} one was {cubes}.",
                )
            )
        rng.shuffle(options)
        prompt = f"Which is {asked}?" if choices == 2 else f"Which is the {asked}?"
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(options),
            answer=f"length{answer}",
            key={"option": f"length{answer}", "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.LONGER.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "option_drawings": option_drawings,
            },
        )

    def _heavier(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        choices = min(choices, measures.BALANCE_MOST)
        level = measures.HEAVY_LEVEL if top is None else top
        with_same = level == measures.HEAVY_LEVEL and choices > 2
        is_level = with_same and rng.random() < 0.3
        surprising = level >= measures.HEAVY_SURPRISE and not is_level
        pair_pool = measures.EVEN_PAIRS if is_level else measures.SURPRISE_PAIRS if surprising else measures.PLAIN_PAIRS
        heavy, light = rng.choice(pair_pool)
        ask_light = level >= measures.HEAVY_LIGHTER and not is_level and rng.random() < 0.5
        heavy_left = rng.random() < 0.5
        left, right = (heavy, light) if heavy_left else (light, heavy)
        asked = "lighter" if ask_light else "heavier"
        if is_level:
            reveal = "The balance was level: they weigh the same."
            options = [
                _opt(
                    measures.SAME.id,
                    measures.SAME.word,
                    picture=strip_icon_prefix(measures.SAME.picture),
                    correct=True,
                    feedback="Yes! The balance is level, so they weigh the same.",
                    reveal=reveal,
                ),
                _opt(
                    heavy.id,
                    heavy.word,
                    picture=strip_icon_prefix(heavy.picture),
                    correct=False,
                    feedback="No, the balance is level.",
                    distractor=dx.LEVEL,
                ),
                _opt(
                    light.id,
                    light.word,
                    picture=strip_icon_prefix(light.picture),
                    correct=False,
                    feedback="No, the balance is level.",
                    distractor=dx.LEVEL,
                ),
            ]
        else:
            want, other = (light, heavy) if ask_light else (heavy, light)
            reveal = f"It was {want.word}."
            side = "The lighter side goes up." if ask_light else "The heavier side goes down."
            why = dx.BIGGER_LOOKS if surprising and not ask_light else dx.OTHER_END
            options = [
                _opt(
                    want.id,
                    want.word,
                    picture=strip_icon_prefix(want.picture),
                    correct=True,
                    feedback=f"Yes! {want.word.capitalize()} is {asked}.",
                    reveal=reveal,
                ),
                _opt(
                    other.id,
                    other.word,
                    picture=strip_icon_prefix(other.picture),
                    correct=False,
                    feedback=f"No. {side}",
                    distractor=why,
                ),
            ]
            if with_same:
                options.append(
                    _opt(
                        measures.SAME.id,
                        measures.SAME.word,
                        picture=strip_icon_prefix(measures.SAME.picture),
                        correct=False,
                        feedback="No, one side is down.",
                        distractor=dx.LEVEL,
                    )
                )
        rng.shuffle(options)
        answer_id = next(o.id for o in options if o.correct)
        down: BalanceDown = "level" if is_level else "left" if heavy_left else "right"
        # `legacy_stimulus` serializes `BalanceDrawing.left/right` directly as `noto:<name>`.
        drawing = BalanceDrawing(left=left.picture, right=right.picture, down=down)
        prompt = "Do they weigh the same, or which is heavier?" if with_same and not ask_light else f"Which is {asked}?"
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.HEAVIER.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "drawing": drawing.model_dump(mode="json"),
            },
        )

    def _fuller(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        choices = min(choices, measures.MOST)
        level = measures.MOST_WATER if top is None else top
        if level in (measures.FULL_EMPTY, measures.FULL_AMONG):
            want = rng.choice([0.0, 1.0])
            others = [1.0 - want, 0.5, 0.25 if want else 0.75]
            asked = measures.fill_words(want)
            wrong_why = dx.OTHER_LEVEL
        elif level == measures.HALF_FULL:
            want, asked = 0.5, "half full"
            others = [0.25, 0.75, 1.0]
            rng.shuffle(others)
            wrong_why = dx.OTHER_LEVEL
        else:
            levels = rng.sample([0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9], choices)
            most = rng.random() < 0.5
            want = max(levels) if most else min(levels)
            others = sorted((x for x in levels if x != want), key=lambda x: -abs(x - want))
            asked = "the most water" if most else "the least water"
            wrong_why = dx.NOT_THE_MOST
        prompt = f"Which glass has {asked}?" if level == measures.MOST_WATER else f"Which glass is {asked}?"
        reveal = (
            f"The right one was {measures.fill_words(want)}."
            if level != measures.MOST_WATER
            else f"The right one had {asked}."
        )
        # Drawn glass tiles omit printed labels because `MOST_WATER` has distinct levels sharing words
        # (e.g. "less than half full" for 0.2, 0.3, 0.4).
        right = _opt(
            f"glass{round(want * 100)}",
            f"a glass, {measures.fill_words(want)}",
            label="",
            correct=True,
            feedback=f"Yes! That glass has {asked}."
            if level == measures.MOST_WATER
            else f"Yes! That glass is {asked}.",
            reveal=reveal,
        )
        wrong = [
            _opt(
                f"glass{round(x * 100)}",
                f"a glass, {measures.fill_words(x)}",
                label="",
                correct=False,
                feedback=(
                    f"No, that glass is {measures.fill_words(x)}."
                    if level != measures.MOST_WATER
                    else f"No, one has {'more' if 'most' in asked else 'less'}."
                ),
                distractor=wrong_why,
            )
            for x in others
        ]
        dealt = _deal_options(rng, right, wrong, choices if level != measures.FULL_EMPTY else 2)
        option_drawings: dict[str, dict[str, Any]] = {}
        for opt in dealt:
            pct = int(opt.id.removeprefix("glass"))
            option_drawings[opt.id] = FillDrawing(level=pct / 100.0).model_dump(mode="json")
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(dealt),
            answer=right.id,
            key={"option": right.id, "distractors": _distractor_map(dealt)},
            stimulus={
                "mode": Mode.FULLER.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "option_drawings": option_drawings,
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ money & pay_exactly


def _named_money(pence: int) -> str:
    return (
        f"the {measures.money_words(pence)}"
        if pence < 100
        else f"the {measures.money_words(pence)} {'coin' if pence <= 200 else 'note'}"
    )


def _money_opt(pence: int, *, correct: bool, feedback: str, why: str = "", reveal: str = "") -> BuiltOption:
    return _opt(
        f"p{pence}",
        _named_money(pence).removeprefix("the "),
        correct=correct,
        feedback=feedback,
        distractor=why,
        reveal=reveal,
    )


def _money_drawing(pence: int) -> dict[str, Any]:
    return MoneyDrawing.model_validate({"pence": pence, "to_scale": pence <= 200}).model_dump(mode="json")


def _coin_values(coins: list[int]) -> list[MoneyValue]:
    return cast("list[MoneyValue]", sorted(coins, reverse=True))


def _coins_text(coins: list[int]) -> str:
    parts = [f"{c}p" for c in sorted(coins, reverse=True)]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + f" and {parts[-1]}"


def _split_coins(rng: random.Random, total: int, top: int) -> list[int]:
    most = 4 if top >= everyday.PAY_FOUR_COINS else 3
    while True:
        left = total
        coins: list[int] = []
        while left and len(coins) < most:
            fits = [c for c in everyday.COIN_VALUES if c <= left]
            coins.append(rng.choice(fits))
            left -= coins[-1]
        if not left:
            return coins


class MoneyPickParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["find_coin", "worth_more", "pay_exactly", "name_coin", "more_pence", "coins_total"]
    top: int | None = None


_EXTRA_MONEY_BUILDERS: Mapping[str, Callable[[random.Random, int], Body]] = {
    "name_coin": measures.name_coin,
    "more_pence": measures.more_pence,
    "coins_total": everyday.coins_total,
}


class MoneyPickGenerator:
    """Native generator for `find_coin`, `worth_more`, and `pay_exactly`."""

    ref = "flashtap.money_pick"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return MoneyPickParams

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
        p = cast("MoneyPickParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        if p.kind in _EXTRA_MONEY_BUILDERS:
            return _body_to_option_round(p.kind, _EXTRA_MONEY_BUILDERS[p.kind](rng, choices))
        if p.kind == "find_coin":
            return self._find_coin(rng, choices, p.top)
        if p.kind == "worth_more":
            return self._worth_more(rng, choices, p.top)
        return self._pay_exactly(rng, choices, p.top)

    def _find_coin(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        choices = min(choices, measures.MOST)
        level = measures.COIN_POUNDS if top is None else top
        pool = (*measures.COINS, *measures.NOTES) if level == measures.COIN_POUNDS else measures.COINS
        want = rng.choice([p for p in pool if p in measures.SAME_DIGITS] if level == measures.COIN_POUNDS else pool)
        preferred: list[tuple[int, str]] = []
        if level == measures.COIN_POUNDS and want in measures.SAME_DIGITS:
            preferred.append((measures.SAME_DIGITS[want], dx.PENCE_POUNDS))
        if level >= measures.COIN_ALIKE and want in measures.LOOK_ALIKE:
            preferred += [(p, dx.LOOKS_ALIKE) for p in measures.LOOK_ALIKE[want]]
        rest = [
            p
            for p in pool
            if p != want and (level != measures.COIN_METALS or measures.METAL.get(p) != measures.METAL.get(want))
        ]
        rng.shuffle(rest)
        seen = {want}
        wrong: list[BuiltOption] = []
        for p, why in [*preferred, *((p, dx.SAME_CATEGORY) for p in rest)]:
            if p not in seen:
                seen.add(p)
                wrong.append(_money_opt(p, correct=False, feedback=f"No, that is {_named_money(p)}.", why=why))
        name = _named_money(want)
        right = _money_opt(want, correct=True, feedback=f"Yes! That is {name}.", reveal=f"The right one was {name}.")
        dealt = _deal_options(rng, right, wrong, choices)
        option_drawings = {o.id: _money_drawing(int(o.id.removeprefix("p"))) for o in dealt}
        prompt = f"Find {name}."
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(dealt),
            answer=right.id,
            key={"option": right.id, "distractors": _distractor_map(dealt)},
            stimulus={
                "mode": Mode.FIND_COIN.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "option_drawings": option_drawings,
            },
        )

    def _worth_more(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        level = measures.WORTH_MOST if top is None else top
        if level < measures.WORTH_MOST:
            pairs = [(a, b) for a in measures.COINS for b in measures.COINS if a > b]
            if level == measures.WORTH_BIG:
                pairs = [(a, b) for a, b in pairs if measures.SIZE_MM[a] > measures.SIZE_MM[b]]
            elif level == measures.WORTH_SMALLER:
                pairs = [(a, b) for a, b in pairs if measures.SIZE_MM[a] < measures.SIZE_MM[b]]
            best, other = rng.choice(pairs)
            values = [best, other]
            asked = "Which is worth more?"
        else:
            n = min(choices, measures.MOST)
            values = sorted(rng.sample((*measures.COINS, *measures.NOTES), n), reverse=True)
            best = values[0]
            asked = "Which is worth the most?" if n > 2 else "Which is worth more?"
        right = _money_opt(
            best,
            correct=True,
            feedback=f"Yes! {measures.money_words(best)} is worth more.",
            reveal=f"{measures.money_words(best)} was worth the most.",
        )

        def why(p: int) -> str:
            bigger = p <= 200 and best <= 200 and measures.SIZE_MM[p] > measures.SIZE_MM[best]
            return dx.BIGGER_COIN if bigger and level >= measures.WORTH_SMALLER else dx.NOT_THE_MOST

        wrong = [
            _money_opt(
                p,
                correct=False,
                feedback=f"No, {measures.money_words(p)} is worth less than {measures.money_words(best)}.",
                why=why(p),
            )
            for p in values[1:]
        ]
        dealt = _deal_options(rng, right, wrong, len(values))
        option_drawings = {o.id: _money_drawing(int(o.id.removeprefix("p"))) for o in dealt}
        return BuiltRound(
            prompt=asked,
            say=asked,
            options=tuple(dealt),
            answer=right.id,
            key={"option": right.id, "distractors": _distractor_map(dealt)},
            stimulus={
                "mode": Mode.WORTH_MORE.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "option_drawings": option_drawings,
            },
        )

    def _pay_exactly(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        level = everyday.PAY_FOUR_COINS if top is None else top
        total = rng.randint(2, 5 if level == everyday.PAY_TO_5 else 10)
        near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(total, 2, 10 if level else 5, rng)]
        shown = [(total, ""), *dx.fill(rng, min(choices, 3) - 1, near, range(2, 11), {total})]
        rng.shuffle(shown)
        sets = {k: _split_coins(rng, k, level) for k, _ in shown}
        option_drawings: dict[str, dict[str, Any]] = {}
        options: list[BuiltOption] = []
        for k, why in shown:
            oid = f"c{k}"
            option_drawings[oid] = CoinsDrawing(pence=_coin_values(sets[k])).model_dump(mode="json")
            options.append(
                _opt(
                    oid,
                    _coins_text(sets[k]),
                    correct=k == total,
                    feedback=f"Yes! That makes {total}p." if k == total else f"No, that makes {k}p.",
                    distractor=why,
                    reveal=f"That makes {total}p.",
                )
            )
        return BuiltRound(
            prompt=f"Pay {total}p.",
            say=f"Which coins pay {total} pence?",
            options=tuple(options),
            answer=f"c{total}",
            key={"option": f"c{total}", "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.PAY_EXACTLY.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "option_drawings": option_drawings,
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ 3-D shapes


class SolidPickParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None
    variant: Literal["shapes_3d", "name_shape_3d"] = "shapes_3d"


class SolidPickGenerator:
    """Native generator for `shapes_3d`."""

    ref = "flashtap.solid_pick"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SolidPickParams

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
        p = cast("SolidPickParams", params)
        choices = min(step.choices or rounds.MIN_CHOICES, measures.MOST)
        if p.variant == "name_shape_3d":
            return _body_to_option_round(p.variant, measures.name_shape_3d(rng, choices))
        level = measures.SOLID_FLAT if p.top is None else p.top
        pool = measures.FIRST_SOLIDS if level == measures.SOLID_FIRST else measures.SOLIDS
        want = rng.choice(pool)
        word = measures.SOLID_WORDS[want]
        wrong: list[BuiltOption] = []
        option_drawings: dict[str, dict[str, Any]] = {}
        option_fractions: dict[str, dict[str, Any]] = {}

        def solid_opt(
            shape: SolidShape, *, correct: bool, feedback: str, why: str = "", reveal: str = ""
        ) -> BuiltOption:
            sw = measures.SOLID_WORDS[shape]
            option_drawings[shape] = SolidDrawing(shape=shape).model_dump(mode="json")
            return _opt(shape, f"a {sw}", correct=correct, feedback=feedback, distractor=why, reveal=reveal)

        if level == measures.SOLID_FLAT:
            face = measures.FACE[want]
            fid = f"flat_{face}"
            option_fractions[fid] = Fraction(shape=face, parts=1, shaded=[]).model_dump(mode="json")
            wrong.append(
                _opt(
                    fid,
                    f"a flat {face}",
                    correct=False,
                    feedback=f"No, that is a flat {face}. A {word} is solid.",
                    distractor=dx.FLAT_FACE,
                )
            )
        if level >= measures.SOLID_ALL:
            wrong += [
                solid_opt(s, correct=False, feedback=f"No, that is a {measures.SOLID_WORDS[s]}.", why=dx.LOOKS_ALIKE)
                for s in measures.SOLID_ALIKE[want]
            ]
        rest: list[SolidShape] = [s for s in pool if s != want and s not in measures.SOLID_ALIKE[want]]
        rng.shuffle(rest)
        wrong += [
            solid_opt(s, correct=False, feedback=f"No, that is a {measures.SOLID_WORDS[s]}.", why=dx.SAME_CATEGORY)
            for s in rest
        ]
        right = solid_opt(want, correct=True, feedback=f"Yes! That is a {word}.", reveal=f"The {word} was this one.")
        dealt = _deal_options(rng, right, wrong, choices)
        kept_ids = {o.id for o in dealt}
        stimulus: dict[str, Any] = {
            "mode": Mode.SHAPES_3D.value,
            "mechanic": Mechanic.SELECT_ONE.value,
            "option_drawings": {k: v for k, v in option_drawings.items() if k in kept_ids},
        }
        kept_fracs = {k: v for k, v in option_fractions.items() if k in kept_ids}
        if kept_fracs:
            stimulus["option_fractions"] = kept_fracs
        prompt = f"Find the {word}."
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(dealt),
            answer=want,
            key={"option": want, "distractors": _distractor_map(dealt)},
            stimulus=stimulus,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ turns


class TurnPickParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None
    variant: Literal["turns", "name_turn"] = "turns"


class TurnPickGenerator:
    """Native generator for `turns`."""

    ref = "flashtap.turn_pick"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return TurnPickParams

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
        p = cast("TurnPickParams", params)
        if p.variant == "name_turn":
            return _body_to_option_round(p.variant, measures.name_turn(rng, step.choices or rounds.MIN_CHOICES))
        level = measures.TURN_THREE if p.top is None else p.top
        choices = min(step.choices or rounds.MIN_CHOICES, measures.MOST)
        sizes_map = {
            measures.TURN_HALF: [2],
            measures.TURN_WHOLE: [2, 4],
            measures.TURN_QUARTER: [1],
            measures.TURN_EITHER: [1],
            measures.TURN_THREE: [1, 3],
        }
        quarters = rng.choice(sizes_map[level])
        clockwise = level < measures.TURN_EITHER or rng.random() < 0.5
        start = rng.choice(measures.FACINGS)
        end = measures.turned(start, quarters, clockwise)
        said = measures.turn_words(quarters, clockwise)
        wrong_way = measures.turned(start, quarters, not clockwise)

        def arrow_opt(facing: Facing, *, correct: bool, feedback: str, why: str = "", reveal: str = "") -> BuiltOption:
            return _opt(
                facing,
                f"an arrow pointing {facing}",
                correct=correct,
                feedback=feedback,
                distractor=why,
                reveal=reveal,
            )

        right = arrow_opt(
            end,
            correct=True,
            feedback=f"Yes! After {said} it points {end}.",
            reveal=f"It points {end} now.",
        )
        preferred: list[tuple[Facing, str, str]] = []
        if wrong_way != end:
            preferred.append((wrong_way, dx.OTHER_WAY_ROUND, "No, that is turning the other way."))
        if start != end:
            preferred.append((start, dx.NO_TURN, "No, that is where it started."))
        rest: list[Facing] = [f for f in measures.FACINGS if f not in {end, wrong_way, start}]
        rng.shuffle(rest)
        for f in rest:
            preferred.append((f, dx.OTHER_TURN, "No, that is a different turn."))
        wrong = [arrow_opt(f, correct=False, feedback=fb, why=why) for f, why, fb in preferred]
        if quarters == 4:
            wrong = [
                arrow_opt(
                    measures.turned(start, q, True),
                    correct=False,
                    feedback="No, a whole turn comes back to the start.",
                    why=dx.OTHER_TURN,
                )
                for q in (2, 1, 3)
            ]
        dealt = _deal_options(rng, right, wrong, choices)
        option_drawings = {o.id: TurnDrawing(facing=cast("Facing", o.id)).model_dump(mode="json") for o in dealt}
        drawing = TurnDrawing(facing=start, quarters=quarters, clockwise=clockwise)
        prompt = f"The arrow makes {said}. Where does it point now?"
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(dealt),
            answer=end,
            key={"option": end, "distractors": _distractor_map(dealt)},
            stimulus={
                "mode": Mode.TURNS.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "drawing": drawing.model_dump(mode="json"),
                "option_drawings": option_drawings,
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ everyday: what_next


def _pattern_units(top: int) -> list[str]:
    if top == everyday.PATTERN_AB:
        return ["AB"]
    if top == everyday.PATTERN_THREE:
        return ["AB", "AAB", "ABB"]
    return list(everyday.UNITS)


def _pool_name(picture: str) -> str:
    return next(t.word for t in lexicon.picture_pool() if t.picture == picture)


class PatternNextParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    top: int | None = None
    variant: Literal["what_next", "missing_in_pattern"] = "what_next"


class PatternNextGenerator:
    """Native generator for `what_next`."""

    ref = "flashtap.pattern_next"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PatternNextParams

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
        p = cast("PatternNextParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        if p.variant == "missing_in_pattern":
            return _body_to_option_round(p.variant, everyday.missing_in_pattern(rng, choices), blank_labels=True)
        level = everyday.PATTERN_ABC if p.top is None else p.top
        unit = everyday.UNITS[rng.choice(_pattern_units(level))]
        kinds_count = max(unit) + 1
        pics = [t.picture for t in rng.sample(lexicon.picture_pool(), max(kinds_count + everyday.MOST, 5))]
        pool_in = pics[:kinds_count]
        length = len(unit) * 2 + rng.randrange(len(unit))
        row = [pool_in[unit[i % len(unit)]] for i in range(length)]
        right = pool_in[unit[length % len(unit)]]
        slips = [(row[-1], dx.REPEATED_LAST)] if row[-1] != right else []
        slips += [(pic, dx.RANDOM) for pic in pool_in if pic != right and pic != row[-1]]
        wrong = dx.fill(rng, min(choices, everyday.MOST) - 1, slips, pics, {right})
        shown = [(right, ""), *wrong]
        rng.shuffle(shown)
        # Picture tiles omit printed labels because distinct pool icons can share a word (e.g. two clocks).
        options = [
            _opt(
                f"x{i}",
                _pool_name(pic),
                label="",
                picture=strip_icon_prefix(pic),
                correct=pic == right,
                feedback="Yes! That is what comes next." if pic == right else "No, look at the pattern again.",
                distractor=why,
                reveal="That one carries the pattern on.",
            )
            for i, (pic, why) in enumerate(shown)
        ]
        answer_id = next(o.id for o, (pic, _) in zip(options, shown, strict=True) if pic == right)
        return BuiltRound(
            prompt="What comes next?",
            say="What comes next in the pattern?",
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.WHAT_NEXT.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "show": normalize_show(" ".join([*row, "?"])),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ position


def _row_tiles(
    rng: random.Random,
    row: list[tuple[str, str]],
    answer: tuple[str, str],
    feedback: str,
    wrong: list[tuple[tuple[str, str], str]],
    choices: int,
    reveal: str,
    exclude: tuple[str, ...] = (),
) -> list[BuiltOption]:
    pool = [*wrong, *((t, dx.RANDOM) for t in row if t is not answer and all(t is not w for w, _ in wrong))]
    pool = [(t, why) for t, why in pool if t[1] not in exclude]
    n = max(2, min(choices, position.MOST, len(row)))
    tiles = [
        _opt(
            answer[1].removeprefix("the "),
            answer[1],
            picture=strip_icon_prefix(answer[0]),
            correct=True,
            feedback=feedback,
            reveal=reveal,
        )
    ] + [
        _opt(
            t[1].removeprefix("the "),
            t[1],
            picture=strip_icon_prefix(t[0]),
            correct=False,
            feedback=f"No, that is {t[1]}.",
            distractor=why,
        )
        for t, why in pool[: n - 1]
    ]
    rng.shuffle(tiles)
    return tiles


class RowPositionParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["next_to", "left_right", "hop", "name_place", "true_sentence", "hop_back"]
    top: int | None = None


_EXTRA_POSITION_BUILDERS: Mapping[str, Callable[[random.Random, int], Body]] = {
    "name_place": position.name_place,
    "true_sentence": position.true_sentence,
    "hop_back": position.hop_back,
}


class RowPositionGenerator:
    """Native generator for `next_to`, `left_right`, and `hop`."""

    ref = "flashtap.row_position"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return RowPositionParams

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

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        p = cast("RowPositionParams", params)
        if p.kind == "name_place":
            return 3 if (step.choices or rounds.MIN_CHOICES) >= 3 else 2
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
        del ctx, data, wording
        p = cast("RowPositionParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        if p.kind in _EXTRA_POSITION_BUILDERS:
            return _body_to_option_round(p.kind, _EXTRA_POSITION_BUILDERS[p.kind](rng, choices))
        if p.kind == "next_to":
            return self._next_to(rng, choices, p.top)
        if p.kind == "left_right":
            return self._left_right(rng, choices, p.top)
        return self._hop(rng, choices, p.top)

    def _left_right(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        level = position.ENDS_OF_THREE if top is None else top
        n = max(3 if level == position.ENDS_OF_THREE else 4, min(choices, position.MOST))
        if level == position.BESIDE_NAMED:
            n = 5
        row = rng.sample(position.THINGS, n)
        if level == position.BESIDE_NAMED:
            i = rng.randrange(n)
            side = rng.choice(("left", "right"))
            j = i - 1 if side == "left" else i + 1
            if not 0 <= j < n:
                side = "right" if side == "left" else "left"
                j = i - 1 if side == "left" else i + 1
            answer, named = row[j], row[i]
            other = i + 1 if side == "left" else i - 1
            wrong = [(row[other], dx.OTHER_SIDE)] if 0 <= other < n else []
            prompt = f"Which one is next to {named[1]} on the {side}?"
            exclude: tuple[str, ...] = (named[1],)
            where = f"next to {named[1]} on the {side}"
        else:
            side = rng.choice(("left", "right"))
            answer = row[0] if side == "left" else row[-1]
            wrong = [(row[-1] if side == "left" else row[0], dx.OTHER_SIDE)]
            prompt = f"Which one is on the {side}?"
            exclude = ()
            where = f"on the {side}"
        options = _row_tiles(
            rng,
            row,
            answer,
            f"Yes! {answer[1].capitalize()} is {where}.",
            wrong,
            choices,
            f"It was {answer[1]}, {where}.",
            exclude,
        )
        answer_id = answer[1].removeprefix("the ")
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.LEFT_RIGHT.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "show": normalize_show("  ".join(pic for pic, _ in row)),
                "show_display": "  ".join(strip_icon_prefix(pic) for pic, _ in row),
                "display": {"kind": "picture_row", "items": [strip_icon_prefix(pic) for pic, _ in row]},
            },
        )

    def _next_to(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        level = position.BETWEEN if top is None else top
        n = max(3, min(choices, position.MOST)) if level == position.BETWEEN else 5
        row = rng.sample(position.THINGS, n)
        if level == position.BETWEEN:
            i = rng.randrange(1, n - 1)
            answer = row[i]
            prompt = f"Which one is between {row[i - 1][1]} and {row[i + 1][1]}?"
            wrong = [(row[i - 1], dx.NEAR_IN_ORDER), (row[i + 1], dx.NEAR_IN_ORDER)]
            exclude: tuple[str, ...] = ()
            feedback = f"Yes! {answer[1].capitalize()} is between them."
        else:
            i = rng.randrange(n)
            named = row[i]
            nbrs = [j for j in (i - 1, i + 1) if 0 <= j < n]
            j = rng.choice(nbrs)
            answer = row[j]
            far = [t for k, t in enumerate(row) if abs(k - i) > 1]
            wrong = [(t, dx.NEAR_IN_ORDER) for t in far]
            prompt = f"Which one is next to {named[1]}?"
            exclude = (named[1],)
            feedback = f"Yes! {answer[1].capitalize()} is next to {named[1]}."
            if level == position.NEXT_ON_SIDE and len(nbrs) == 2:
                side = "left" if j < i else "right"
                prompt = f"Which one is next to {named[1]} on the {side}?"
                feedback = f"Yes! {answer[1].capitalize()} is next to {named[1]} on the {side}."
                wrong.insert(0, (row[nbrs[0] if nbrs[1] == j else nbrs[1]], dx.OTHER_SIDE))
            elif len(nbrs) == 2:
                exclude = (named[1], row[nbrs[0] if nbrs[1] == j else nbrs[1]][1])
        options = _row_tiles(rng, row, answer, feedback, wrong, choices, f"It was {answer[1]}.", exclude)
        answer_id = answer[1].removeprefix("the ")
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.NEXT_TO.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "show": normalize_show("  ".join(pic for pic, _ in row)),
                "show_display": "  ".join(strip_icon_prefix(pic) for pic, _ in row),
                "display": {"kind": "picture_row", "items": [strip_icon_prefix(pic) for pic, _ in row]},
            },
        )

    def _hop(self, rng: random.Random, choices: int, top: int | None) -> BuiltRound:
        most = position.HOP_ONE if top is None else top
        n = 5
        steps = rng.randint(1, min(most, 3))
        direction = rng.choice(("right", "left")) if most >= position.HOP_EITHER else "right"
        lo = steps if direction == "left" else 0
        hi = n - 1 - (steps if direction == "right" else 0)
        start = rng.randint(lo, hi)
        land = start + steps if direction == "right" else start - steps
        things = rng.sample(position.THINGS, n - 1)
        cells: list[tuple[str, str]] = [*things[:start], (position.FROG, "the frog"), *things[start:]]
        answer = cells[land]
        wrong: list[tuple[tuple[str, str], str]] = []
        back = start - steps if direction == "right" else start + steps
        if 0 <= back < n:
            wrong.append((cells[back], dx.OTHER_SIDE))
        for k in (land - 1, land + 1):
            if 0 <= k < n and k != start:
                wrong.append((cells[k], dx.NEAR_IN_ORDER))
        wrong = [(t, why) for t, why in wrong if t is not answer]
        unit = "hop" if steps == 1 else "hops"
        options = _row_tiles(
            rng,
            cells,
            answer,
            f"Yes! It lands on {answer[1]}.",
            wrong,
            choices,
            f"It landed on {answer[1]}.",
            ("the frog",),
        )
        answer_id = answer[1].removeprefix("the ")
        prompt = f"The frog makes {steps} {unit} to the {direction}. What does it land on?"
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(options),
            answer=answer_id,
            key={"option": answer_id, "distractors": _distractor_map(options)},
            stimulus={
                "mode": Mode.HOP.value,
                "mechanic": Mechanic.SELECT_ONE.value,
                "show": normalize_show("  ".join(pic for pic, _ in cells)),
                "show_display": "  ".join(strip_icon_prefix(pic) for pic, _ in cells),
                "display": {"kind": "picture_row", "items": [strip_icon_prefix(pic) for pic, _ in cells]},
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)


# ------------------------------------------------------------------------------------------------ sizes: sequence & sort

_ORDER_GAPS: Mapping[int, int] = {
    sizes.ORDER_FAR: 3,
    sizes.ORDER_NEAR: 2,
    sizes.ORDER_EITHER: 2,
    sizes.ORDER_CLOSE: 1,
}


def _size_lengths(rng: random.Random, n: int, gap: int) -> list[int]:
    for _ in range(1000):
        picked = sorted(rng.sample(range(1, sizes.FRAME + 1), n))
        if all(b - a >= gap for a, b in pairwise(picked)):
            return picked
    raise InvalidRound(f"no {n} lengths {gap} apart in {sizes.FRAME}")  # pragma: no cover


def _length_piece(n: int, look: LengthLook) -> Piece:
    return Piece(
        id=f"len{n}",
        picture=f"len{n}",
        word=f"a {look} {n} cube{'s' if n > 1 else ''} long",
        drawing=LengthDrawing(length=n, max=sizes.FRAME, look=look),
    )


class SizeArrangeParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["order_sizes", "sort_in_two"]
    top: int | None = None
    count: int | None = None


class SizeArrangeGenerator:
    """Native generator for `order_sizes` (`check_order`) and `sort_in_two` (`check_labels`)."""

    ref = "flashtap.size_arrange"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SizeArrangeParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SEQUENCE.value, Mechanic.SORT.value})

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
        p = cast("SizeArrangeParams", params)
        count = p.count or step.choices or (3 if p.kind == "order_sizes" else 4)
        if p.kind == "order_sizes":
            return self._order_sizes(rng, count, p.top)
        return self._sort_in_two(rng, count, p.top)

    def _order_sizes(self, rng: random.Random, count: int, top: int | None) -> BuiltRound:
        level = sizes.ORDER_CLOSE if top is None else top
        n = max(3, min(len(sizes.ORDINALS), count))
        look: LengthLook = rng.choice(["ribbon", "pencil"])
        lengths = _size_lengths(rng, n, _ORDER_GAPS[level])
        shortest_first = level < sizes.ORDER_EITHER or rng.random() < 0.5
        ordered = lengths if shortest_first else lengths[::-1]
        raw_pieces = [_length_piece(k, look) for k in lengths]
        rng.shuffle(raw_pieces)
        raw_places = [
            Place(id=w, picture="", word=w, takes=[f"len{k}"], holds=1)
            for w, k in zip(sizes.ORDINALS, ordered, strict=False)
        ]
        ordered_pieces = unsolved(rng, raw_pieces, raw_places)
        first, last = ("shortest", "longest") if shortest_first else ("longest", "shortest")
        piece_drawings = {pc.id: pc.drawing.model_dump(mode="json") for pc in ordered_pieces if pc.drawing is not None}
        expected_order = [f"len{k}" for k in ordered]
        place_ids = [plc.id for plc in raw_places]
        return BuiltRound(
            prompt=f"Put them in order, {first} first.",
            say=f"Put the {look}s in order. Put the {first} first and the {last} last.",
            pieces=tuple(BuiltPiece(id=pc.id, label=pc.word, word=pc.word, picture=None) for pc in ordered_pieces),
            places=tuple(
                BuiltPlace(id=plc.id, label=plc.word, word=plc.word, picture=None, takes=tuple(plc.takes), holds=1)
                for plc in raw_places
            ),
            done_feedback=f"Yes! From the {first} to the {last}.",
            key={
                "kind": "order",
                "expected_order": expected_order,
                "place_ids": place_ids,
                "piece_ids": [pc.id for pc in ordered_pieces],
            },
            stimulus={
                "mode": Mode.ORDER_SIZES.value,
                "mechanic": Mechanic.SEQUENCE.value,
                "piece_drawings": piece_drawings,
                "place_pictures": {plc.id: plc.picture for plc in raw_places},
            },
        )

    def _sort_in_two(self, rng: random.Random, count: int, top: int | None) -> BuiltRound:
        level = sizes.BY_LENGTH_NEAR if top is None else top
        total = max(sizes.PIECES[0], min(sizes.PIECES[1], count))
        group_sizes = (total - total // 2, total // 2)
        groups: list[tuple[str, str, list[Piece]]]
        if level in (sizes.BY_COLOUR, sizes.BY_SHAPE):
            shapes = list(lexicon.words().shapes)
            attr = "colour" if level == sizes.BY_COLOUR else "shape"
            values = sorted(
                v
                for v in {getattr(t, attr) for t in shapes}
                if v and sum(getattr(t, attr) == v for t in shapes) >= group_sizes[0]
            )
            a, b = rng.sample(values, 2)
            groups = []
            for value, k in zip((a, b), group_sizes, strict=True):
                have = sorted((t for t in shapes if getattr(t, attr) == value), key=lambda t: t.id)
                ps = [Piece(id=t.id, picture=t.picture, word=t.word) for t in rng.sample(have, k)]
                groups.append(
                    (f"{attr}_{value}", f"the {value} ones" if level == sizes.BY_COLOUR else f"the {value}s", ps)
                )
            prompt = (
                "Put the shapes in two groups, by colour."
                if level == sizes.BY_COLOUR
                else "Put the shapes in two groups, by shape."
            )
            done = (
                "Yes! Each group is all one colour."
                if level == sizes.BY_COLOUR
                else "Yes! Each group is all one shape."
            )
        else:
            look: LengthLook = rng.choice(["ribbon", "pencil"])
            short_to, long_from = (3, 8) if level == sizes.BY_LENGTH else (4, 7)
            shorts = rng.sample(range(1, short_to + 1), group_sizes[1])
            longs = rng.sample(range(long_from, sizes.FRAME + 1), group_sizes[0])
            groups = [
                ("long", "the long ones", [_length_piece(k, look) for k in longs]),
                ("short", "the short ones", [_length_piece(k, look) for k in shorts]),
            ]
            prompt = f"Put the {look}s in two groups: the long ones and the short ones."
            done = "Yes! The long ones are together, and the short ones."
        raw_pieces = [pc for _, _, ps in groups for pc in ps]
        rng.shuffle(raw_pieces)
        raw_places = [
            Place(id=pid, picture="", word=word, takes=[pc.id for pc in ps], holds=len(ps)) for pid, word, ps in groups
        ]
        rng.shuffle(raw_places)
        ordered_pieces = unsolved(rng, raw_pieces, raw_places)
        expected_labels = {pc.id: pid for pid, _, ps in groups for pc in ps}
        piece_drawings = {pc.id: pc.drawing.model_dump(mode="json") for pc in ordered_pieces if pc.drawing is not None}
        stimulus: dict[str, Any] = {
            "mode": Mode.SORT_IN_TWO.value,
            "mechanic": Mechanic.SORT.value,
            "place_pictures": {plc.id: plc.picture for plc in raw_places},
        }
        if piece_drawings:
            stimulus["piece_drawings"] = piece_drawings
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            pieces=tuple(
                BuiltPiece(
                    id=pc.id,
                    label=pc.word,
                    word=pc.word,
                    picture=picture_or_none(pc.picture),
                )
                for pc in ordered_pieces
            ),
            places=tuple(
                BuiltPlace(
                    id=plc.id,
                    label=plc.word,
                    word=plc.word,
                    picture=None,
                    takes=tuple(plc.takes),
                    holds=plc.holds,
                )
                for plc in raw_places
            ),
            done_feedback=done,
            key={
                "kind": "sort",
                "expected_labels": expected_labels,
                "place_ids": [plc.id for plc in raw_places],
                "piece_ids": [pc.id for pc in ordered_pieces],
            },
            stimulus=stimulus,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if key.get("kind") == "order":
            expected = [str(x) for x in cast("list[Any]", key["expected_order"])]
            raw_order = response.get("order")
            if isinstance(raw_order, (list, tuple)):
                return check_order([str(x) for x in cast("list[Any] | tuple[Any, ...]", raw_order)], expected)
            raw_placement = response.get("placement")
            if not isinstance(raw_placement, Mapping):
                return Verdict(False, 0.0, reason="missing_placement")
            placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
            place_ids = [str(x) for x in cast("list[Any]", key["place_ids"])]
            piece_ids = set(cast("list[str]", key["piece_ids"]))
            if not set(placement) <= piece_ids or not set(placement.values()) <= set(place_ids):
                return Verdict(False, 0.0, reason="unknown_piece_or_place")
            by_place: dict[str, list[str]] = {pid: [] for pid in place_ids}
            for pc_id, plc_id in placement.items():
                by_place[plc_id].append(pc_id)
            if any(len(by_place[pid]) != 1 for pid in place_ids):
                reason = "missing" if len(placement) < len(place_ids) else "wrong_place"
                return Verdict(False, 0.0, reason=reason)
            return check_order([by_place[pid][0] for pid in place_ids], expected)

        raw_placement = response.get("placement")
        if not isinstance(raw_placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
        expected_labels = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", key["expected_labels"]).items()}
        place_ids = set(cast("list[str]", key["place_ids"]))
        if not set(placement) <= set(expected_labels) or not set(placement.values()) <= place_ids:
            return Verdict(False, 0.0, reason="unknown_piece_or_place")
        return check_labels(placement, expected_labels)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        if key.get("kind") == "order":
            expected = [str(x) for x in cast("list[Any]", key["expected_order"])]
            place_ids = [str(x) for x in cast("list[Any]", key["place_ids"])]
            placement = dict(zip(expected, place_ids, strict=True))
            rev_order = list(reversed(expected))
            swapped = [expected[1], expected[0], *expected[2:]]
            return SampleResponses(
                valid=({"placement": placement}, {"order": expected}),
                invalid=({"placement": {}}, {"order": rev_order}),
                traps=(
                    TrapResponse(response={"order": rev_order}, misconception="reversed"),
                    TrapResponse(response={"order": swapped}, misconception="adjacent_swap"),
                ),
            )
        expected_labels = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", key["expected_labels"]).items()}
        groups = sorted(set(expected_labels.values()))
        first_in_a = next(pc for pc, g in expected_labels.items() if g == groups[0])
        first_in_b = next(pc for pc, g in expected_labels.items() if g == groups[1])
        swapped = dict(expected_labels)
        swapped[first_in_a], swapped[first_in_b] = groups[1], groups[0]
        return SampleResponses(
            valid=({"placement": expected_labels},),
            invalid=({"placement": {}},),
            traps=(TrapResponse(response={"placement": swapped}, misconception="swapped"),),
        )


# ------------------------------------------------------------------------------------------------ builders


def build_fraction_shape(mode: Mode) -> RoundTemplate:
    parts = 2 if mode is Mode.HALVES else 4
    return _template_base(
        mode,
        area="fractions",
        stage="none",
        scoring="option_match",
        option_renderer="fraction_tile",
        generator_ref="flashtap.fraction_shape",
        generator_params={"parts": parts},
        inputs={"items": InputBinding(source="procedural")},
    )


def build_fraction_give(mode: Mode) -> RoundTemplate:
    parts = 2 if mode is Mode.HALF_OF else 4
    return _template_base(
        mode,
        area="fractions",
        stage="none",
        scoring="arrangement_match",
        option_renderer=None,
        generator_ref="flashtap.fraction_give",
        generator_params={"parts": parts},
        inputs={
            "items": InputBinding(source="procedural"),
            "pictures": InputBinding(source="etch", look="early"),
        },
        use_count_param=True,
    )


def build_fair_share(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        area="fractions",
        stage="none",
        scoring="option_match",
        option_renderer="picture_tile",
        generator_ref="flashtap.fair_share",
        generator_params={},
        inputs={
            "items": InputBinding(source="procedural"),
            "pictures": InputBinding(source="etch", look="early"),
        },
    )


def build_measure_pick(mode: Mode) -> RoundTemplate:
    kind_map: dict[Mode, Literal["longer", "heavier", "fuller"]] = {
        Mode.LONGER: "longer",
        Mode.HEAVIER: "heavier",
        Mode.FULLER: "fuller",
    }
    kind = kind_map[mode]
    return _template_base(
        mode,
        area="measures",
        stage="balance" if mode is Mode.HEAVIER else "none",
        scoring="option_match",
        option_renderer="picture_tile" if mode is Mode.HEAVIER else "drawing_tile",
        generator_ref="flashtap.measure_pick",
        generator_params={"kind": kind},
        inputs=(
            {"items": InputBinding(source="procedural"), "pictures": InputBinding(source="etch", look="early")}
            if mode is Mode.HEAVIER
            else {"items": InputBinding(source="procedural")}
        ),
    )


def build_money_pick(mode: Mode) -> RoundTemplate:
    kind_map: dict[Mode, Literal["find_coin", "worth_more", "pay_exactly"]] = {
        Mode.FIND_COIN: "find_coin",
        Mode.WORTH_MORE: "worth_more",
        Mode.PAY_EXACTLY: "pay_exactly",
    }
    return _template_base(
        mode,
        area="money",
        stage="none",
        scoring="option_match",
        option_renderer="drawing_tile",
        generator_ref="flashtap.money_pick",
        generator_params={"kind": kind_map[mode]},
        inputs={"items": InputBinding(source="procedural")},
    )


def build_solid_pick(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        area="geometry",
        stage="none",
        scoring="option_match",
        option_renderer="drawing_tile",
        generator_ref="flashtap.solid_pick",
        generator_params={},
        inputs={"items": InputBinding(source="procedural")},
    )


def build_turn_pick(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        area="geometry",
        stage="turn_arrow",
        scoring="option_match",
        option_renderer="drawing_tile",
        generator_ref="flashtap.turn_pick",
        generator_params={},
        inputs={"items": InputBinding(source="procedural")},
    )


def build_pattern_next(mode: Mode) -> RoundTemplate:
    return _template_base(
        mode,
        area="patterns",
        stage="none",
        scoring="option_match",
        option_renderer="picture_tile",
        generator_ref="flashtap.pattern_next",
        generator_params={},
        inputs={
            "items": InputBinding(source="procedural"),
            "pictures": InputBinding(source="etch", look="early"),
        },
    )


def build_row_position(mode: Mode) -> RoundTemplate:
    kind_map: dict[Mode, Literal["next_to", "left_right", "hop"]] = {
        Mode.NEXT_TO: "next_to",
        Mode.LEFT_RIGHT: "left_right",
        Mode.HOP: "hop",
    }
    return _template_base(
        mode,
        area="position",
        stage="none",
        scoring="option_match",
        option_renderer="picture_tile",
        generator_ref="flashtap.row_position",
        generator_params={"kind": kind_map[mode]},
        inputs={
            "items": InputBinding(source="procedural"),
            "pictures": InputBinding(source="etch", look="early"),
        },
    )


def build_size_arrange(mode: Mode) -> RoundTemplate:
    kind: Literal["order_sizes", "sort_in_two"] = "order_sizes" if mode is Mode.ORDER_SIZES else "sort_in_two"
    inputs: dict[str, InputBinding] = {"items": InputBinding(source="procedural")}
    if mode is Mode.SORT_IN_TWO:
        inputs["pictures"] = InputBinding(source="etch", look="early")
    return _template_base(
        mode,
        area="measures" if mode is Mode.ORDER_SIZES else "statistics",
        stage="none",
        scoring="arrangement_match",
        option_renderer=None,
        generator_ref="flashtap.size_arrange",
        generator_params={"kind": kind},
        inputs=inputs,
        use_count_param=True,
    )


GENERATORS: tuple[Generator, ...] = (
    FractionShapeGenerator(),
    FractionGiveGenerator(),
    FairShareGenerator(),
    MeasurePickGenerator(),
    MoneyPickGenerator(),
    SolidPickGenerator(),
    TurnPickGenerator(),
    PatternNextGenerator(),
    RowPositionGenerator(),
    SizeArrangeGenerator(),
)

BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    Mode.HALVES: build_fraction_shape,
    Mode.QUARTERS: build_fraction_shape,
    Mode.HALF_OF: build_fraction_give,
    Mode.QUARTER_OF: build_fraction_give,
    Mode.FAIR_SHARE: build_fair_share,
    Mode.LONGER: build_measure_pick,
    Mode.HEAVIER: build_measure_pick,
    Mode.FULLER: build_measure_pick,
    Mode.FIND_COIN: build_money_pick,
    Mode.WORTH_MORE: build_money_pick,
    Mode.PAY_EXACTLY: build_money_pick,
    Mode.SHAPES_3D: build_solid_pick,
    Mode.TURNS: build_turn_pick,
    Mode.WHAT_NEXT: build_pattern_next,
    Mode.NEXT_TO: build_row_position,
    Mode.LEFT_RIGHT: build_row_position,
    Mode.HOP: build_row_position,
    Mode.ORDER_SIZES: build_size_arrange,
    Mode.SORT_IN_TWO: build_size_arrange,
}
