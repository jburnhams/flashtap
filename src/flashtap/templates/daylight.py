"""`flashtap.daylight`: the tilted Earth at one place on its way round the lamp (strata-react's `DaylightModel`, only
to look at), and one tap on which half has the longer day. The picture follows from where the Earth is, and so does
the answer.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap.mechanics import DaylightDrawing
from flashtap.templates.registry import response_option

# Degrees round the orbit from the March equinox: June is 90, December 270.
_LONGER = {0: "same", 90: "north", 180: "same", 270: "south"}
_HALVES = ("north", "south", "same")
_WHY = {
    "north": "The top of the Earth leans towards the lamp, so the north half has more day.",
    "south": "The top of the Earth leans away from the lamp, so the south half has more day.",
    "same": "The Earth leans neither towards nor away from the lamp, so day is the same for both halves.",
}
_PROMPT = "Which half of the Earth has the longer day?"


class DaylightParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    positions: tuple[int, ...] = Field(
        default=(0, 90, 180, 270),
        min_length=1,
        description="Where the Earth may be, degrees round its orbit: 0, 90 (June), 180 or 270 (December).",
    )

    @field_validator("positions")
    @classmethod
    def _quarters(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if set(value) - set(_LONGER) or len(set(value)) < len(value):
            raise ValueError("Each place is 0, 90, 180 or 270, given once.")
        return value


class DaylightGenerator:
    ref = "flashtap.daylight"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return DaylightParams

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
        position = rng.choice(cast("DaylightParams", params).positions)
        answer = _LONGER[position]
        others = [k for k in _HALVES if k != answer]
        shown = [answer, *rng.sample(others, min(len(others), (step.choices or len(_HALVES)) - 1))]
        rng.shuffle(shown)
        options = tuple(
            BuiltOption(
                id=k,
                label=k,
                word=k,
                correct=k == answer,
                feedback=f"Yes! {_WHY[k]}" if k == answer else "No, look which way the Earth leans.",
                distractor=None if k == answer else dx.SAME_CATEGORY,
            )
            for k in shown
        )
        return BuiltRound(
            prompt=_PROMPT,
            say=_PROMPT,
            options=options,
            answer=answer,
            key={"option": answer},
            stimulus={"mechanic": "select_one", "drawing": DaylightDrawing(position=position).model_dump(mode="json")},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if response_option(response) == key.get("option"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=dx.SAME_CATEGORY)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        return len({_LONGER[p] for p in cast("DaylightParams", params).positions})
