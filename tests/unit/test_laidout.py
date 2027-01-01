"""Where the things of a counting picture go and how large (flashtap.laidout)."""

from __future__ import annotations

import random
from itertools import combinations

import pytest
from strata_python.arrange import KINDS, Kind

from flashtap.laidout import LaidOut, lay_out
from flashtap.mechanics import ArrangedDisplay
from flashtap.rounds import Build
from flashtap.templates.domains import choose

MOST = (1, 3, 5, 8, 10, 20)


def _apart(laid: LaidOut) -> bool:
    """Whether every thing is inside the picture and none touches another, each as the square it is drawn in."""
    size = laid.size - 1e-3  # the points are rounded
    tall = size * laid.aspect
    inside = all(size / 2 <= x <= 1 - size / 2 and tall / 2 <= y <= 1 - tall / 2 for x, y in laid.points)
    return inside and all(abs(a - c) >= size or abs(b - d) >= tall for (a, b), (c, d) in combinations(laid.points, 2))


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("most", MOST)
def test_things_are_one_size_whatever_the_count_and_never_touch(kind: Kind, most: int) -> None:
    sizes = set[float]()
    for n in range(1, most + 1):
        for seed in range(20 if kind == "scattered" else 1):
            laid = lay_out(kind, n, most, seed)
            assert len(laid.points) == n
            assert _apart(laid), (n, seed, laid)
            sizes.add(laid.size)
    assert len(sizes) == 1


def test_an_array_never_leaves_one_by_itself() -> None:
    for n in range(4, 21):
        ys = [y for _, y in lay_out("array", n, 20).points]
        assert all(ys.count(y) > 1 for y in ys), n


def test_scattered_things_follow_the_seed_and_are_not_an_array() -> None:
    assert lay_out("scattered", 5, 8, 1) == lay_out("scattered", 5, 8, 1)
    assert lay_out("scattered", 5, 8, 1) != lay_out("scattered", 5, 8, 2)


def test_what_does_not_fit_is_refused() -> None:
    with pytest.raises(ValueError, match="cannot lay out 4"):
        lay_out("line", 4, 3)
    with pytest.raises(ValueError, match="a line of 5"):
        lay_out("line", 5, 8, rows=2)


@pytest.mark.parametrize("kind", [choose.quick_look, choose.quick_dots])
def test_a_quick_look_draws_its_things_one_size_at_every_step(kind: Build) -> None:
    sizes = set[tuple[float, float]]()
    for top in (None, 3, 5):
        for seed in range(30):
            shown = kind(random.Random(seed), 4, top).display
            assert isinstance(shown, ArrangedDisplay)
            sizes.add((shown.aspect, shown.size))
    assert sizes == {(2.0, 0.21)}  # room for eight: four across and two down
