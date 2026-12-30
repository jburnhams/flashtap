"""`flashtap.particle_state`: particles moving in a box (strata-react's `ParticleBox`), one tap on solid, liquid or
gas. Close in a pattern and shaking is a solid, close and jumbled and sliding a liquid, far apart and flying a gas.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Verdict
from strata_python.science import PARTICLE_STATES
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap.mechanics import ParticleDrawing
from flashtap.templates.registry import response_option

# The shared table `check_particles` scores models against, so this round cannot drift from it.
STATES: dict[str, ParticleDrawing] = {
    state: ParticleDrawing(spacing=s.spacing, arrangement=s.arrangement, motion=s.motion)
    for state, s in PARTICLE_STATES.items()
}
_WHY = {
    "solid": "They are close together in a pattern, and only shake.",
    "liquid": "They are close together but jumbled, and slide past each other.",
    "gas": "They are far apart and fly about.",
}


class ParticleStateGenerator:
    ref = "flashtap.particle_state"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return _Params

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
        del ctx, params, data, wording
        answer = rng.choice(list(STATES))
        others = [s for s in STATES if s != answer]
        shown = [answer, *rng.sample(others, min(len(others), (step.choices or len(STATES)) - 1))]
        rng.shuffle(shown)
        said = f"a {answer}. {_WHY[answer]}"
        options = tuple(
            BuiltOption(
                id=s,
                label=s,
                word=s,
                correct=s == answer,
                feedback=f"Yes! It is {said}" if s == answer else "No, look again at how they sit and move.",
                distractor=None if s == answer else dx.SAME_CATEGORY,
            )
            for s in shown
        )
        return BuiltRound(
            prompt="Is this a solid, a liquid or a gas?",
            say="Is this a solid, a liquid or a gas?",
            options=options,
            answer=answer,
            key={"option": answer},
            stimulus={"mechanic": "select_one", "drawing": STATES[answer].model_dump(mode="json")},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if response_option(response) == key.get("option"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=dx.SAME_CATEGORY)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return len(STATES)


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
