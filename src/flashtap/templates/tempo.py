"""`flashtap.tempo_compare`: two or three runs of the same beat, each heard from a button (`PitchLadder`), and one tap on
the faster or the slower. Only how far apart the beats come differs, so the round asks one thing, by ear alone.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap.mechanics import LadderPicture, LadderTone
from flashtap.templates.registry import response_option

# Milliseconds from one beat to the next: far apart in speed, then near, by how many sounds there are.
_GAPS = {False: {2: (280, 800), 3: (250, 500, 1000)}, True: {2: (350, 550), 3: (300, 450, 680)}}
_PITCHES = (220.0, 262.0, 330.0)
_BEATS, _MS, _VOLUME = 4, 150, 0.5


def _count(step: Step) -> int:
    """How many sounds a step compares."""
    return min(max(step.choices or 2, 2), 3)


class TempoCompareParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ask: Literal["faster", "slower"] = Field(default="faster", description="Which sound to tap.")
    near: bool = Field(default=False, description="Speeds close to one another, harder to tell apart.")


class TempoCompareGenerator:
    ref = "flashtap.tempo_compare"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return TempoCompareParams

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
        p = cast("TempoCompareParams", params)
        gaps = list(_GAPS[p.near][_count(step)])
        rng.shuffle(gaps)
        pitch = rng.choice(_PITCHES)
        tones = [
            LadderTone(key=str(i + 1), frequency=pitch, volume=_VOLUME, ms=_MS, beats=_BEATS, gap=gap)
            for i, gap in enumerate(gaps)
        ]
        # The faster sound has the shorter gap.
        best = (min if p.ask == "faster" else max)(tones, key=lambda t: t.gap).key
        prompt = f"Which sound is {p.ask}?"
        options = tuple(
            BuiltOption(
                id=t.key,
                label=f"sound {t.key}",
                word=f"sound {t.key}",
                correct=t.key == best,
                feedback=f"Yes! That one was {p.ask}."
                if t.key == best
                else "No, listen to how quickly the beats come.",
                distractor=None if t.key == best else dx.SAME_CATEGORY,
            )
            for t in tones
        )
        ladder = LadderPicture(title=prompt, tones=tones)
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=options,
            answer=best,
            key={"option": best},
            stimulus={"mechanic": "select_one", "ladder": ladder.model_dump(mode="json")},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if response_option(response) == key.get("option"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=dx.SAME_CATEGORY)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data
        return _count(step)
