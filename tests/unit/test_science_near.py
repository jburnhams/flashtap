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


def _data(near, trap=None):
    def item(ident, category, trap=None):
        return {"id": ident, "label": ident, "picture": "coat", "category": category, "fact": "f", "trap": trap}

    return ScienceClassifyData.model_validate(
        {
            "items": [
                item("coat", "cold"),
                item("socks", "spare", trap),
                item("apple", "snack"),
                item("pear", "snack"),
                item("bed", "tired"),
            ],
            "prompts": [
                {"category": "cold", "prompt": "Cold?", "near": near},
                {"category": "snack", "prompt": "Food?"},
            ],
        }
    )


def _rounds(data, choices, **params):
    step = Step(label="step", scaffolding="supported", choices=choices)
    params = ScienceClassifyParams(categories=("cold", "snack"), **params)
    seen: dict[str, list[set[str]]] = {}
    for seed in range(80):
        built = ScienceClassifyGenerator().generate(
            cast("VerificationContext", None), params, data, Wording(), step, random.Random(seed)
        )
        seen.setdefault(built.prompt, []).append({o.id for o in built.options})
    assert set(seen) == {"Cold?", "Food?"}
    return seen


def test_near_items_are_picked_first_even_from_outside_the_steps_categories():
    seen = _rounds(_data(["socks"]), 2)
    assert all(ids == {"coat", "socks"} for ids in seen["Cold?"])
    assert all("socks" not in ids for ids in seen["Food?"])


def test_the_other_places_are_still_filled():
    for ids in _rounds(_data(["socks"]), 3)["Cold?"]:
        assert len(ids) == 3
        assert {"coat", "socks"} < ids


def test_a_step_without_traps_skips_a_near_trap():
    assert all("socks" not in ids for ids in _rounds(_data(["socks"], "a_trap"), 2, include_traps=False)["Cold?"])


@pytest.mark.parametrize(("near", "why"), [(["hat"], "not in `items`"), (["coat"], "right answers")])
def test_near_must_name_wrong_answers(near, why):
    with pytest.raises(ValidationError, match=why):
        _data(near)
