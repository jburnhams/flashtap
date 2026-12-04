"""Counting pictures with structure (0.46.0): a ten frame, a rekenrek and a number bond, each drawn by strata-react
(`TenFrame`, `Rekenrek`, `NumberBond`) as the big picture, with numerals to pick from.

The structure is the point: a ten frame and a rekenrek show a number as a whole and in its parts (five and the rest),
so a learner sees ten as two fives, which the bare numeral does not. A number bond shows the whole and a part with
the other part left empty. Each round asks for one number; the tiles are numerals, MOST at a time, as the other
number kinds.
"""

import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.kinds.counting import word
from flashtap.mechanics import BondDrawing, Option, RekenrekDrawing, TenFrameDrawing

MOST = 4  # numerals to pick from at most

# The steps' `top`: the most counters, beads or whole the round may show (the template's levels set it).
TEN_FRAME_TO_10, TEN_FRAME_TO_20 = 10, 20
REKENREK_TO_10, REKENREK_TO_20 = 10, 20
BOND_TO_5, BOND_TO_10, BOND_TO_20 = 5, 10, 20


def _numeral(n: int, correct: bool, feedback: str, why: str, reveal: str) -> Option:
    return Option(
        id=str(n),
        picture=str(n),
        word=str(n),  # a numeral, as the number kinds keep it: the test and a screen reader both read it
        correct=correct,
        feedback=feedback,
        distractor="" if correct else why,
        reveal=reveal if correct else "",
    )


def _tiles(answer: int, low: int, high: int, choices: int, rng: random.Random, right: str) -> list[Option]:
    near = dx.near_numbers(answer, low, high, rng)[: min(choices, MOST) - 1]
    tiles = [
        _numeral(
            k,
            k == answer,
            f"Yes! {right}" if k == answer else "No, count them again.",
            dx.NEAR_NUMBER,
            f"It was {answer}.",
        )
        for k in [answer, *near]
    ]
    rng.shuffle(tiles)
    return tiles


def ten_frame_count(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many counters: a ten frame (a second frame from 11) with some counters on it, numerals to pick from."""
    high = TEN_FRAME_TO_20 if top is None else top
    n = rng.randint(1, high)
    right = f"There are {word(n)} counters."
    return Body(
        prompt="How many counters are on the frame?",
        drawing=TenFrameDrawing(count=n),
        options=_tiles(n, 0, high, choices, rng, right),
        answer=str(n),
    )


def rekenrek_count(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many beads are slid along: a rekenrek of two rods of ten, the first five and the next five on each."""
    high = REKENREK_TO_20 if top is None else top
    n = rng.randint(0, high)
    right = f"{word(n).capitalize()} beads are slid along."
    return Body(
        prompt="How many beads have been slid along?",
        drawing=RekenrekDrawing(count=n),
        options=_tiles(n, 0, high, choices, rng, right),
        answer=str(n),
    )


def number_bond(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """The missing part of a bond: the whole and one part shown, the other left as an empty box for the numeral."""
    whole = rng.choice((5, 10, 20)) if top is None else top
    known = rng.randint(0, whole)
    missing = whole - known
    parts: list[int | None] = [None, known] if rng.random() < 0.5 else [known, None]  # the gap either side
    right = f"{word(missing).capitalize()} and {word(known)} make {word(whole)}."
    return Body(
        prompt=f"What goes in the empty box to make {whole}?",
        drawing=BondDrawing(whole=whole, parts=parts),
        options=_tiles(missing, 0, whole, choices, rng, right),
        answer=str(missing),
    )
