"""Track B native early-maths diagnostic and practice templates for secondary-only curriculum skills.

Covers:
- `count_last_number` -> `maths.number.cardinality.last_number` (`misc.maths.recount_last_word`)
- `one_to_one_count` -> `maths.number.cardinality.one_to_one`
- `count_forwards_backwards` -> `maths.number.verbal.forwards_backwards`
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    CurriculumSpec,
    EmptyModel,
    GeneratorSpec,
    IconRef,
    InputBinding,
    MechanicsSpec,
    RoundTemplate,
    SkillLink,
    Step,
    StimulusSpec,
    VerificationContext,
    Wording,
)


def _pick_verdict(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    chosen = None if raw is None else str(raw)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


_COUNT_ICONS = ("red-apple", "star", "frog", "duck", "carrot", "balloon")


class LastNumberParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    min_count: int = Field(default=3, ge=2, le=12)
    max_count: int = Field(default=6, ge=2, le=12)

    @model_validator(mode="after")
    def _check_bounds(self) -> LastNumberParams:
        if self.min_count > self.max_count:
            raise ValueError(f"min_count ({self.min_count}) must be <= max_count ({self.max_count}).")
        return self


class LastNumberGenerator:
    """Checks cardinality principle: the last counted number names the total (`flashtap.last_number_check@1`)."""

    ref = "flashtap.last_number_check"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return LastNumberParams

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
        return frozenset({"count"})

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
        p = cast("LastNumberParams", params)
        total = rng.randint(p.min_count, p.max_count)
        item_pic = rng.choice(_COUNT_ICONS)
        spoken_sequence = list(range(1, total + 1))
        n = step.choices or 3
        right_id = str(total)
        opts: list[BuiltOption] = [
            BuiltOption(
                id=right_id,
                label=right_id,
                word=right_id,
                correct=True,
                feedback=f"Yes! The last number counted was {total}, so there are {total} altogether.",
            )
        ]
        distractors: dict[str, str] = {}
        wrong_candidates = [(total - 1, "misc.maths.recount_last_word"), (total + 1, "off_by_one"), (1, "first_number")]
        if total + 2 <= 15:
            wrong_candidates.append((total + 2, "overcounted"))
        for val, reason in wrong_candidates:
            if len(opts) >= n:
                break
            oid = str(val)
            if val < 1 or oid in {o.id for o in opts}:
                continue
            distractors[oid] = reason
            opts.append(
                BuiltOption(
                    id=oid,
                    label=oid,
                    word=oid,
                    correct=False,
                    feedback=f"We stopped at {total}, so the whole group has {total}.",
                    distractor=reason,
                )
            )
        rng.shuffle(opts)
        return BuiltRound(
            prompt="We counted every item and the last word was the total. How many altogether?",
            say=f"We counted: {', '.join(str(x) for x in spoken_sequence)}. How many are there altogether?",
            pictures=(item_pic,),
            options=tuple(opts),
            answer=right_id,
            stimulus={"kind": "counted_group", "count": total, "item_picture": item_pic, "labels": spoken_sequence},
            key={"option": right_id, "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_verdict(key, response)


class OneToOneParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    min_items: int = Field(default=3, ge=2, le=10)
    max_items: int = Field(default=6, ge=2, le=10)

    @model_validator(mode="after")
    def _check_bounds(self) -> OneToOneParams:
        if self.min_items > self.max_items:
            raise ValueError(f"min_items ({self.min_items}) must be <= max_items ({self.max_items}).")
        return self


class OneToOneGenerator:
    """Spots accurate one-to-one tagging vs skipped/double-counted tags (`flashtap.one_to_one_check@1`)."""

    ref = "flashtap.one_to_one_check"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return OneToOneParams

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
        return frozenset({"count"})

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
        p = cast("OneToOneParams", params)
        count = rng.randint(p.min_items, p.max_items)
        item_pic = rng.choice(_COUNT_ICONS)
        good_tags = [str(i + 1) for i in range(count)]
        skip_pos = rng.randrange(count)
        skipped_tags = [str(i + 1) if i != skip_pos else "—" for i in range(count)]
        dup_pos = rng.randrange(1, count)
        # Repeat one tag while keeping all 1..count numbers present, isolating double-counting from skipping.
        double_tags = [*good_tags[:dup_pos], good_tags[dup_pos - 1], *good_tags[dup_pos:]]
        opts = [
            BuiltOption(
                id="exact",
                label=" ".join(good_tags),
                word=" ".join(good_tags),
                correct=True,
                feedback="Yes! Every item got exactly one number in order.",
            ),
            BuiltOption(
                id="skipped",
                label=" ".join(skipped_tags),
                word=" ".join(skipped_tags),
                correct=False,
                feedback="An item was skipped without a number.",
                distractor="skipped_item",
            ),
        ]
        distractors = {"skipped": "skipped_item"}
        if (step.choices or 3) >= 3:
            distractors["double"] = "double_counted"
            opts.append(
                BuiltOption(
                    id="double",
                    label=" ".join(double_tags),
                    word=" ".join(double_tags),
                    correct=False,
                    feedback="One number was used twice. Touch each item once.",
                    distractor="double_counted",
                )
            )
        rng.shuffle(opts)
        return BuiltRound(
            prompt="Which count gives every item exactly one number in order?",
            say="Choose the count that touches each item once without skipping or repeating.",
            pictures=(item_pic,),
            options=tuple(opts),
            answer="exact",
            stimulus={"kind": "one_to_one_tags", "count": count, "item_picture": item_pic},
            key={"option": "exact", "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_verdict(key, response)


class VerbalDirectionParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    direction: Literal["forwards", "backwards", "mixed"] = "mixed"
    min_start: int = Field(default=1, ge=1, le=30)
    max_start: int = Field(default=15, ge=5, le=40)

    @model_validator(mode="after")
    def _check_bounds(self) -> VerbalDirectionParams:
        if self.min_start > self.max_start:
            raise ValueError(f"min_start ({self.min_start}) must be <= max_start ({self.max_start}).")
        return self


class VerbalDirectionGenerator:
    """Forwards and backwards verbal counting across boundaries (`flashtap.verbal_direction@1`)."""

    ref = "flashtap.verbal_direction"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return VerbalDirectionParams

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
        return frozenset({"direction", "start"})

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
        p = cast("VerbalDirectionParams", params)
        direction = p.direction if p.direction != "mixed" else rng.choice(("forwards", "backwards"))
        delta = 1 if direction == "forwards" else -1
        lo = max(3, p.min_start) if direction == "backwards" else p.min_start
        start = rng.randint(lo, max(lo, p.max_start))
        seq = [start + i * delta for i in range(4)]
        ans = seq[-1]
        shown = [str(seq[0]), str(seq[1]), str(seq[2]), "?"]
        n = step.choices or 3
        wrong_dir = seq[2] - delta
        opts: list[BuiltOption] = [
            BuiltOption(
                id=str(ans),
                label=str(ans),
                word=str(ans),
                correct=True,
                feedback=f"Yes! Counting {direction} from {seq[2]} gives {ans}.",
            )
        ]
        distractors: dict[str, str] = {}
        for val, reason in (
            (wrong_dir, "wrong_direction"),
            (ans + delta, "skipped_one"),
            (seq[2], "repeated_number"),
        ):
            if len(opts) >= n:
                break
            oid = str(val)
            if val < 0 or oid in {o.id for o in opts}:
                continue
            distractors[oid] = reason
            opts.append(
                BuiltOption(
                    id=oid,
                    label=oid,
                    word=oid,
                    correct=False,
                    feedback=f"Check the direction: we are counting {direction}.",
                    distractor=reason,
                )
            )
        rng.shuffle(opts)
        return BuiltRound(
            prompt=f"Count {direction}. What comes next: {', '.join(shown)}?",
            say=f"Counting {direction}: {seq[0]}, {seq[1]}, {seq[2]}. What comes next?",
            options=tuple(opts),
            answer=str(ans),
            stimulus={"kind": "sequence_strip", "terms": shown, "direction": direction},
            key={"option": str(ans), "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_verdict(key, response)


def build_early_maths_templates() -> tuple[RoundTemplate, ...]:
    """Return the three Track B early-maths templates for secondary-only cardinality & verbal skills."""
    last_number = RoundTemplate(
        schema_version=1,
        id="count_last_number",
        role="diagnostic",
        title="Last number tells how many",
        description="Recognise that the last word counted gives the total without recounting from one.",
        icon=IconRef(picture="red-apple", look="early"),
        area="counting",
        curriculum=CurriculumSpec(
            skills=(SkillLink(skill="maths.number.cardinality.last_number", role="primary"),),
            misconceptions=("misc.maths.recount_last_word",),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="counted_group", prompt_modality="spoken_and_text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="numeral_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.last_number_check", version=1),
        wording=Wording(prompt="We counted every item and the last word was the total. How many altogether?"),
        steps=(
            Step(
                label="counts 2 to 5, 2 choices",
                scaffolding="supported",
                choices=2,
                params={"min_count": 2, "max_count": 5},
                traps=("misc.maths.recount_last_word",),
            ),
            Step(
                label="counts 4 to 10, 4 choices",
                scaffolding="independent",
                choices=4,
                params={"min_count": 4, "max_count": 10},
                traps=("misc.maths.recount_last_word",),
            ),
        ),
    )

    one_to_one = RoundTemplate(
        schema_version=1,
        id="one_to_one_count",
        role="diagnostic",
        title="One count for each item",
        description="Spot accurate one-to-one counting versus skipping or double-counting an object.",
        icon=IconRef(picture="star", look="early"),
        area="counting",
        curriculum=CurriculumSpec(
            skills=(SkillLink(skill="maths.number.cardinality.one_to_one", role="primary"),),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="one_to_one_tags", prompt_modality="spoken_and_text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="word_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.one_to_one_check", version=1),
        wording=Wording(prompt="Which count gives every item exactly one number in order?"),
        steps=(
            Step(
                label="3 to 5 items, 2 choices",
                scaffolding="supported",
                choices=2,
                params={"min_items": 3, "max_items": 5},
            ),
            Step(
                label="4 to 8 items, 3 choices",
                scaffolding="independent",
                choices=3,
                params={"min_items": 4, "max_items": 8},
            ),
        ),
    )

    verbal_dir = RoundTemplate(
        schema_version=1,
        id="count_forwards_backwards",
        role="practice",
        title="Count forwards and backwards",
        description="Continue short counting runs forwards and backwards across tens boundaries.",
        icon=IconRef(picture="abacus", look="early"),
        area="counting",
        curriculum=CurriculumSpec(
            skills=(SkillLink(skill="maths.number.verbal.forwards_backwards", role="primary"),),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="sequence_strip", prompt_modality="spoken_and_text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="numeral_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.verbal_direction", version=1),
        wording=Wording(prompt="Count {direction}. What comes next?"),
        steps=(
            Step(
                label="forwards to 12",
                scaffolding="supported",
                choices=3,
                params={"direction": "forwards", "min_start": 1, "max_start": 9},
            ),
            Step(
                label="backwards from up to 15",
                scaffolding="independent",
                choices=3,
                params={"direction": "backwards", "min_start": 4, "max_start": 15},
            ),
            Step(
                label="mixed across decades to 35",
                scaffolding="stretch",
                choices=4,
                params={"direction": "mixed", "min_start": 7, "max_start": 32},
            ),
        ),
    )

    return (last_number, one_to_one, verbal_dir)
