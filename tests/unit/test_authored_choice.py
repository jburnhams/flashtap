"""`flashtap.authored_choice` draws the questions a template writes."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, Wording

from flashtap.templates.registry import default_registry

POOL = [
    {"question": "Which day is written correctly?", "answer": "Monday", "others": ["monday", "Munday"]},
    {"question": "Which has a capital?", "answer": "Sam", "others": ["sam"], "why": "Names start with a capital."},
]


def test_a_round_draws_one_authored_question_with_one_right_tile() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({"one_of": POOL})
    step = Step.model_construct(id="s", choices=3, params={}, level=0)
    seen: set[str] = set()
    for seed in range(40):
        built = generator.generate(
            None, params, generator.DataModel(), Wording(success="{answer} it is."), step, random.Random(seed)
        )
        right = [o for o in built.options if o.correct]
        assert [o.id for o in right] == [built.answer]
        assert right[0].feedback == f"{right[0].label} it is."
        assert len(built.options) == (3 if built.prompt == POOL[0]["question"] else 2)
        assert generator.check(built.key, {"option_id": built.answer}).correct
        seen.add(right[0].label)
    assert seen == {"Monday", "Sam"}


def test_a_wrong_tile_may_not_repeat_the_answer() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    with pytest.raises(ValidationError, match="different"):
        generator.ParamsModel.model_validate({"question": "Q?", "answer": "cat", "others": ["cat"]})
