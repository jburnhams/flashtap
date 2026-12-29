"""A `flashtap.science_classify` question's `near` items are its first wrong answers."""

import random
from typing import cast

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, VerificationContext, Wording

from flashtap.templates.track_b.science import (
    ScienceClassifyData,
    ScienceClassifyGenerator,
    ScienceClassifyParams,
)


def _data(near):
    def item(ident, category):
        return {"id": ident, "label": ident, "picture": "coat", "category": category, "fact": "f"}

    return ScienceClassifyData.model_validate(
        {
            "items": [item("coat", "cold"), item("socks", "spare"), item("apple", "snack"), item("bed", "tired")],
            "prompts": [
                {"category": "cold", "prompt": "Cold?", "near": near},
                {"category": "snack", "prompt": "Food?"},
            ],
        }
    )


def test_near_items_are_offered_first_even_from_outside_the_steps_categories():
    step = Step(label="two", scaffolding="supported", choices=2)
    params = ScienceClassifyParams(categories=("cold", "snack"))
    for seed in range(50):
        built = ScienceClassifyGenerator().generate(
            cast("VerificationContext", None), params, _data(["socks"]), Wording(), step, random.Random(seed)
        )
        if built.prompt == "Cold?":
            assert {o.id for o in built.options} == {"coat", "socks"}


def test_near_must_name_items():
    with pytest.raises(ValidationError, match="not in `items`"):
        _data(["hat"])
