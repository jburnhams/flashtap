"""First steps that start small: one number for odd or even, a short queue of animals, and no harder step unmet."""

from __future__ import annotations

import random
from typing import Any

import pytest
from pydantic import ValidationError
from strata_python.templates import BuiltRound, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap.templates.domains import calculation, position
from flashtap.templates.families.fractions_measures_space import RowPositionParams
from flashtap.templates.registry import default_registry


def _queues(top: int, choices: int = 3) -> list[BuiltRound]:
    gen = default_registry().get("flashtap.row_position", 1)
    params = RowPositionParams(kind="how_many_between", top=top)
    step = Step(label="s", scaffolding="independent", choices=choices)
    return [
        gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
        for seed in range(200)
    ]


@pytest.mark.parametrize("top", [3, 4, 5, 7])
def test_a_queue_of_animals_is_counted_between_two_of_them(top: int) -> None:
    names = {name: picture.removeprefix("noto:") for picture, name in position.ANIMALS}
    seen: set[int] = set()
    for r in _queues(top):
        row: list[str] = [p.removeprefix("noto:") for p in r.stimulus["display"]["items"]]
        assert len(row) == len(set(row)) == top
        ends = r.prompt.removeprefix("How many are between ").removesuffix("?").split(" and ")
        a, b = sorted(row.index(names[e]) for e in ends)
        right = b - a - 1
        assert right >= 1
        assert [o.id for o in r.options if o.correct] == [str(right)]
        assert len(r.options) == 3
        assert str(right + 2) in {o.id for o in r.options if o.distractor == dx.ENDS_COUNTED}
        seen.add(right)
    assert seen == set(range(1, top - 1))
    gen = default_registry().get("flashtap.row_position", 1)
    params = RowPositionParams(kind="how_many_between", top=top)
    step = Step(label="s", scaffolding="independent", choices=3)
    # what Verify holds a step's variety to, or no short queue could ever be a first step
    assert gen.expected_cardinality(params, gen.DataModel(), step) == len(seen)


def test_a_queue_has_a_shortest_and_a_longest() -> None:
    for top in (2, 8):
        with pytest.raises(ValidationError, match="a queue"):
            RowPositionParams(kind="how_many_between", top=top)


def test_odd_or_even_has_a_step_of_one_single_digit_number() -> None:
    def shown(top: int) -> set[str]:
        bodies: list[Any] = [calculation.odd_even(random.Random(s), 2, top) for s in range(200)]
        assert all([o.word for o in b.options] == ["odd", "even"] for b in bodies)
        return {b.show for b in bodies}

    assert shown(calculation.NUMERAL_TO_9) == {str(n) for n in range(1, 10)}
    assert shown(calculation.NUMERAL_TO_20) == {str(n) for n in range(1, 21)}
