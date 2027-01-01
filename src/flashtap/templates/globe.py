"""`flashtap.globe`: a dot on a globe strata-etch draws facing it (strata-react's `Globe` where there is no Etch), and one
tap on what is there: land or sea, then which continent, then which ocean.

The places are well inside what they are called, on the globe's own coarse coastline, so no round asks about a shore
or a border that a child could read either way.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap.mechanics import GlobeDrawing
from flashtap.templates.registry import response_option

# (latitude, longitude).
CONTINENTS: dict[str, tuple[tuple[int, int], ...]] = {
    "Africa": ((10, 20), (0, 22), (-18, 25), (20, 5)),
    "Europe": ((48, 2), (52, 20), (40, -4)),
    "Asia": ((45, 90), (60, 100), (32, 105), (22, 78)),
    "North America": ((45, -100), (55, -105), (35, -95), (64, -110)),
    "South America": ((-10, -55), (-25, -62), (-5, -65)),
    "Australia": ((-25, 134), (-23, 125), (-30, 145)),
    "Antarctica": ((-80, 30), (-78, 100), (-82, -20)),
}
OCEANS: dict[str, tuple[tuple[int, int], ...]] = {
    "Pacific Ocean": ((0, -140), (-20, -120), (25, -160), (10, 165)),
    "Atlantic Ocean": ((0, -25), (30, -45), (-30, -15), (45, -35)),
    "Indian Ocean": ((-20, 80), (-30, 90), (-10, 70)),
    "Arctic Ocean": ((87, 0), (82, -150), (85, 90)),
    "Southern Ocean": ((-65, 20), (-65, 100), (-62, -130)),
}
SURFACES: dict[str, tuple[tuple[int, int], ...]] = {
    "land": tuple(p for ps in CONTINENTS.values() for p in ps),
    "sea": tuple(p for ps in OCEANS.values() for p in ps),
}
PLACES = {"surface": SURFACES, "continent": CONTINENTS, "ocean": OCEANS}
_PROMPTS = {
    "surface": "Is the dot on land or on sea?",
    "continent": "Which continent is the dot on?",
    "ocean": "Which ocean is the dot in?",
}


class GlobeParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ask: Literal["surface", "continent", "ocean"] = Field(
        default="continent", description="What the round asks about the dot: land or sea, its continent, or its ocean."
    )
    names: tuple[str, ...] = Field(
        default=(), description="The only continents or oceans to use; none listed means all of them."
    )

    @model_validator(mode="after")
    def _choices(self) -> GlobeParams:
        places = PLACES[self.ask]
        unknown = sorted(set(self.names) - set(places))
        if unknown:
            raise ValueError(f"Not one of {', '.join(places)}: {', '.join(unknown)}.")
        if self.names and len(set(self.names)) < 2:
            raise ValueError("A round needs at least two names to choose between.")
        return self


class GlobeGenerator:
    ref = "flashtap.globe"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return GlobeParams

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

    @staticmethod
    def _names(params: GlobeParams) -> list[str]:
        return [n for n in PLACES[params.ask] if not params.names or n in params.names]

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
        asked = cast("GlobeParams", params)
        names = self._names(asked)
        answer = rng.choice(names)
        lat, lon = rng.choice(PLACES[asked.ask][answer])
        others = [n for n in names if n != answer]
        shown = [answer, *rng.sample(others, min(len(others), (step.choices or 3) - 1))]
        rng.shuffle(shown)
        options = tuple(
            BuiltOption(
                id=n,
                label=n,
                word=n,
                correct=n == answer,
                feedback=f"Yes! {_said(asked.ask, n)}" if n == answer else "No, look at the shapes around the dot.",
                distractor=None if n == answer else dx.SAME_CATEGORY,
            )
            for n in shown
        )
        prompt = _PROMPTS[asked.ask]
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=options,
            answer=answer,
            key={"option": answer},
            stimulus={"mechanic": "select_one", "drawing": GlobeDrawing(lat=lat, lon=lon).model_dump(mode="json")},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if response_option(response) == key.get("option"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=dx.SAME_CATEGORY)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        asked = cast("GlobeParams", params)
        return sum(len(PLACES[asked.ask][n]) for n in self._names(asked))


def _said(ask: str, name: str) -> str:
    if ask == "surface":
        return f"The dot is on the {name}."
    return f"That is {name}." if ask == "continent" else f"That is the {name}."
