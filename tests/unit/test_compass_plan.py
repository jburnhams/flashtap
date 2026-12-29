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


@pytest.mark.parametrize("params", [{"variant": "compass", "map_id": "uk"}, {"variant": "find"}])
def test_a_map_is_named_only_where_one_is_used(params: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        HotspotMapParams(**params)  # type: ignore[arg-type]
