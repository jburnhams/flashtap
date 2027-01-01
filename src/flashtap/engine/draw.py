"""The engine's draw: which of the open candidates is played, and every one's chance of it.

A softmax of the scores, mixed with a small uniform share that goes to each area alike and then to each kind in it, so a
subject with many kinds is not put forward more often for having them. From utility@53 until 0.153.0 this was
`strata_python.recommend.decide`; the plan (learning-research design/flashtap-way-forward.md, phase 2) takes Flashtap
off that recommender, since the draw was all it gave. The arithmetic, its order and the seed are kept exactly as they
were, because a replay of any decision since utility@53 must make the same draw: change none of them without a new
policy version (`tests/unit/test_draw.py` holds some).
"""

import math
import random
from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple


class Open(NamedTuple):
    """One candidate that may be drawn."""

    id: str
    score: float
    group: str | None  # its area; with none on any candidate the uniform share is simply equal


def draw(
    open_: Sequence[Open], *, policy: str, key: str, temperature: float, share: float
) -> tuple[dict[str, float], str]:
    """Every candidate's chance by id, and the one drawn. The same policy, key and candidates draw alike, in any order."""
    if len({c.id for c in open_}) != len(open_):
        raise ValueError("two candidates have the same id")
    if not all(math.isfinite(c.score) for c in open_):  # a softmax of infinities has no chances
        raise ValueError("a score is not a finite number")
    ranked = sorted(open_, key=lambda c: (-c.score, c.id))
    # With no temperature the best is certain, as it was in the shared engine (a tie goes to the first by name).
    weights = [
        math.exp((c.score - ranked[0].score) / temperature) if temperature else float(i == 0)
        for i, c in enumerate(ranked)
    ]
    total = sum(weights)
    by_score = [w / total for w in weights]
    size = Counter(c.group for c in ranked)
    grouped = any(g is not None for g in size)
    even = [1 / (len(size) * size[c.group]) if grouped else 1 / len(ranked) for c in ranked]
    rng = random.Random(f"{policy}\n{key}")  # noqa: S311 - reproducible on purpose, not secret
    if rng.random() >= share:
        picked = rng.choices(ranked, weights=by_score)[0]
    else:  # the two calls take their chance from the seed differently, and a replay needs the one that was made
        picked = rng.choices(ranked, weights=even)[0] if grouped else rng.sample(ranked, 1)[0]
    chances = {c.id: min(1.0, (1 - share) * p + share * u) for c, p, u in zip(ranked, by_score, even, strict=True)}
    return chances, picked.id
