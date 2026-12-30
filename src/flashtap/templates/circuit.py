"""`flashtap.circuit`: a cell, a switch and a lamp on a bench (strata-react's `CircuitBench`, only to look at), and
one tap on whether the lamp will light. It lights only when the wires make a whole loop and the switch is on.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap.mechanics import CircuitDrawing
from flashtap.templates.registry import response_option

_LOOP = (("cell.a", "switch.a"), ("switch.b", "lamp.a"), ("lamp.b", "cell.b"))
_WHY = {
    "whole": "The wires make a whole loop and the switch is on.",
    "off": "The switch is off, so the loop is open there.",
    "gap": "A wire is missing, so the loop has a gap.",
}
_PROMPT = "Will the lamp light?"


class CircuitGenerator:
    ref = "flashtap.circuit"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return EmptyModel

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
        del ctx, params, data, wording, step
        # A lamp that lights as often as not: the two ways to fail share the other half.
        how = "whole" if rng.random() < 0.5 else rng.choice(("off", "gap"))
        wires = list(_LOOP)
        if how == "gap":
            del wires[rng.randrange(len(wires))]
        answer = "yes" if how == "whole" else "no"
        options = tuple(
            BuiltOption(
                id=k,
                label=k,
                word=k,
                correct=k == answer,
                feedback=f"Yes! {_WHY[how]}" if k == answer else "No, follow the wires all the way round.",
                distractor=None if k == answer else dx.OTHER_SIDE,
            )
            for k in ("yes", "no")
        )
        return BuiltRound(
            prompt=_PROMPT,
            say=_PROMPT,
            options=options,
            answer=answer,
            key={"option": answer},
            stimulus={
                "mechanic": "select_one",
                "drawing": CircuitDrawing(wires=wires, on=how != "off").model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if response_option(response) == key.get("option"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=dx.OTHER_SIDE)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return 2
