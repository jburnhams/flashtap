"""Charts the learner builds (0.100.0, docs/builds.md): a tally and a pictogram made a count at a time, over strata-react's
`ChartBuilder`, as the research graph's skills say them ("show them in a one-to-one pictogram", "construct pictograms":
`maths.data.pictogram_one`, `maths.data.pictogram_scaled`), the making that `kinds/charts.py`'s reading kinds lead to.

- **Make a tally** (`build_chart`, `maths.data.pictogram_scaled`): "Make a tally of 13." Add a stroke at a time; the
  gates of five form as they are made, so a learner sees the fifth go across the four. What is said stays few: the pictogram's counts are printed and not said,
since said they would be a line for every thing and count. To 10, to 20, then to 30.
- **Make a pictogram** (`build_chart`, `maths.data.pictogram_one`): "Make a pictogram: 3 cats and 2 dogs." A row for each
  thing, a picture added for each one. Two rows to 5, two to 8, then three rows to 4.

A chart is answered and judged as a set clock is: the options are every set of counts the chart can hold, an option's id
is the counts in row order ("3,2"), and Check sends the one on the screen. The shapes are chosen so that list stays a
few hundred at most (a row up to 5 with three rows would be 216; three rows stop at 4, 125). A wrong set is named for the
slip it would show (`flashtap.distractors`): a tally's gates counted as one stroke each (`GATES_COUNTED`), one row one
out (`ONE_ROW_OFF`), the right counts in the wrong rows (`ROWS_SWAPPED`), and near numbers.

The held-out forms are the reading kinds of the same skills (`pictogram_count`, `tally_for_number`), which ask the other
way round, so no new held-out kind: making a chart and reading one are the same skill both ways.
"""

import itertools
import random

from flashtap import distractors as dx
from flashtap.kinds import Body, charts
from flashtap.kinds.counting import word
from flashtap.mechanics import ChartCategory, ChartPicture, Mode, Option

# `top` for Make a tally: the most strokes.
TALLY_TO_10, TALLY_TO_20, TALLY_TO_30 = 10, 20, 30
# `top` for Make a pictogram: how many rows, and the most in a row.
TWO_TO_5, TWO_TO_8, THREE_TO_4 = 0, 1, 2
SHAPES = {TWO_TO_5: (2, 5), TWO_TO_8: (2, 8), THREE_TO_4: (3, 4)}  # (rows, most in a row)


def counts_id(counts: tuple[int, ...]) -> str:
    """An option's id: each row's count in row order, "3,2"; the web board writes the same from its chart."""
    return ",".join(str(n) for n in counts)


def answer_set(mode: Mode, top: int | None) -> int:
    """How many sets of counts a round of `mode` at a step's `top` offers (the engine's chance of a guess, as a set
    clock's grid is). A round by hand (`top` None) is a tally to its most, or a pictogram of the smallest shape, which
    gives the highest chance a guess is right."""
    if mode is Mode.MAKE_TALLY:
        return (TALLY_TO_30 if top is None else top) + 1
    rows, most = SHAPES[TWO_TO_5 if top is None else top]
    return (most + 1) ** rows


def make_tally(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """A tally to make: the number said and written, a stroke added at a time."""
    high = TALLY_TO_30 if top is None else top
    n = rng.randint(1, high)
    gates = n // 5 + n % 5  # each bundle counted as one stroke, the loose strokes counted as they are
    named = {gates: dx.GATES_COUNTED} if gates != n else {}
    options = [
        Option(
            id=str(m),
            picture=str(m),
            word=f"{m} in the tally",
            correct=m == n,
            feedback=f"Yes! The tally shows {word(n)}." if m == n else f"No, that tally shows {word(m)}.",
            distractor="" if m == n else named.get(m, dx.NEAR_NUMBER if abs(m - n) == 1 else dx.RANDOM),
            reveal=f"The tally should show {word(n)}." if m == n else "",
        )
        for m in range(high + 1)
    ]
    return Body(
        prompt=f"Make a tally of {n}.",
        say=f"Make a tally of {word(n)}. Add one stroke at a time.",
        options=options,
        answer=str(n),
        chart=ChartPicture(
            title="Tally", look="tally", categories=[ChartCategory(id="tally", label="Tally")], max=high
        ),
    )


def _said(counts: tuple[int, ...], things: list[tuple[str, str]]) -> str:
    """ "3 cats, 2 dogs": each count with its thing, in the singular for one."""
    return ", ".join(f"{n} {one if n == 1 else many}" for n, (one, many) in zip(counts, things, strict=True))


def make_pictogram(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """A pictogram to make: a row for each thing, the counts said, a picture added for each one."""
    rows, most = SHAPES[rng.choice(list(SHAPES)) if top is None else top]
    pics = charts.things(rng, rows)
    things = [(p.title_singular.lower(), p.title_plural.lower()) for p in pics]
    target = tuple(rng.randint(1, most) for _ in range(rows))
    swaps = {c for c in itertools.permutations(target) if c != target}
    options: list[Option] = []
    for combo in itertools.product(range(most + 1), repeat=rows):
        right = combo == target
        off = [abs(a - b) for a, b in zip(combo, target, strict=True)]
        if right:
            why = ""
        elif combo in swaps:
            why = dx.ROWS_SWAPPED
        elif sorted(off) == [0] * (rows - 1) + [1]:
            why = dx.ONE_ROW_OFF
        else:
            why = dx.RANDOM
        options.append(
            Option(
                id=counts_id(combo),
                picture=counts_id(combo),
                word=_said(combo, things),
                correct=right,
                feedback="Yes! That is the pictogram." if right else "No, check each row against the numbers.",
                distractor=why,
                reveal="Here is the pictogram it asked for." if right else "",
            )
        )
    return Body(
        prompt=f"Make a pictogram: {_said(target, things)}.",
        say="Make the pictogram. Add one picture for each one.",  # the counts are printed: said, they would be a line for every thing and count
        options=options,
        answer=counts_id(target),
        chart=ChartPicture(
            title="Our pictogram",
            look="pictogram",
            categories=[ChartCategory(id=p.id, label=p.title_plural.capitalize(), picture=p.id) for p in pics],
            max=most,
        ),
    )
