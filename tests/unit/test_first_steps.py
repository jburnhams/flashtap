"""First steps that start small: one number for odd or even, a short queue of animals, and no harder step unmet."""

from __future__ import annotations

import random
from collections import Counter
from typing import Any

import pytest
from pydantic import ValidationError
from strata_python.templates import BuiltRound, Step, VerificationContext, Wording
from strata_python.templates.verify import verify_template

from flashtap import distractors as dx
from flashtap.mechanics import Mode
from flashtap.templates.domains import calculation, position
from flashtap.templates.families.fractions_measures_space import RowPositionParams
from flashtap.templates.registry import default_registry
from flashtap.templates.seed import build_verification_context
from tests import _synthetic as syn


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
    seen: Counter[int] = Counter()
    slips = 0
    for r in _queues(top):
        row: list[str] = [p.removeprefix("noto:") for p in r.stimulus["display"]["items"]]
        assert len(row) == len(set(row)) == top
        ends = r.prompt.removeprefix("How many are between ").removesuffix("?").split(" and ")
        a, b = sorted(row.index(names[e]) for e in ends)
        right = b - a - 1
        assert right >= 1
        assert [o.id for o in r.options if o.correct] == [str(right)]
        assert len(r.options) == 3
        over = {o.id for o in r.options if int(o.id) > right}
        # both ends counted in leads the tiles over the answer; some rounds have none over, or it would never be the largest
        assert not over or str(right + 2) in over
        slips += any(o.distractor == dx.ENDS_COUNTED and o.id == str(right + 2) for o in r.options)
        seen[right] += 1
    assert slips > 100  # of 200
    assert set(seen) == set(range(1, top - 1))
    # "one" is no safer a guess than any other: each comes up about as often
    assert max(seen.values()) < 2 * min(seen.values())
    gen = default_registry().get("flashtap.row_position", 1)
    params = RowPositionParams(kind="how_many_between", top=top)
    step = Step(label="s", scaffolding="independent", choices=3)
    # what Verify holds a step's variety to, or no short queue could ever be a first step
    assert gen.expected_cardinality(params, gen.DataModel(), step) == len(seen)


@pytest.mark.parametrize("top", [None, 4])
def test_a_short_queue_passes_verify(top: int | None) -> None:
    """Three different answers are asked of a step that can give them; the shortest queues only ever have one or two."""
    params = {"kind": "how_many_between"} | ({} if top is None else {"top": top})
    template = syn.synthetic_mode_template(Mode.NEXT_TO, "flashtap.row_position", params=params)
    # one step, as a template's own steps may set a `top` of their own
    template = template.model_copy(update={"steps": (template.steps[0].model_copy(update={"params": {}}),)})
    report = verify_template(template, default_registry(), build_verification_context(), mode="draft", seeds=200)
    assert not [i for i in report.issues if i.severity == "error"]


@pytest.mark.parametrize("top", [None, 0, 1])
def test_first_sounds_passes_verify_at_every_size(top: int | None) -> None:
    """One letter has no second pair to cross for its sample wrong answer, which crashed the scoring check."""
    params = {"variant": "first_sounds", "choices": 3} | ({} if top is None else {"top": top})
    template = syn.synthetic_mode_template(Mode.FIRST_SOUNDS, "flashtap.arrangement_maths", params=params)
    template = template.model_copy(update={"steps": (template.steps[0].model_copy(update={"params": {}}),)})
    report = verify_template(template, default_registry(), build_verification_context(), mode="draft", seeds=200)
    assert not [i for i in report.issues if i.severity == "error"]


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
