"""A north-up plan of a village: which place is north of the school, or which way it is."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import EmptyModel, Step, VerificationContext, Wording

from flashtap.templates.families.maps_cycles import HotspotMapGenerator, HotspotMapParams

_AT = {"north": (0.5, 1 / 6), "east": (5 / 6, 0.5), "south": (0.5, 5 / 6), "west": (1 / 6, 0.5)}


def _build(ask: str, seed: int):
    return HotspotMapGenerator().generate(
        VerificationContext(),
        HotspotMapParams(variant="compass", ask=ask),  # type: ignore[arg-type]
        EmptyModel(),
        Wording(),
        Step(label="Plan", scaffolding="independent"),
        random.Random(seed),
    )


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("ask", ["place", "direction"])
def test_the_answer_is_the_place_drawn_that_way(ask: str, seed: int) -> None:
    built = _build(ask, seed)
    drawn = built.stimulus["map"]
    assert drawn["compass"]
    at = {p["label"]: (p["x"], p["y"]) for p in drawn["places"]}
    assert at["school"] == (0.5, 0.5)
    if ask == "place":
        label = next(o.label for o in built.options if o.correct)
        assert at[label] == pytest.approx(_AT[built.answer])  # type: ignore[index]
        assert [r["id"] for r in drawn["regions"]] == [o.id for o in built.options]
    else:
        place = built.prompt.removeprefix("Which way is the ").removesuffix(" from the school?")
        assert at[place] == pytest.approx(_AT[built.answer])  # type: ignore[index]
        assert not drawn["regions"]


@pytest.mark.parametrize(
    "params", [{"variant": "compass", "map_id": "uk"}, {"variant": "find"}, {"variant": "squares", "map_id": "uk"}]
)
def test_a_map_is_named_only_where_one_is_used(params: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        HotspotMapParams(**params)  # type: ignore[arg-type]


def _squares(ask: str, side: int, seed: int, choices: int | None = None):
    return HotspotMapGenerator().generate(
        VerificationContext(),
        HotspotMapParams(variant="squares", ask=ask, side=side),  # type: ignore[arg-type]
        EmptyModel(),
        Wording(),
        Step(label="Squares", scaffolding="independent", choices=choices),
        random.Random(seed),
    )


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("side", [2, 3, 4])
def test_the_square_to_tap_is_over_its_letter_and_beside_its_number(side: int, seed: int) -> None:
    built = _squares("place", side, seed)
    drawn = built.stimulus["map"]
    assert built.prompt == f"Tap square {built.answer}."
    assert [r["id"] for r in drawn["regions"]] == [o.id for o in built.options]
    assert len(drawn["regions"]) == side * side
    assert not drawn["places"]  # a picture would name the square another way
    left, top = next(r for r in drawn["regions"] if r["id"] == built.answer)["points"][0]
    letter, number = str(built.answer)
    assert left == pytest.approx(("ABCD".index(letter) + 0.5) / (side + 0.6))
    assert top == pytest.approx((side - int(number) + 0.1) / (side + 0.6))


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("side", [2, 3, 4])
def test_the_named_thing_is_in_the_square_that_is_right(side: int, seed: int) -> None:
    built = _squares("direction", side, seed, choices=3)
    drawn = built.stimulus["map"]
    thing = built.prompt.removeprefix("Which square is the ").removesuffix(" in?")
    at = next(p for p in drawn["places"] if p["label"] == thing)
    letter, number = str(built.answer)
    assert at["x"] == pytest.approx(("ABCD".index(letter) + 1) / (side + 0.6))
    assert at["y"] == pytest.approx((side - int(number) + 0.6) / (side + 0.6))
    assert len(built.options) == 3
    # One shares its letter and the other its number, so both halves of the name are read.
    wrong = [o.id for o in built.options if not o.correct]
    assert sorted((w[0] == letter, w[1] == number) for w in wrong) == [(False, True), (True, False)]


def test_a_step_with_no_choices_is_built_again_as_it_was() -> None:
    for seed in range(10):
        plain = _squares("direction", 4, seed)
        assert len(plain.options) == 2
        assert _squares("direction", 4, seed, choices=2) == plain


def test_a_square_may_be_tapped_as_a_point() -> None:
    built = _squares("place", 3, 0)
    for region in built.stimulus["map"]["regions"]:
        x, y = (sum(p[i] for p in region["points"]) / 4 for i in (0, 1))
        assert HotspotMapGenerator().check(built.key, {"point": [x, y]}).correct == (region["id"] == built.answer)


def test_a_side_is_for_squares() -> None:
    for given in (HotspotMapParams(map_id="uk"), HotspotMapParams(variant="compass")):
        assert HotspotMapParams.model_validate(given.model_dump()) == given
    with pytest.raises(ValidationError, match="only for `squares`"):
        HotspotMapParams(map_id="uk", side=3)
