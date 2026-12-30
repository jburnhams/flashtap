"""`flashtap.food_web`: a food web drawn from the template's own arrows (strata-react's `FoodWeb`, read only), and one
tap on what eats something, or on what something eats. The wrong tile worth having is the arrow read backwards.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import FoodWebDrawing
from flashtap.templates.registry import response_option


class FoodWebParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    arrows: tuple[tuple[str, str], ...] = Field(
        min_length=2,
        max_length=8,
        description="Each is `[food, eater]`, such as `['grass','rabbit']`, in plain lower-case names.",
    )

    @property
    def organisms(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(name for arrow in self.arrows for name in arrow))

    @model_validator(mode="after")
    def _is_a_web(self) -> Self:
        if any(not name or name != " ".join(name.split()) for name in self.organisms):
            raise ValueError("Each arrow joins named things, with no spare spaces in a name.")
        if any(food == eater for food, eater in self.arrows):
            raise ValueError("Each arrow joins two different named things.")
        if len(set(self.arrows)) < len(self.arrows):
            raise ValueError("An arrow is given once.")
        if any((eater, food) in self.arrows for food, eater in self.arrows):
            raise ValueError("Two things cannot each eat the other.")
        if not 3 <= len(self.organisms) <= 6:
            raise ValueError("A web has 3 to 6 things in it.")
        return self


def _asks(p: FoodWebParams) -> list[tuple[str, str, str, list[str]]]:
    """Each question that has one right tile among others: (verb, subject, right answer, wrong answers)."""
    out: list[tuple[str, str, str, list[str]]] = []
    for subject in p.organisms:
        eaters = [e for f, e in p.arrows if f == subject]
        foods = [f for f, e in p.arrows if e == subject]
        for verb, right in (("eats", eaters), ("is eaten by", foods)):
            wrong = [o for o in p.organisms if o != subject and o not in right]
            out += [(verb, subject, answer, wrong) for answer in right if wrong]
    return out


class FoodWebGenerator:
    ref = "flashtap.food_web"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return FoodWebParams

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
        p = cast("FoodWebParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        asks = [a for a in _asks(p) if len(a[3]) >= choices - 1]
        if not asks:
            raise ValueError(f"No question about this web has {choices} different answers to offer.")
        verb, subject, answer, others = rng.choice(asks)
        prompt = f"Which one eats the {subject}?" if verb == "eats" else f"Which one does the {subject} eat?"
        # The arrow read the wrong way comes first, so it is among the tiles whenever there is one.
        backwards = [o for o in others if ((o, subject) if verb == "eats" else (subject, o)) in p.arrows]
        rest = rng.sample([o for o in others if o not in backwards], len(others) - len(backwards))
        wrong = (backwards + rest)[: choices - 1]
        why = {o: dx.OTHER_SIDE if o in backwards else dx.SAME_CATEGORY for o in wrong}
        said = f"The {answer} eats the {subject}." if verb == "eats" else f"The {subject} eats the {answer}."
        shown = [answer, *wrong]
        rng.shuffle(shown)
        options = tuple(
            BuiltOption(
                id=o,
                label=o,
                word=o,
                correct=o == answer,
                feedback=f"Yes! {said}" if o == answer else "No, follow the arrows from food to eater.",
                distractor=why.get(o),
            )
            for o in shown
        )
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=options,
            answer=answer,
            key={"option": answer, "distractors": why},
            stimulus={
                "mechanic": "select_one",
                "drawing": FoodWebDrawing(organisms=list(p.organisms), arrows=list(p.arrows)).model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        chosen = response_option(response)
        if chosen == key.get("option"):
            return Verdict(True, 1.0)
        reasons = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=reasons.get(chosen or ""))

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        choices = step.choices or rounds.MIN_CHOICES
        return len({a[2] for a in _asks(cast("FoodWebParams", params)) if len(a[3]) >= choices - 1})
