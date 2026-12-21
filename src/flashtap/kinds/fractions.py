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
from flashtap.mechanics import Fraction, FractionCut, FractionOutline, Option, Piece, Place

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


def _id(f: Fraction) -> str:
    return f"{f.shape}_{f.parts}_{f.cut}_{'.'.join(map(str, f.shaded))}"


def _word(f: Fraction) -> str:
    """What a tile is, for a screen reader and the feedback: "a circle cut in 2 equal parts, 1 shaded"."""
    size = "equal" if f.cut != "unequal" or f.parts == 1 else "unequal"
    return f"a {f.shape} cut in {f.parts} {size} part{'s' if f.parts > 1 else ''}, {len(f.shaded)} shaded"


def _said(f: Fraction) -> str:
    """What a tile shows, said after a wrong tap: "that’s a quarter", "those parts are not the same size"."""
    if f.cut == "unequal" and f.parts > 1:
        return "those parts are not the same size"
    words = fraction_words(len(f.shaded), f.parts)
    return "that’s none shaded" if words == "none" else f"that’s {words}"


def _wrong_shapes(rng: random.Random, answer: Fraction, choices: int, top: int | None) -> list[tuple[Fraction, str]]:
    """`choices - 1` wrong shapes: the same number of parts not the same size first, then other fractions."""
    n = answer.parts

    def shape() -> FractionOutline:
        return rng.choice(OUTLINES) if top in (MIXED_SHAPES, None) else answer.shape

    def equal(parts: int, shaded: int) -> Fraction:
        s = shape()
        return Fraction(shape=s, parts=parts, shaded=list(range(shaded)), cut=_cut_for(rng, s, parts, top))

    unequal = Fraction(shape=shape(), parts=n, shaded=[rng.randrange(n)], cut="unequal")
    others = [equal(4, 1), equal(2, 1), equal(3, 1), equal(n, n), equal(4, 3), equal(n, 0)]
    others = [f for f in others if (f.parts, len(f.shaded)) != (n, 1)]  # never another right answer
    rng.shuffle(others)
    preferred = [(unequal, dx.UNEQUAL_PARTS), *((f, dx.OTHER_FRACTION) for f in others)]
    out: list[tuple[Fraction, str]] = []
    seen = {_id(answer)}
    for f, why in preferred:
        if len(out) == choices - 1:
            break
        if _id(f) not in seen:
            seen.add(_id(f))
            out.append((f, why))
    return out


MOST = 4  # tiles at most in every fraction kind (`rounds.Template.most`): the shapes, shares and words run out past it


def _find(rng: random.Random, choices: int, top: int | None, parts: int) -> Body:
    choices = min(choices, MOST)
    outline = rng.choice(FIRST_OUTLINES if top == FIRST_SHAPES else OUTLINES)
    answer = Fraction(shape=outline, parts=parts, shaded=[rng.randrange(parts)], cut=_cut_for(rng, outline, parts, top))
    name = fraction_words(1, parts).removeprefix("one ")
    shown = [(answer, ""), *_wrong_shapes(rng, answer, choices, top)]
    rng.shuffle(shown)
    return Body(
        prompt=f"Find the shape with {'half' if parts == 2 else 'a quarter'} shaded.",
        options=[
            Option(
                id=_id(f),
                picture=_id(f),  # never drawn: the shape is; it keeps the tiles told apart
                word=_word(f),
                correct=f is answer,
                feedback=f"Yes! One {name} is shaded." if f is answer else f"No, {_said(f)}.",
                distractor=why,
                reveal=f"The right one was one {name}." if f is answer else "",
                fraction=f,
            )
            for f, why in shown
        ],
        answer=_id(answer),
    )


def halves(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _find(rng, choices, top, 2)


def quarters(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _find(rng, choices, top, 4)


# Amounts: `top` is the largest whole asked about. Halves of even numbers, quarters of fours; None keeps the first set.
HALF_FIRST = 6
QUARTER_FIRST = 8


def _amount(rng: random.Random, top: int | None, first: int, step: int) -> int:
    return rng.choice(range(step, (first if top is None else top) + 1, step))


def _give(rng: random.Random, top: int | None, parts: int) -> Body:
    whole = _amount(rng, top, HALF_FIRST if parts == 2 else QUARTER_FIRST, parts)
    thing = rng.choice(lexicon.words().countable)
    n = whole // parts
    part = "half" if parts == 2 else "a quarter"
    pieces = [Piece(id=f"{thing.id}{i + 1}", picture=thing.picture, word=thing.word) for i in range(whole)]
    return Body(
        prompt=f"Put {part} of the {whole} {thing.many} on the plate.",
        pieces=pieces,
        places=[
            Place(
                id="plate",
                picture="noto:fork-and-knife-with-plate",
                word="the plate",
                takes=[p.id for p in pieces],
                holds=n,
            )
        ],
        done_feedback=f"Yes! {part.capitalize()} of {whole} is {n}.",
    )


def half_of(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _give(rng, top, 2)


def quarter_of(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _give(rng, top, 4)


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


def _shares(rng: random.Random, whole: int, plates: int, choices: int) -> list[tuple[tuple[int, ...], str]]:
    each = whole // plates
    fair = (each,) * plates
    unfair = [tuple(each + d * (1 if i == 0 else -1 if i == 1 else 0) for i in range(plates)) for d in (1, 2)]
    short = [tuple(each - 1 if i == 0 else each for i in range(plates)), (each - 1,) * plates]
    preferred = [
        *((u, dx.UNEQUAL_SHARE) for u in unfair if min(u) > 0),
        *((s, dx.LEFT_OVER) for s in short if min(s) > 0),
    ]
    rng.shuffle(preferred)
    pool: Sequence[tuple[int, ...]] = [
        tuple(rng.randint(1, whole) for _ in range(plates)) for _ in range(20)
    ]  # any shares, for the rare round that needs more
    return [(fair, ""), *dx.fill(rng, choices - 1, preferred, [p for p in pool if p != fair], {fair})]


def _uneven_shares(rng: random.Random, whole: int, plates: int, count: int) -> list[tuple[tuple[int, ...], str]]:
    """Shares of an amount that cannot be shared fairly: all of it given out unevenly (UNEQUAL_SHARE), or the same on
    each plate with some left over (LEFT_OVER, 3 and 3 of 7). Each is wrong whichever the learner thinks."""
    even_left = (whole // plates,) * plates
    if plates == 2:
        unique = [(a, whole - a) for a in range(1, whole // 2 + 1) if a != whole - a]
    else:
        unique = [(a, b, whole - a - b) for a in range(1, whole) for b in range(a, whole) if whole - a - b >= b]
    rng.shuffle(unique)
    near = [u for u in unique if max(u) - min(u) <= 2] or unique
    shown: list[tuple[tuple[int, ...], str]] = [(even_left, dx.LEFT_OVER)]
    for u in [*near, *unique]:
        if len(shown) >= count:
            break
        if all(u != s for s, _ in shown):
            shown.append((u, dx.UNEQUAL_SHARE))
    return shown[:count]


def fair_share(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Which tile shares the amount fairly between the plates. From the second step a tile "Can’t be shared equally" is
    always among them: right when the amount leaves some over whatever the shares (7 between 2), wrong when it shares
    fairly, so a learner cannot take its presence as the answer (Share fairly review: the skill names that case)."""
    choices = min(choices, MOST)
    none_tile = choices >= 3
    cannot = none_tile and rng.random() < 1 / CANT_SHARE_ONE_IN
    whole, plates = _share_amount(rng, top, cannot)
    thing = rng.choice(lexicon.words().countable)
    fair = (whole // plates,) * plates
    wanted = choices - 1 if none_tile else choices
    shown = _uneven_shares(rng, whole, plates, wanted) if cannot else _shares(rng, whole, plates, wanted)
    rng.shuffle(shown)

    def tile(share: tuple[int, ...]) -> str:
        return GAP.join(" ".join([thing.picture] * k) for k in share)

    def said(share: tuple[int, ...]) -> str:
        return " and ".join(map(str, share)) if len(set(share)) > 1 else f"{share[0]} on each"

    def wrong(s: tuple[int, ...]) -> str:
        left = f" It leaves {whole - sum(s)} over." if sum(s) < whole else ""
        if len(set(s)) > 1:  # uneven, and perhaps short as well: the plates differ first
            return f"No, that’s not the same on each plate.{left}"
        return f"No, that leaves {whole - sum(s)} over." if left else "No, that’s not the same on each plate."

    options = [
        Option(
            id="s" + "_".join(map(str, s)),
            picture=tile(s),
            plates=[[thing.picture] * k for k in s],
            word=said(s),
            correct=(not cannot) and s == fair,
            feedback=f"Yes! {whole // plates} on each plate." if (not cannot and s == fair) else wrong(s),
            distractor=why,
            reveal=f"The right one was {whole // plates} on each plate." if (not cannot and s == fair) else "",
        )
        for s, why in shown
    ]
    if none_tile:
        options.append(
            Option(
                id=NONE_ID,
                picture=NONE_TILE,
                word=NONE_TILE.lower(),
                correct=cannot,
                feedback=(
                    f"Yes! {whole} {thing.many} cannot be shared equally between {plates} plates: some are left over."
                    if cannot
                    else f"No, {whole} can be shared: {whole // plates} on each plate."
                ),
                distractor="" if cannot else dx.CANT_SHARE,
                reveal="Some are always left over, so it cannot be shared equally." if cannot else "",
            )
        )
        rng.shuffle(options)
    return Body(
        prompt=f"Which shares the {whole} {thing.many} fairly between {plates} plates?"
        if not none_tile
        else f"Which shares the {whole} {thing.many} fairly between {plates} plates, or can’t they be shared equally?",
        show=" ".join([thing.picture] * whole),
        options=options,
        answer=NONE_ID if cannot else "s" + "_".join(map(str, fair)),
    )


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
    preferred = [(whole, dx.WHOLE_AMOUNT), *more, *((k, dx.NEAR_NUMBER) for k in near)]
    return [(n, ""), *dx.fill(rng, choices - 1, preferred, range(whole + 1), {n})]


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
