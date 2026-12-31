"""`flashtap.sorting_key`: a yes/no key (strata-react's `BranchingKey`, only to read), a mystery thing described by
what it has, and one tap on which name the key leads it to. The description is the path to that name, so it always
agrees with the key.
"""

from __future__ import annotations

import random
from collections.abc import Iterator, Mapping
from typing import Any, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import KeyDrawing, KeyDrawingAsk, KeyDrawingName
from flashtap.templates.registry import response_option


class KeyEnd(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)


class KeyQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ask: str = Field(min_length=1, description="The yes/no question, such as 'Does it have legs?'.")
    yes_says: str = Field(min_length=1, description="The thing that answers yes, such as 'It has legs.'.")
    no_says: str = Field(min_length=1, description="The thing that answers no, such as 'It has no legs.'.")
    yes: KeyQuestion | KeyEnd
    no: KeyQuestion | KeyEnd


def _ends(node: KeyQuestion | KeyEnd, said: tuple[str, ...] = ()) -> Iterator[tuple[str, tuple[str, ...]]]:
    """Each name the key ends at, with what is said of the thing on the way there."""
    if isinstance(node, KeyEnd):
        yield node.name, said
        return
    yield from _ends(node.yes, (*said, node.yes_says))
    yield from _ends(node.no, (*said, node.no_says))


class SortingKeyParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    thing: str = Field(default="animal", min_length=1, description="What is being named, such as 'animal'.")
    key: KeyQuestion

    @model_validator(mode="after")
    def _names_each_thing_once(self) -> Self:
        ends = list(_ends(self.key))
        names = [name for name, _ in ends]
        if not 3 <= len(names) <= 6:
            raise ValueError("A key ends at 3 to 6 names.")
        if len(set(names)) < len(names):
            raise ValueError("A key names each thing once.")
        if len({" ".join(said) for _, said in ends}) < len(ends):
            raise ValueError("Each name is described differently, so a clue leads to one name.")
        return self


def _drawn(node: KeyQuestion | KeyEnd) -> KeyDrawingAsk | KeyDrawingName:
    if isinstance(node, KeyEnd):
        return KeyDrawingName(name=node.name)
    return KeyDrawingAsk(ask=node.ask, yes=_drawn(node.yes), no=_drawn(node.no))


class SortingKeyGenerator:
    ref = "flashtap.sorting_key"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SortingKeyParams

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
        p = cast("SortingKeyParams", params)
        ends = list(_ends(p.key))
        answer, said = rng.choice(ends)
        others = [name for name, _ in ends if name != answer]
        shown = [answer, *rng.sample(others, min(len(others), (step.choices or rounds.MIN_CHOICES) - 1))]
        rng.shuffle(shown)
        prompt = f"{' '.join(said)} Which {p.thing} is it?"
        options = tuple(
            BuiltOption(
                id=name,
                label=name,
                word=name,
                correct=name == answer,
                feedback=f"Yes! It is the {name}." if name == answer else "No, answer the questions one at a time.",
                distractor=None if name == answer else dx.SAME_CATEGORY,
            )
            for name in shown
        )
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=options,
            answer=answer,
            key={"option": answer},
            stimulus={
                "mechanic": "select_one",
                "drawing": KeyDrawing(key=cast("KeyDrawingAsk", _drawn(p.key))).model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if response_option(response) == key.get("option"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=dx.SAME_CATEGORY)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        return len(list(_ends(cast("SortingKeyParams", params).key)))
