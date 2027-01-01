"""Rounds of numbers whose right tile is as often the smallest as the largest, or any place between (`fair`).

`distractors.either_side` picks the wrong tiles on both sides of an answer, which is not enough where the answers
themselves sit at one end of their range: the missing part of a bond to 5 is mostly 1 or 2 and nothing is under 1, so
"the smallest" won 64 rounds in 100 with no bond recalled. Here the answer's place is drawn first, and the builder asked
again until it makes a round with the answer there."""

import functools
import random
from collections.abc import Callable
from typing import Concatenate

from flashtap.kinds import Body

TRIES = 60  # draws for one place before it is taken as one this step cannot give (nothing is under a bond's only 1)


def place(body: Body) -> int:
    """How many of a round's numeral tiles are smaller than the right one."""
    right = next(int(o.word) for o in body.options if o.correct)
    return sum(int(o.word) < right for o in body.options)


def even[**P](
    build: Callable[Concatenate[random.Random, int, P], Body],
) -> Callable[Concatenate[random.Random, int, P], Body]:
    """A builder whose `fair` rounds have the answer in each place among the tiles as often as the next, of the places
    its numbers allow: one they do not is passed over for the next drawn. Without `fair` every seed builds as it did."""

    @functools.wraps(build)
    def built(rng: random.Random, choices: int, *args: P.args, **kwargs: P.kwargs) -> Body:
        body = build(rng, choices, *args, **kwargs)
        if not kwargs.get("fair"):
            return body
        for wanted in rng.sample(range(len(body.options)), len(body.options)):
            for _ in range(TRIES):
                body = build(rng, choices, *args, **kwargs)
                if place(body) == wanted:
                    return body
        # Every place missed by chance, which no step has ever done: the last round built still asks a fair question.
        return body  # pragma: no cover

    return built
