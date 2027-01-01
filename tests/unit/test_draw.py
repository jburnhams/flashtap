"""The engine's draw (`engine/draw.py`). The pinned draws were made by `strata_python.recommend.decide` too, on the day
Flashtap took the draw over (20,000 random ones agreed exactly): a change to any of them breaks the replay of every
decision since utility@53."""

import math
import random

import pytest

from flashtap.engine.draw import Open, draw

AREAS = [Open("a", 0.4, "x"), Open("b", 0.3, "x"), Open("c", -0.2, "y")]


def _picks(open_: list[Open], share: float = 0.5) -> str:
    return "".join(draw(open_, policy="utility@64", key=f"s:{i}", temperature=0.15, share=share)[1] for i in range(24))


def test_the_draws_made_before_are_made_again() -> None:
    chances, picked = draw(AREAS, policy="utility@64", key="s:0", temperature=0.15, share=0.1)
    assert (chances, picked) == ({"a": 0.6125698586099094, "b": 0.32666842403788704, "c": 0.06076171735220369}, "a")
    assert _picks(AREAS) == "acacaabcbcccccc" + "aaabbbaaa"
    assert _picks([c._replace(group=None) for c in AREAS]) == "acaaaabcbaacccc" + "aaabbbaaa"  # no areas: an even share


def test_the_uniform_share_goes_to_each_area_alike_and_the_order_given_changes_nothing() -> None:
    chances, _ = draw([c._replace(score=0.0) for c in AREAS], policy="p", key="k", temperature=0.15, share=1.0)
    assert chances == {"a": 0.25, "b": 0.25, "c": 0.5}
    shuffled = list(AREAS)
    random.Random(3).shuffle(shuffled)
    assert _picks(shuffled) == _picks(AREAS)
    assert sum(chances.values()) == pytest.approx(1.0)


def test_with_no_temperature_the_best_is_drawn_outside_the_uniform_share() -> None:
    chances, picked = draw(AREAS, policy="p", key="k", temperature=0.0, share=0.0)
    assert (chances, picked) == ({"a": 1.0, "b": 0.0, "c": 0.0}, "a")
    chances, _ = draw(AREAS, policy="p", key="k", temperature=0.0, share=0.1)
    assert chances == pytest.approx({"a": 0.925, "b": 0.025, "c": 0.05})


def test_what_cannot_be_drawn_from_is_refused() -> None:
    with pytest.raises(ValueError, match="same id"):
        draw([AREAS[0], AREAS[0]], policy="p", key="k", temperature=0.15, share=0.1)
    with pytest.raises(ValueError, match="finite"):
        draw([Open("a", math.inf, None)], policy="p", key="k", temperature=0.15, share=0.1)
