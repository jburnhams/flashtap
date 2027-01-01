"""More and fewer, number bonds, doubles, odd and even, adding and taking away (0.36.0): the second Year 1 strand of
docs/curriculum-year1.md. The skills are in packs/maths-number.toml (version 4: comparing, part-whole, bonds and doubles
were there with no round to play them; adding and taking away are new), mapped to the key stage 1 statements
(the curriculum bundle's objectives). Each opens from the one before it (the packs' strong edges, which engine/policy.py
`needs` reads): more and fewer after counting, bonds to 5 after counting a set, bonds to 10 after bonds to 5, adding
after bonds to 5, taking away after adding, doubles after counting and odd and even after doubles.

Every kind starts with pictures and moves to numerals by step (`top`), so a learner meets a sum first as things to see
and count, and then as a number sentence, at their own pace.

- **More or fewer** (`select_one`): "Which has more?" Each tile a group of the same picture. Steps: more, numbers to 5;
  more or fewer, to 10; then the trap for `maths.misconception.longer_is_more`, where the group with fewer is spread
  out wide (or, asked for fewer, the group with more is bunched up).
- **Bonds to 5**, **Bonds to 10** (`select_one`): "3 and how many make 5?" The part shown, with an empty spot for each one
  missing at the first steps; numerals to pick.
- **Doubles** (`select_one`): "Double 3 is how many?" Two equal groups, then "3 + 3", then doubles to 10.
- **Odd or even** (`select_one`): "Is 7 odd or even?" The pictures set out in pairs, then the numeral alone.
- **Add** and **Take away** (`select_one`): "3 + 2 = ?" with the pictures, then numerals, then to 20.

Transfer kinds (held out of practice): **More, fewer or the same** (two kinds of thing in one picture: are there more
apples or more pigs, or the same?); **Pairs to 5** and **Pairs to 10** (which two make the number); **Double what?**
(the number a double was made from); **Find the even number** (or odd, among numerals); **Missing number: add** and
**Missing number: take away** (3 + ? = 5).

Wrong options, named for the slip each would show (`flashtap.distractors`): the set spread out or bunched up
(`SPREAD_OUT`); the other operation (`WRONG_OPERATION`: 5 for 3 take away 2); the part given or the whole (`GIVEN`,
`WHOLE_AMOUNT`: 3 or 5 for 3 and ? make 5); the number not doubled (`NOT_DOUBLED`); the other parity
(`OTHER_PARITY`); and near numbers.
"""

import random
from collections.abc import Sequence

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import Option, RowsDisplay, TakeAwayDisplay, TakeAwayItem, TileGroup

MOST = 4  # numerals to pick from at most (`rounds.Template.most`)
GROUPS = 3  # groups to compare at most: a fourth group of up to ten pictures does not fit a phone's tiles
SLOT = "noto:white-circle"  # white circle: the empty spot for each one missing from a bond
GONE = "❌"  # before a picture: that one is taken away, drawn crossed out (web PlayScreen `TakeAwayView`)
WIDE = "\u2003"  # em space: what spreads a group out
MINUS = "\u2212"  # the minus sign, as a sum is printed
PAIR = "\u2003"  # between the pairs of an odd or even set, and the two groups of a double

# `top` for More or fewer: 0 asks for more, groups of 1 to 5; 1 more or fewer to 10; 2 (or None, a round by hand) the
# same with the trap set (one group spread out).
MORE_TO_5, BOTH_TO_10, SPREAD = 0, 1, 2
# `top` for the bonds: 0 an empty spot for each one missing; 1 the part alone.
WITH_SLOTS, NO_SLOTS = 0, 1
# `top` for Doubles: 0 two groups of pictures, doubles to 5 + 5; 1 "3 + 3" in numerals; 2 doubles to 10 + 10.
DOUBLE_PICTURES, DOUBLE_NUMERALS, DOUBLE_TO_20 = 0, 1, 2
# `top` for Odd or even: 0 pictures in pairs, to 6; 1 to 10; 2 the numeral alone, to 20.
PAIRS_TO_6, PAIRS_TO_10, NUMERAL_TO_20, NUMERAL_TO_9 = 0, 1, 2, 3
# `top` for Add and Take away: 0 pictures, to 5; 1 pictures, to 10; 2 numerals, to 10; 3 numerals, to 20.
PICTURES_TO_5, PICTURES_TO_10, NUMERALS_TO_10, NUMERALS_TO_20 = 0, 1, 2, 3


def _thing(rng: random.Random) -> lexicon.Thing:
    return rng.choice(lexicon.words().countable)


def _picture_thing(rng: random.Random) -> lexicon.Thing:
    """A picture of a thing to count (`lexicon.counting_pool`), for a kind whose prompts never say the plural: "3 + 2", "part and how many
    make 5". More or fewer keeps `_thing`, since "more cats" needs a plural a teacher has read."""
    return rng.choice(lexicon.counting_pool())


def _numerals(
    rng: random.Random,
    n: int,
    choices: int,
    preferred: Sequence[tuple[int, str]],
    low: int,
    high: int,
    skip: frozenset[int] = frozenset(),
) -> list[tuple[int, str]]:
    """`n` and `choices - 1` wrong numbers in [low, high], none of `skip`: the named slips first, then the nearest."""
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, low, high, rng)]
    shown = [(n, ""), *dx.fill(rng, min(choices, MOST) - 1, [*preferred, *near], range(low, high + 1), {n, *skip})]
    rng.shuffle(shown)
    return shown


def _pick_number(
    prompt: str,
    say: str,
    show: str,
    n: int,
    shown: list[tuple[int, str]],
    done: str,
    *,
    display: RowsDisplay | TakeAwayDisplay | None = None,
) -> Body:
    """A round answered with a numeral: `done` is said after a right tap ("3 and 2 make 5.")."""
    return Body(
        prompt=prompt,
        say=say,
        show=show,
        display=display,
        options=[
            Option(
                id=f"n{k}",
                picture=str(k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! {done}" if k == n else f"No, not {k}.",
                distractor=why,
                reveal=f"The right one was {n}: {done[0].lower()}{done[1:]}" if k == n else "",
            )
            for k, why in shown
        ],
        answer=f"n{n}",
    )


# More or fewer


def _group(picture: str, k: int, spread: bool) -> str:
    """A group of `k` pictures: bunched up (no gaps, so it takes the least room) or spread out wide."""
    # A picture name (noto:cat) runs into the next one with no gap, so names are set with a space between them.
    gap = WIDE * 2 if spread else (" " if picture.startswith("noto:") else "")
    return gap.join([picture] * k)


def more_fewer(rng: random.Random, choices: int, top: int | None = None) -> Body:
    choices = min(choices, GROUPS)
    top = SPREAD if top is None else top
    most = 5 if top == MORE_TO_5 else 10
    fewer = top != MORE_TO_5 and rng.random() < 0.5
    trapped = top >= SPREAD and choices > 1
    # From 2 when there is a trap: one picture cannot be spread out, so the trap would not show.
    counts = rng.sample(range(2 if trapped else 1, most + 1), choices)
    n = min(counts) if fewer else max(counts)
    thing = _thing(rng)
    # The trap (step 2): asked for more, the group with fewest is spread out and looks longest; asked for fewer, the
    # right one is spread out and the trap is the group that then looks shortest, the smallest of the others, all
    # bunched up (not the one with most: among three, a middle group bunched up is shorter, Codex on #81). A learner
    # who judges by room picks the trap either way, so a tap on it is evidence of `longer_is_more`.
    trap = (sorted(counts)[1] if fewer else min(counts)) if trapped else None
    spread = dict.fromkeys(counts, False)
    if trap is not None:
        if fewer:
            spread[n] = True
        else:
            spread[trap] = True
    word = "fewer" if fewer else "more"
    return Body(
        prompt=f"Which has {word}?",
        say=f"Which group has {word} {thing.many}?",
        options=[
            Option(
                id=f"g{k}",
                picture=_group(thing.picture, k, spread[k]),
                group=TileGroup(items=[thing.picture] * k, spread=spread[k]),
                word=f"{k} {thing.word if k == 1 else thing.many}",
                correct=k == n,
                feedback=f"Yes! {k} is {word}." if k == n else f"No, that has {k}. Count them.",
                distractor="" if k == n else dx.SPREAD_OUT if k == trap else dx.NEAR_NUMBER,
                reveal=f"The right one has {k}." if k == n else "",
            )
            for k in counts
        ],
        answer=f"g{n}",
    )


def more_or_same(rng: random.Random, choices: int) -> Body:
    """Transfer for More or fewer: two kinds of thing in one picture, and which has more, or the same."""
    a, b = rng.sample(lexicon.words().countable, 2)
    na, nb = rng.randint(1, 8), rng.randint(1, 8)
    if rng.random() < 0.22:  # with the draws already equal, about one round in three
        nb = na  # the same now and then, so "the same" is an answer and not only a trap
    right = "a" if na > nb else "b" if nb > na else "same"
    tiles = [("a", a.picture, f"more {a.many}"), ("b", b.picture, f"more {b.many}"), ("same", "=", "the same")]
    if choices < len(tiles):  # two to pick from: the answer and one of the others, in their usual order
        keep = {right, rng.choice([i for i, _, _ in tiles if i != right])}
        tiles = [t for t in tiles if t[0] in keep]
    show = f"{_group(a.picture, na, False)}{WIDE * 3}{_group(b.picture, nb, False)}"
    return Body(
        prompt=f"More {a.many} or more {b.many}?",
        say=f"Are there more {a.many} or more {b.many}, or the same?",
        show=show,
        display=RowsDisplay(rows=[[a.picture] * na, [b.picture] * nb]),
        options=[
            Option(
                id=i,
                picture=picture,
                word=word,
                correct=i == right,
                feedback=f"Yes! {na} and {nb}."
                if i == right
                else f"Not that one. Are there more {a.many} or more {b.many}? Match them up, one to one.",
                distractor="" if i == right else dx.NEAR_NUMBER,
                reveal=f"The right one was {word}." if i == right else "",
            )
            for i, picture, word in tiles
        ],
        answer=right,
        read_aloud=True,
    )


# Bonds


def _bond(rng: random.Random, choices: int, top: int | None, wholes: Sequence[int], fair: bool) -> Body:
    """`fair`: no tile is the part shown or the whole, which are ruled out with no bond recalled."""
    whole = rng.choice(wholes)
    part = rng.randint(1, whole - 1)
    n = whole - part
    thing = _picture_thing(rng)
    slots = top == WITH_SLOTS
    show = " ".join([thing.picture] * part) + ((" " + " ".join([SLOT] * n)) if slots else "")
    # At two tiles the nearest number: the part in the heading as the only other tile is ruled out on sight.
    preferred = [(part, dx.GIVEN), (whole, dx.WHOLE_AMOUNT)] if choices > 2 else []
    if fair:
        # A whole too small to fill the tiles borrows the numbers just past it: two are kept out, hence + 2.
        high = max(whole - 1, min(choices, MOST) + 2)
        shown = [(n, ""), *dx.either_side(rng, n, min(choices, MOST) - 1, (), 1, high, {part, whole})]
        rng.shuffle(shown)
    else:
        shown = _numerals(rng, n, choices, preferred, 0, whole + 2)
    return _pick_number(
        f"{part} and how many make {whole}?",
        f"{part} and how many make {whole}?",
        show,
        n,
        shown,
        f"{part} and {n} make {whole}.",
    )


def bonds_5(rng: random.Random, choices: int, top: int | None = None, *, fair: bool = False) -> Body:
    return _bond(rng, choices, top, (2, 3, 4, 5, 5), fair)  # 5 the most: it is the bond the kind is named for


def bonds_10(
    rng: random.Random, choices: int, top: int | None = None, *, fair: bool = False, only_ten: bool = False
) -> Body:
    return _bond(rng, choices, top, (10,) if only_ten else (6, 7, 8, 9, 10, 10, 10), fair)


def _pairs(rng: random.Random, choices: int, whole: int, fair: bool) -> Body:
    """Transfer for the bonds: which two numbers make `whole`, among pairs that make one more or one less. `fair`: no
    two wrong tiles are one pair turned round, which rules both out at once."""
    choices = min(choices, MOST)
    a = rng.randint(1, whole - 1)
    right = (a, whole - a)
    wrong: list[tuple[tuple[int, int], str]] = []
    for total in rng.sample((whole - 1, whole + 1), 2):
        for x in rng.sample(range(1, total), total - 1):
            pair = (x, total - x)
            if fair and (total - x, x) in (p for p, _ in wrong):
                continue
            if pair not in (p for p, _ in wrong) and len(wrong) < choices - 1:
                wrong.append((pair, dx.NEAR_NUMBER))
    shown = [(right, ""), *wrong[: choices - 1]]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which two make {whole}?",
        options=[
            Option(
                id=f"p{x}_{y}",
                picture=f"{x} + {y}",
                word=f"{x} and {y}",
                correct=(x, y) == right,
                feedback=f"Yes! {x} and {y} make {whole}." if (x, y) == right else f"No, {x} and {y} make {x + y}.",
                distractor=why,
                reveal=f"The right one was {x} and {y}." if (x, y) == right else "",
            )
            for (x, y), why in shown
        ],
        answer=f"p{right[0]}_{right[1]}",
    )


def pairs_5(rng: random.Random, choices: int, top: int | None = None, *, fair: bool = False) -> Body:
    del top  # one fixed range
    return _pairs(rng, choices, rng.choice((4, 5, 5)), fair)


def pairs_10(
    rng: random.Random, choices: int, top: int | None = None, *, fair: bool = False, only_ten: bool = False
) -> Body:
    del top  # one fixed range
    return _pairs(rng, choices, 10 if only_ten else rng.choice((8, 9, 10, 10)), fair)


# Doubles


def doubles(rng: random.Random, choices: int, top: int | None = None, *, fair: bool = False) -> Body:
    """`fair`: the double is no more often the biggest tile than any other."""
    top = DOUBLE_TO_20 if top is None else top
    n = rng.randint(1, 10 if top == DOUBLE_TO_20 else 5)
    thing = _picture_thing(rng)
    pictures = top == DOUBLE_PICTURES
    show = f"{' '.join([thing.picture] * n)}{PAIR * 2}{' '.join([thing.picture] * n)}" if pictures else f"{n} + {n}"
    preferred = [(n, dx.NOT_DOUBLED), (2 * n + 1, dx.NEAR_NUMBER), (2 * n - 1, dx.NEAR_NUMBER)]
    if fair:
        wrong = min(choices, MOST) - 1
        slips = preferred if wrong > 1 else ()  # one wrong tile is above as often as below, so it is the nearest
        shown = [(2 * n, ""), *dx.either_side(rng, 2 * n, wrong, slips, 1, 2 * n + MOST, ())]
        rng.shuffle(shown)
    else:
        shown = _numerals(rng, 2 * n, choices, preferred, 1, 2 * n + 2)
    return _pick_number(
        f"Double {n} is how many?",
        f"Double {n} is how many?",
        show,
        2 * n,
        shown,
        f"double {n} is {2 * n}.".capitalize(),
    )


def double_what(rng: random.Random, choices: int) -> Body:
    """Transfer for Doubles: the number a double was made from ("8 is double what?")."""
    n = rng.randint(1, 10)
    thing = _picture_thing(rng)
    # the near number first: with two tiles, the number already shown would give the answer away
    # both wrong neighbours on one side, so the answer is not always the middle of a run
    side = rng.choice((-1, 1)) if n > 2 else 1
    near = [k for k in (n + side, n + 2 * side) if k >= 1 and k != 2 * n] or [n + 2]
    slips = [(near[0], dx.NEAR_NUMBER), (2 * n, dx.WHOLE_AMOUNT), *((k, dx.NEAR_NUMBER) for k in near[1:])]
    shown = _numerals(rng, n, choices, slips, 1, max(2 * n, n + 4))
    return _pick_number(
        f"{2 * n} is double what?",
        f"{2 * n} is double what number?",
        " ".join([thing.picture] * (2 * n)) if n <= 5 else str(2 * n),
        n,
        shown,
        f"double {n} is {2 * n}.".capitalize(),
    )


# Odd and even


def _parity(k: int) -> str:
    return "even" if k % 2 == 0 else "odd"


def odd_even(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = NUMERAL_TO_20 if top is None else top
    k = rng.randint(1, {PAIRS_TO_6: 6, PAIRS_TO_10: 10, NUMERAL_TO_9: 9}.get(top, 20))
    thing = _picture_thing(rng)
    pairs = [" ".join([thing.picture] * 2)] * (k // 2) + ([thing.picture] if k % 2 else [])
    show = PAIR.join(pairs) if top in (PAIRS_TO_6, PAIRS_TO_10) else str(k)
    right = _parity(k)
    why = "they all pair up" if right == "even" else "one is left over"
    return Body(
        prompt=f"Is {k} odd or even?",
        show=show,
        options=[
            Option(
                id=w,
                picture=w,
                word=w,
                correct=w == right,
                feedback=f"Yes! {k} is {right}: {why}."
                if w == right
                else f"Not {w}. Is {k} odd or even? Make pairs and see if one is left over.",
                distractor="" if w == right else dx.OTHER_PARITY,
                reveal=f"The right one was {right}." if w == right else "",
            )
            for w in ("odd", "even")
        ],
        answer=right,
        read_aloud=True,
    )


def find_even(rng: random.Random, choices: int) -> Body:
    """Transfer for Odd or even: the one number of the asked kind among numerals of the other."""
    choices = min(choices, MOST)
    want = rng.choice(("even", "odd"))
    n = rng.choice([k for k in range(1, 21) if _parity(k) == want])
    others = [k for k in dx.near_numbers(n, 1, 20, rng) if _parity(k) != want][: choices - 1]
    shown = [(n, ""), *((k, dx.OTHER_PARITY) for k in others)]
    rng.shuffle(shown)
    return _pick_number(f"Find the {want} number.", f"Find the {want} number.", "", n, shown, f"{n} is {want}.")


# Add and take away


def _sum(
    rng: random.Random, top: int, take: bool, most: int | None = None, most_second: int | None = None
) -> tuple[int, int]:
    """Two numbers whose sum (adding) or whose first (taking away) is at most the step's top, none of them 0 at the
    picture steps (nothing to draw), and a one-digit second number to 20 (Year 1: "one-digit and two-digit numbers to
    20"). `most` and `most_second` bring the whole and the second number under the step's own limits."""
    limit = {PICTURES_TO_5: 5, PICTURES_TO_10: 10, NUMERALS_TO_10: 10}.get(top, 20)
    most = limit if most is None else min(most, limit)
    low = 1 if top <= PICTURES_TO_10 or not take else 0  # adding nothing has only the other number to find
    whole = rng.randint(max(2, low * 2), most)
    b = rng.randint(low, min(9 if most_second is None else most_second, whole - low))
    return (whole, b) if take else (whole - b, b)


def _either_side(
    rng: random.Random, n: int, choices: int, slips: Sequence[tuple[int, str]], low: int
) -> list[tuple[int, str]]:
    """`n` and its wrong numbers with `n` as likely to be the smallest tile as the largest or one between. The named
    slips of adding are all under the total and those of taking away mostly over it, so "the biggest" or "the smallest"
    won with no sum done. The slips lead on their side only past two tiles, where one is not the whole choice."""
    wrong = min(choices, MOST) - 1
    under = min(rng.randint(0, wrong), n - low)
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, low, n + MOST, rng)]
    ranked = [*(slips if wrong > 1 else ()), *near]
    below = dx.fill(rng, under, [(k, why) for k, why in ranked if low <= k < n], (), {n})
    above = dx.fill(rng, wrong - under, [(k, why) for k, why in ranked if k > n], (), {n})
    shown = [(n, ""), *below, *above]
    rng.shuffle(shown)
    return shown


def add(
    rng: random.Random,
    choices: int,
    top: int | None = None,
    *,
    fair: bool = False,
    most: int | None = None,
    most_second: int | None = None,
) -> Body:
    """`fair`: the total is no more often the biggest tile than any other (`_either_side`). `most` is the largest total
    and `most_second` the largest number added on."""
    top = NUMERALS_TO_20 if top is None else top
    a, b = _sum(rng, top, False, most, most_second)
    n = a + b
    thing = _picture_thing(rng)
    pictures = top <= PICTURES_TO_10
    show = f"{' '.join([thing.picture] * a)} + {' '.join([thing.picture] * b)}" if pictures else ""
    preferred = [(abs(a - b), dx.WRONG_OPERATION), (max(a, b), dx.GIVEN)]
    if fair:
        shown = _either_side(rng, n, choices, preferred, 1)
    else:
        shown = _numerals(rng, n, choices, preferred, 0, max(n + 2, 5))
    return _pick_number(f"{a} + {b} = ?", f"{a} add {b} makes how many?", show, n, shown, f"{a} add {b} makes {n}.")


def take_away(
    rng: random.Random,
    choices: int,
    top: int | None = None,
    *,
    fair: bool = False,
    most: int | None = None,
    most_second: int | None = None,
) -> Body:
    """`fair`: what is left is no more often the smallest tile than any other (`_either_side`). `most` is the largest
    number to take from and `most_second` the largest taken away."""
    top = NUMERALS_TO_20 if top is None else top
    a, b = _sum(rng, top, True, most, most_second)
    n = a - b
    thing = _picture_thing(rng)
    pictures = top <= PICTURES_TO_10
    show = " ".join([thing.picture] * n + [GONE + thing.picture] * b) if pictures else ""
    display = (
        TakeAwayDisplay(
            items=[
                *(TakeAwayItem(picture=thing.picture, gone=False) for _ in range(n)),
                *(TakeAwayItem(picture=thing.picture, gone=True) for _ in range(b)),
            ]
        )
        if pictures
        else None
    )
    preferred = [(a + b, dx.WRONG_OPERATION), (b, dx.GIVEN), (a, dx.WHOLE_AMOUNT)]
    if most is not None:  # a step kept small has no bigger number on its tiles
        preferred = [(k, why) for k, why in preferred if k <= most]
    if fair:
        shown = _either_side(rng, n, choices, preferred, 0)
    else:
        shown = _numerals(rng, n, choices, preferred, 0, max(a + b, 5))
    return _pick_number(
        f"{a} {MINUS} {b} = ?",
        f"{a} take away {b} leaves how many?",
        show,
        n,
        shown,
        f"{a} take away {b} leaves {n}.",
        display=display,
    )


def _most(top: int | None) -> int:
    """The largest number a missing-number sum may hold at a step, by the same codes as Add and Take away."""
    return {PICTURES_TO_5: 5, PICTURES_TO_10: 10, NUMERALS_TO_10: 10}.get(NUMERALS_TO_20 if top is None else top, 20)


def add_missing(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Add: the missing number in a sum ("3 + ? = 5")."""
    most = _most(top)
    whole = rng.randint(2, most)
    a = rng.randint(1, whole - 1)
    n = whole - a
    # At two tiles the nearest number, above or below: the whole is always larger, so "the smaller one" would win.
    preferred = [(whole, dx.WHOLE_AMOUNT), (whole + a, dx.WRONG_OPERATION), (a, dx.GIVEN)] if choices > 2 else []
    preferred = [(k, why) for k, why in preferred if k <= most]
    shown = _numerals(rng, n, choices, preferred, 0, min(whole + a, most))
    return _pick_number(
        f"{a} + ? = {whole}",
        f"{a} add what makes {whole}?",
        "",
        n,
        shown,
        f"{a} add {n} makes {whole}.",
    )


def take_missing(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Take away: the missing number taken ("5 take away what leaves 3")."""
    most = _most(top)
    whole = rng.randint(2, most)
    left = rng.randint(0, whole - 1)
    n = whole - left
    slips = [(left, dx.GIVEN), (whole, dx.WHOLE_AMOUNT)]  # nothing above the whole can have been taken from it
    preferred = slips if choices > 2 else []  # as in add_missing
    shown = _numerals(rng, n, choices, preferred, 0, max(whole, 5))
    return _pick_number(
        f"{whole} {MINUS} ? = {left}",
        f"{whole} take away what leaves {left}?",
        "",
        n,
        shown,
        f"{whole} take away {n} leaves {left}.",
    )


# The skills these kinds assess (packs/maths-number.toml version 4).
SKILLS = frozenset(
    {
        "maths.comparison.more_fewer",
        "maths.composition.bonds_to_5",
        "maths.composition.bonds_to_10",
        "maths.composition.doubles",
        "maths.patterns.odd_even",
        "maths.calculation.add",
        "maths.calculation.subtract",
    }
)
