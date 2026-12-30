"""Halves and quarters (packs/fractions.toml, 0.35.0): of a shape, of an amount, and sharing fairly. Year 1 names "a
half as one of two equal parts of an object, shape or quantity", and a quarter as one of four (the curriculum bundle's key stage 1 objectives);
the owner (2026-11-29) asked for halves and quarters of shapes before quarter past and quarter to, so the clock's
quarters now wait on them (an edge in packs/time.toml, which engine/policy.py `needs` reads).

A shape is drawn by the web app with strata-react's `FractionShape` from a `Fraction` (its outline, parts, the parts
shaded and how it is cut), on a tile in place of its picture or as the big picture.

- **Find the half**, **Find the quarter** (`select_one`): "Find the shape with half shaded." The tiles are shapes.
  Steps widen what is drawn (`top`): circles and rectangles cut in strips, then every shape cut every way, then
  different shapes on one round's tiles.
- **Half of**, **A quarter of** (`give_n`): "Put half of the 8 apples on the plate." The pile is the whole amount and
  the plate takes any of them, so any half is right; the amounts grow by step.
- **Share fairly** (`select_one`): "Which shares the 6 apples fairly between 2 plates?" Each tile is the plates' share
  side by side; steps grow the amount, then share between 3 plates (on towards dividing).

Transfer kinds (held out of practice, `rounds.Template.held_out`): **What part: halves** and **What part: quarters** (a
shape shown, the part shaded found among words read aloud); **Half of: how many**, **A quarter of: how many** and **Fair
share: how many** (an amount shown, the answer found among numerals).

Wrong options, each named for the slip it would show (`flashtap.distractors`): parts that are not the same size
(`UNEQUAL_PARTS`, `maths.misconception.unequal_parts`: calling any one of two parts a half, the commonest mistake with a
first fraction); another fraction (`OTHER_FRACTION`: a quarter for a half, a third); the whole amount kept
(`WHOLE_AMOUNT`); a share that is not fair (`UNEQUAL_SHARE`) or leaves some over (`LEFT_OVER`); and near numbers.
"""

import random
from collections.abc import Sequence

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import Fraction, FractionCut, FractionOutline, Option

OUTLINES: tuple[FractionOutline, ...] = ("circle", "square", "rectangle", "triangle")
FIRST_OUTLINES: tuple[FractionOutline, ...] = ("circle", "rectangle")  # the shapes a half is first met in
EQUAL_CUTS: tuple[FractionCut, ...] = ("strips", "rows", "grid", "diagonal")
# `top` for the shape kinds: 0 circles and rectangles cut in strips, 1 every shape cut every way, 2 (or None, a round
# by hand) different shapes on one round's tiles.
FIRST_SHAPES, EVERY_CUT, MIXED_SHAPES = 0, 1, 2

_PART = {1: ("whole", "wholes"), 2: ("half", "halves"), 3: ("third", "thirds"), 4: ("quarter", "quarters")}
_NUMBER = ("none", "one", "two", "three", "four")


def fraction_words(shaded: int, parts: int) -> str:
    """ "one half", "three quarters", "one whole", as strata-react's `fractionWords` says them."""
    if shaded == 0:
        return "none"
    if parts == 1:
        return "one whole"
    one, many = _PART[parts]
    return f"{_NUMBER[shaded]} {one if shaded == 1 else many}"


def _cut_for(rng: random.Random, shape: FractionOutline, parts: int, top: int | None) -> FractionCut:
    """An equal cut that draws `parts` parts of `shape`: strips at the first step; a grid or corner to corner only
    where they cut that many (a grid four, corners two or four), and a circle is sliced whatever is asked."""
    if top == FIRST_SHAPES or shape == "circle":
        return "strips"
    able: list[FractionCut] = [
        c
        for c in EQUAL_CUTS
        if c in ("strips", "rows") or (c == "grid" and parts == 4) or (c == "diagonal" and parts in (2, 4))
    ]
    if shape == "triangle":  # a triangle has strips (fans) and, for four, its midpoint cut, drawn for any other cut
        able = ["strips", "grid"] if parts == 4 else ["strips"]
    return rng.choice(able)


MOST = 4  # tiles at most in every fraction kind (`rounds.Template.most`): the shapes, shares and words run out past it


# Amounts: `top` is the largest whole asked about. Halves of even numbers, quarters of fours; None keeps the first set.
HALF_FIRST = 6
QUARTER_FIRST = 8


# Sharing fairly: `top` is the largest amount shared; past `SHARE_TWO` the amount is shared between 3 plates.
SHARE_FIRST = 6
SHARE_TWO = 10
GAP = " | "  # between two plates' shares on a tile


NONE_TILE = "Can’t be shared equally"
NONE_ID = "none"
CANT_SHARE_ONE_IN = 3  # from the second step, about one round in this many has an amount that cannot be shared fairly


def _share_amount(rng: random.Random, top: int | None, remainder: bool = False) -> tuple[int, int]:
    """The amount and the plates; with `remainder` an amount that leaves some over whatever the shares."""
    most = SHARE_FIRST if top is None else top
    plates = 3 if most > SHARE_TWO else 2
    if remainder:
        return rng.choice([n for n in range(plates * 2 + 1, most + 1) if n % plates]), plates
    return rng.choice(range(plates * 2, most + 1, plates)), plates


# Transfer kinds


UNEQUAL = "unequal parts"  # the tile for a shape cut into parts of different sizes; a wrong tile on every equal shape


def _name(rng: random.Random, choices: int, parts: int) -> Body:
    """A shape shown, the part shaded found among words: one half or one quarter, or "unequal parts" for an uneven cut.
    No tile says "not halves" (the owner, 2026-12-10: it does not make sense); "unequal parts" is the right answer on an
    uneven shape and a wrong tile beside every equal one, so a learner who calls any cut a half is caught."""
    choices = min(choices, MOST)
    outline = rng.choice(OUTLINES)
    equal = rng.random() < 0.7
    shown_shape = Fraction(
        shape=outline,
        parts=parts,
        shaded=[rng.randrange(parts)],
        cut=_cut_for(rng, outline, parts, EVERY_CUT) if equal else "unequal",
    )
    right = fraction_words(1, parts) if equal else UNEQUAL
    names = [fraction_words(1, 2), fraction_words(1, 4), fraction_words(1, 3), fraction_words(1, 1), UNEQUAL]
    others = [
        (w, dx.UNEQUAL_PARTS if w == UNEQUAL or w == fraction_words(1, parts) else dx.OTHER_FRACTION)
        for w in names
        if w != right
    ]
    first = [
        o for o in others if o[1] == dx.UNEQUAL_PARTS
    ]  # the fraction for an uneven shape, or "unequal parts" beside an equal one
    rest = [o for o in others if o[1] != dx.UNEQUAL_PARTS]
    rng.shuffle(rest)
    shown = [(right, ""), *[*first, *rest][: choices - 1]]
    rng.shuffle(shown)
    return Body(
        prompt="What part is shaded?",
        fraction=shown_shape,
        options=[
            Option(
                id="w_" + w.replace(" ", "_").replace(",", ""),
                picture=w,
                word=w,
                correct=w == right,
                feedback=(
                    f"Yes! It’s {right}."
                    if w == right and w != UNEQUAL
                    else "Yes! The parts are not the same size."
                    if w == right
                    else "No, its parts are all the same size."
                    if w == UNEQUAL
                    else "No, its parts are not the same size."
                    if right == UNEQUAL
                    else f"No, it’s not {w}."
                ),
                distractor=why,
                reveal=f"The right one was {right}." if w == right else "",
            )
            for w, why in shown
        ],
        answer="w_" + right.replace(" ", "_").replace(",", ""),
    )


def name_half(rng: random.Random, choices: int) -> Body:
    return _name(rng, choices, 2)


def name_quarter(rng: random.Random, choices: int) -> Body:
    return _name(rng, choices, 4)


def _numerals(
    rng: random.Random, n: int, whole: int, choices: int, more: Sequence[tuple[int, str]] = ()
) -> list[tuple[int, str]]:
    choices = min(choices, MOST)
    near = dx.near_numbers(n, 0, whole, rng)
    preferred = [*more, *((k, dx.NEAR_NUMBER) for k in near)]
    if choices > 2:  # the whole as the only other tile is always the larger: "tap the smaller" would win
        return [(n, ""), *dx.fill(rng, choices - 1, [(whole, dx.WHOLE_AMOUNT), *preferred], range(whole + 1), {n})]
    return [(n, ""), *dx.fill(rng, choices - 1, preferred, range(whole), {n, whole})]


def _count(prompt: str, say: str, show: str, n: int, shown: list[tuple[int, str]], done: str) -> Body:
    return Body(
        prompt=prompt,
        say=say,
        show=show,
        options=[
            Option(
                id=f"n{k}",
                picture=str(k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! {done}" if k == n else f"No, not {k}.",
                distractor=why,
            )
            for k, why in shown
        ],
        answer=f"n{n}",
    )


def _how_many(rng: random.Random, choices: int, parts: int) -> Body:
    whole = rng.choice(range(4, (10 if parts == 2 else 12) + 1, parts))  # from 4: enough numerals for 4 tiles
    n = whole // parts
    thing = rng.choice(lexicon.words().countable)
    part = "Half" if parts == 2 else "A quarter"
    more = [(whole // 2, dx.OTHER_FRACTION)] if parts == 4 else []
    shown = _numerals(rng, n, whole, choices, more)
    rng.shuffle(shown)
    return _count(
        f"{part} of {whole} is how many?",
        f"{part} of {whole} {thing.many} is how many?",
        " ".join([thing.picture] * whole),
        n,
        shown,
        f"{part} of {whole} is {n}.",
    )


def half_count(rng: random.Random, choices: int) -> Body:
    return _how_many(rng, choices, 2)


def quarter_count(rng: random.Random, choices: int) -> Body:
    return _how_many(rng, choices, 4)


def share_count(rng: random.Random, choices: int) -> Body:
    whole, plates = _share_amount(rng, 12 if rng.random() < 0.3 else SHARE_TWO)  # 3 plates now and then
    n = whole // plates
    thing = rng.choice(lexicon.words().countable)
    shown = _numerals(rng, n, whole, choices)
    rng.shuffle(shown)
    return _count(
        f"Share {whole} between {plates} plates. How many on each?",
        f"Share {whole} {thing.many} fairly between {plates} plates. How many on each plate?",
        " ".join([thing.picture] * whole),
        n,
        shown,
        f"{n} on each plate.",
    )


# The skills these kinds assess (packs/fractions.toml version 1).
SKILLS = frozenset(
    {
        "maths.fractions.half_shape",
        "maths.fractions.quarter_shape",
        "maths.fractions.half_amount",
        "maths.fractions.quarter_amount",
        "maths.patterns.equal_sharing",
    }
)
