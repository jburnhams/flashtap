"""`flashtap.array_count`: how many dots in an array (strata-react's `ArrayGrid`), one tap on a numeral.

The wrong numerals are the slips an array invites: the sides added instead of counted over, a row or a column missed
or counted twice, and a near number. A number that is two slips at once always takes the first one's reason.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.mechanics import ArrayDrawing
from flashtap.templates.registry import response_option


class ArrayCountParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_rows: int = Field(default=5, ge=2, le=10)
    max_columns: int = Field(default=5, ge=2, le=10)


class ArrayCountGenerator:
    ref = "flashtap.array_count"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ArrayCountParams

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
        p = cast("ArrayCountParams", params)
        rows, columns = rng.randint(2, p.max_rows), rng.randint(2, p.max_columns)
        n = rows * columns
        choices = step.choices or rounds.MIN_CHOICES
        # The reason is fixed by the number (the sum first), and only which numbers are shown is drawn.
        slips: dict[int, str] = {rows + columns: dx.WRONG_OPERATION}
        for k in (n - columns, n + columns, n - rows, n + rows, n - 1, n + 1):
            slips.setdefault(k, dx.NEAR_NUMBER)
        offered = [k for k in slips if k > 0 and k != n]
        wrong = {k: slips[k] for k in rng.sample(offered, min(choices - 1, len(offered)))}
        k = n + 2
        while len(wrong) < choices - 1:
            wrong.setdefault(k, dx.RANDOM)
            k += 1
        shown = [(n, ""), *wrong.items()]
        rng.shuffle(shown)
        said = f"{rows} rows of {columns} makes {n}."
        options = tuple(
            BuiltOption(
                id=f"n{k}",
                label=str(k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! {said}" if k == n else f"No, that's {k}.",
                distractor=why or None,
            )
            for k, why in shown
        )
        return BuiltRound(
            prompt="How many dots are there?",
            say="How many dots are there?",
            options=options,
            answer=f"n{n}",
            key={"option": f"n{n}", "distractors": {f"n{k}": why for k, why in wrong.items()}},
            stimulus={
                "mechanic": "select_one",
                "drawing": ArrayDrawing(rows=rows, columns=columns).model_dump(mode="json"),
            },
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        chosen = response_option(response)
        if chosen == key.get("option"):
            return Verdict(True, 1.0)
        reasons = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=reasons.get(chosen or ""))

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("ArrayCountParams", params)
        return len({r * c for r in range(2, p.max_rows + 1) for c in range(2, p.max_columns + 1)})
