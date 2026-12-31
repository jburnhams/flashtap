"""`flashtap.authored_sort` sorts a template's own things into its own groups."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, Wording, verify_template

from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import build_template_round, built_round_to_api
from flashtap.templates.seed import build_verification_context
from tests._synthetic import synthetic_template

SHAPES = {"flat shapes": ["circle", "square", "triangle", "oblong"], "solid shapes": ["ball", "box", "can", "cone"]}


def _build(params: dict, seed: int = 1, choices: int | None = None):
    generator = default_registry().get("flashtap.authored_sort", 1)
    step = Step(label="s", scaffolding="supported", choices=choices)
    built = generator.generate(
        None, generator.ParamsModel.model_validate(params), generator.DataModel(), Wording(), step, random.Random(seed)
    )
    return generator, built


def test_things_from_every_group_are_sorted_into_the_groups() -> None:
    sizes = set()
    for seed in range(40):
        generator, built = _build({"groups": SHAPES, "why": "A solid can be picked up.", "hint": "Is it flat?"}, seed)
        assert len(built.pieces) == 4
        assert [p.word for p in built.places] == list(SHAPES)
        assert all(p.holds == len(p.takes) >= 1 for p in built.places)
        sizes.add(tuple(p.holds for p in built.places))
        right = dict(built.key["expected_labels"])
        assert generator.check(built.key, {"placement": right}).correct
        wrong = {**right, next(iter(right)): "g1" if right[next(iter(right))] == "g0" else "g0"}
        assert not generator.check(built.key, {"placement": wrong}).correct
        assert built.done_feedback.endswith("A solid can be picked up.")
        assert built.stimulus["miss"] == "Is it flat?"
    assert len(sizes) > 1
    sample = generator.sample_responses(built, built.key)
    assert all(generator.check(built.key, r).correct for r in sample.valid)
    assert not any(generator.check(built.key, r).correct for r in sample.invalid)
    assert not generator.check(built.key, {}).correct
    assert len(_build({"groups": SHAPES}, choices=6)[1].pieces) == 6


def test_pictures_are_drawn_for_things_and_groups() -> None:
    groups = {"animals": ["cat", "dog"], "food": ["apple", "cake"]}
    pictures = {"cat": "noto:cat", "dog": "noto:dog", "apple": "noto:red-apple", "cake": "noto:shortcake"}
    built = _build({"groups": groups, "pictures": pictures})[1]
    assert all(p.picture for p in built.pieces)


@pytest.mark.parametrize(
    "params",
    [
        {"groups": {"one": ["a"]}},
        {"groups": {"a": ["x"], "b": []}},
        {"groups": {"a": ["x"], "b": ["x"]}},
        {"groups": SHAPES, "pictures": {"circle": "noto:cat"}},
        {"groups": SHAPES, "pictures": {"nothing": "noto:cat"}},
        {"groups": {"a": ["x"], "b": ["y"]}, "pictures": {"x": "cat", "y": "noto:dog"}},
    ],
)
def test_a_sort_that_could_not_be_played_is_refused(params: dict) -> None:
    generator = default_registry().get("flashtap.authored_sort", 1)
    with pytest.raises(ValidationError):
        generator.ParamsModel.model_validate(params)


def test_a_template_of_it_passes_the_sweep_and_reaches_the_board() -> None:
    template = synthetic_template(
        "syn_authored_sort",
        "flashtap.authored_sort",
        params={"groups": SHAPES},
        mechanic="sort",
        scoring="arrangement_match",
    )
    ctx = build_verification_context()
    report = verify_template(template, default_registry(), ctx, seeds=200)
    assert not [i for i in report.issues if i.severity == "error"], report.issues
    shown = built_round_to_api(build_template_round(None, template.id, level=0, seed=3, spec_override=template))
    assert shown.interaction == "sort"
    assert len(shown.places) == 2


@pytest.mark.parametrize(
    ("why", "names_it"), [("You can sort these.", False), ("A can is solid.", True), ("Cans roll.", True)]
)
def test_an_everyday_word_names_a_thing_only_as_a_noun(why: str, names_it: bool) -> None:
    drawn = set()
    for seed in range(40):
        built = _build({"groups": SHAPES, "why": why}, seed)[1]
        there = "can" in {p.word for p in built.pieces}
        assert built.done_feedback.endswith(why) == (there or not names_it)
        drawn.add(there)
    assert drawn == {True, False}
