"""Where the things of a counting picture go, and how large they are drawn.

The owner, 2027-01-01, of Quick look: "the items are too small. Arguably they should all be same size so as to make
consistent but size should still be bigger", the space shared out by the most there can be. So a picture is a wide one
(a screen has more width than height to spare) cut into `room` places, no fewer than a step ever shows, and each thing
fills its place whatever the count is: one duck is drawn as large as five, and its size says nothing of how many.

`strata_python.arrange` made these layouts until 0.163.0, as points in a square with no size, which had to be drawn
small enough for the most crowded picture it can make.
"""

from __future__ import annotations

import functools
import math
import random
from dataclasses import dataclass
from itertools import pairwise

from strata_python.arrange import Kind

FILLS = 0.84  # how much of its place a thing takes: what is left keeps neighbours apart and lets scattered ones stray


@dataclass(frozen=True)
class LaidOut:
    points: list[tuple[float, float]]  # the middle of each, as shares of the picture's width and height
    aspect: float  # width over height
    size: float  # a thing's width over the picture's


def lay_out(kind: Kind, n: int, room: int, seed: int = 0, rows: int = 1) -> LaidOut:
    """`n` things laid out as `kind`, each as large as `room` of them would be. Only "scattered" uses the seed, and it wants
    more room than there are ever things, or it is an array. `rows` is for a line alone: the rows its places are in, when
    it is to be the size of a scatter with as much room."""
    if not 1 <= n <= room:
        raise ValueError(f"cannot lay out {n} things where there is room for {room}")
    if kind == "line" and n > math.ceil(room / rows):
        raise ValueError(f"a line of {n} does not fit {room} places in {rows} rows")
    if kind == "line":
        return _rows([n], math.ceil(room / rows), rows)
    if kind == "array":
        # Two rows, the lower never longer and never one left by itself: 5 is three and two, 7 four and three.
        upper = n if n < 4 else math.ceil(n / 2)
        return _rows([upper, n - upper] if n > upper else [n], max(3, math.ceil(room / 2)), 2)
    if kind == "circle":
        return _ring(n, room)
    return _scatter(n, room, random.Random(seed))  # noqa: S311 - a seeded layout, not a secret


def _rows(rows: list[int], across: int, down: int) -> LaidOut:
    left, top = (across - rows[0]) / 2, (down - len(rows)) / 2
    points = [_at(left + i + 0.5, top + r + 0.5, across, down) for r, count in enumerate(rows) for i in range(count)]
    return LaidOut(points, across / down, _round(FILLS / across))


def _ring(n: int, room: int) -> LaidOut:
    points, size = _ring_of(n, room)
    return LaidOut(list(points), 2, size)


@functools.cache  # the search walks a 720-point oval up to ninety times: a sweep of a template asks thousands of times
def _ring_of(n: int, room: int) -> tuple[tuple[tuple[float, float], ...], float]:
    """Round an oval twice as wide as it is tall, from the top, the same way round it between each and the next."""
    steps = 720
    size = 0.0
    oval: list[tuple[float, float]] = []
    # The larger the things the smaller the oval their middles go round, so the size is what fits `room` of them on it.
    for tenths in range(100, 10, -1):
        size = tenths / 200
        a, b = 1 - size / 2, 0.5 - size / 2
        oval = [
            (a * math.sin(2 * math.pi * i / steps), -b * math.cos(2 * math.pi * i / steps)) for i in range(steps + 1)
        ]
        placed = _along(oval, room)
        if all(
            max(abs(p[0] - q[0]), abs(p[1] - q[1])) * 0.95 >= size for i, p in enumerate(placed) for q in placed[:i]
        ):
            break
    points = [(0.0, 0.0)] if n == 1 else _along(oval, n)
    return tuple(_at(x + 1, y + 0.5, 2, 1) for x, y in points), _round(size / 2)


def _along(path: list[tuple[float, float]], n: int) -> list[tuple[float, float]]:
    """`n` points along a closed path, the same distance along it apart."""
    gone = [0.0]
    for p, q in pairwise(path):
        gone.append(gone[-1] + math.dist(p, q))
    return [path[next(i for i, d in enumerate(gone) if d >= gone[-1] * k / n - 1e-9)] for k in range(n)]


def _scatter(n: int, room: int, rng: random.Random) -> LaidOut:
    down = 2
    while 2 * down * down < room:
        down += 1
    across = 2 * down
    stray = (1 - FILLS) / 2
    points = [
        _at(
            place % across + 0.5 + rng.uniform(-stray, stray),
            place // across + 0.5 + rng.uniform(-stray, stray),
            across,
            down,
        )
        for place in sorted(rng.sample(range(across * down), n))  # in reading order, as a learner counts them
    ]
    return LaidOut(points, across / down, _round(FILLS / across))


def _at(x: float, y: float, across: float, down: float) -> tuple[float, float]:
    return _round(x / across), _round(y / down)


def _round(v: float) -> float:
    return round(v, 4)
