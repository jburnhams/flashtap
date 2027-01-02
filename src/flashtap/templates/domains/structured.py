"""Counting pictures with structure (0.53.0): a ten frame, a rekenrek and a number bond, each drawn by strata-react
(`TenFrame`, `Rekenrek`, `NumberBond`) as the big picture, with numerals to pick from. 0.57.0 adds tens and ones
(`BaseTenBlocks`), a mark on a number line (`NumberLine`) and equal groups (`EqualGroups`), the same way: the picture
is the question, the tiles are numerals, and each wrong tile names the slip that chose it.

The structure is the point: a ten frame and a rekenrek show a number as a whole and in its parts (five and the rest),
so a learner sees ten as two fives, which the bare numeral does not. A number bond shows the whole and a part with
the other part left empty. Each round asks for one number; the tiles are numerals, MOST at a time, as the other
number kinds.
"""

import random
from collections.abc import Callable, Sequence

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import (
    BaseTenDrawing,
    BondDrawing,
    Drawing,
    GroupsDrawing,
    NumberLineDrawing,
    Option,
    RekenrekDrawing,
    TallyDrawing,
    TenFrameDrawing,
)
from flashtap.templates.domains.counting import word
from flashtap.templates.domains.even import even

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


def numeral_tiles(
    answer: int,
    low: int,
    high: int,
    choices: int,
    rng: random.Random,
    right: str,
    slips: Sequence[tuple[int, str]] = (),
    *,
    step: int = 1,
    anywhere: Sequence[tuple[int, str]] = (),
    wrong: str = "No, count them again.",
    skip: frozenset[int] = frozenset(),
    spread: bool = False,
    reveal: str = "",
) -> list[Option]:
    """The answer and `choices - 1` wrong numerals in [low, high] (every `step`th): the named `slips` first, in order,
    then the nearest numbers, so a tile is a slip a learner could make and never a number no one would tap. An `anywhere`
    slip is kept whatever the range and step (the pictures counted in a scaled pictogram are off its scale by
    design), and goes first. None of `skip` is a tile. `spread`: the answer is no more often the middle tile than an end
    one (`distractors.either_side`), for whole steps of one and no `anywhere`. `reveal`: what is said of the answer
    once the tries are gone, when "It was 3." is not enough."""
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(answer, low, high, rng) if (k - low) % step == 0]
    pool = [k for k in range(low, high + 1) if (k - low) % step == 0]
    kept = [
        *((k, why) for k, why in anywhere if k >= 0),
        *((k, why) for k, why in [*slips, *near] if low <= k <= high and (k - low) % step == 0),
    ]
    wanted = min(choices, MOST) - 1
    shown = (
        dx.either_side(rng, answer, wanted, [x for x in slips if x[0] <= high], low, high, skip)
        if spread
        else dx.fill(rng, wanted, kept, pool, {answer, *skip})
    )
    tiles = [
        _numeral(k, k == answer, f"Yes! {right}" if k == answer else wrong, why, reveal or f"It was {answer}.")
        for k, why in [(answer, ""), *shown]
    ]
    rng.shuffle(tiles)
    return tiles


def _tiles(answer: int, low: int, high: int, choices: int, rng: random.Random, right: str) -> list[Option]:
    return numeral_tiles(answer, low, high, choices, rng, right)


@even
def ten_frame_count(rng: random.Random, choices: int, top: int | None = None, *, fair: bool = False) -> Body:
    """How many counters: a ten frame (a second frame from 11) with some counters on it, numerals to pick from. `fair`:
    the answer is no more often the middle tile."""
    high = TEN_FRAME_TO_20 if top is None else top
    n = rng.randint(1, high)
    right = "There is one counter." if fair and n == 1 else f"There are {word(n)} counters."
    return Body(
        prompt="How many counters are on the frame?",
        drawing=TenFrameDrawing(count=n),
        options=numeral_tiles(n, 0, high + (MOST if fair else 0), choices, rng, right, spread=fair),
        answer=str(n),
    )


def rekenrek_count(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many beads are slid along: a rekenrek of two rods of ten, the first five and the next five on each."""
    high = REKENREK_TO_20 if top is None else top
    n = rng.randint(0, high)
    right = "One bead is slid along." if n == 1 else f"{word(n).capitalize()} beads are slid along."
    return Body(
        prompt="How many beads have been slid along?",
        drawing=RekenrekDrawing(count=n),
        options=_tiles(n, 0, high, choices, rng, right),
        answer=str(n),
    )


@even
def number_bond(
    rng: random.Random, choices: int, top: int | None = None, *, fair: bool = False, most_part: int | None = None
) -> Body:
    """The missing part of a bond: the whole and one part shown, the other left as an empty box for the numeral.
    `fair`: the part shown is said with the whole ("3 and how many make 5?": a reviewer heard only the whole), neither
    part is none or all of it, and neither number shown is a tile (a whole too small to fill the tiles borrows the
    numbers just past it).
    `most_part`: the largest missing part, so a bigger whole can come in before a bigger answer."""
    whole = rng.choice((5, 10, 20)) if top is None else top
    least = int(fair)
    known = rng.randint(least if most_part is None else max(least, whole - most_part), whole - least)
    missing = whole - known
    parts: list[int | None] = [None, known] if rng.random() < 0.5 else [known, None]  # the gap either side
    right = f"{word(missing).capitalize()} and {word(known)} make {word(whole)}."
    return Body(
        prompt=f"{known} and how many make {whole}?" if fair else f"What goes in the empty box to make {whole}?",
        drawing=BondDrawing(whole=whole, parts=parts),
        options=numeral_tiles(
            missing,
            1 if fair else 0,
            max(whole - 1, min(choices, MOST) + 2) if fair else whole,
            choices,
            rng,
            right,
            wrong="No, not that one.",
            skip=frozenset({known, whole}) if fair else frozenset(),
            spread=fair,
            reveal=f"It was {missing}. {right}" if fair else "",
        ),
        answer=str(missing),
    )


# `top` for Tens and ones: the largest number the blocks show (blocks draw up to nine tens and nine ones).
BLOCKS_TO_20, BLOCKS_TO_50, BLOCKS_TO_99 = 20, 50, 99
# `top` for Number line: the line's last number; 10 numbers every tick, 20 every fifth with the mark between, 100 every
# tenth with the mark on a five.
LINE_TO_10, LINE_TO_20, LINE_TO_100 = 10, 20, 100
# `top` for Groups of: the most dots in all, so 10 is pairs only (up to five groups), 25 pairs and fives, 50 tens as well.
GROUPS_TO_10, GROUPS_TO_25, GROUPS_TO_50 = 10, 25, 50


def tens_ones(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many are drawn as blocks: a rod for each ten and a square for each one, numerals to pick from."""
    high = BLOCKS_TO_99 if top is None else top
    n = rng.randint(11, high)
    tens, ones = divmod(n, 10)
    swapped = dx.reversal(n)  # 43 for 34: the digits read in the order the number is said, ones first
    slips = [
        (k, why) for k, why in [(swapped, dx.REVERSAL), (tens * 10 if ones else ones, dx.ONES_DROPPED)] if k is not None
    ]
    right = f"{word(tens * 10).capitalize()} and {word(ones)} make {word(n)}." if ones else f"{word(n).capitalize()}."
    return Body(
        prompt="How many are there?",
        drawing=BaseTenDrawing(tens=tens, ones=ones),
        options=numeral_tiles(
            n, 10, max(high, n), choices, rng, right, slips, wrong="No, count the tens and the ones."
        ),
        answer=str(n),
    )


def number_line(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """The number a dot is on: a line with every tick numbered, then every fifth, then every tenth, numerals to pick from."""
    high = LINE_TO_100 if top is None else top
    if high <= LINE_TO_10:
        every, step, pool = 1, 1, list(range(1, high))
    elif high <= LINE_TO_20:
        every, step, pool = 5, 1, [k for k in range(1, high) if k % 5]  # between two numbered ticks
    else:
        every, step, pool = 10, 5, list(range(5, high, 10))  # halfway between two tens
    n = rng.choice(pool)
    below, above = n - n % every, n - n % every + every
    slips = [(k, dx.NEAREST_LABEL) for k in (below, above) if every > 1 and k != n]
    right = f"The dot is on {word(n)}."
    return Body(
        prompt="What number is the dot on?",
        drawing=NumberLineDrawing(low=0, high=high, mark=n, label_every=every),
        options=numeral_tiles(n, 0, high, choices, rng, right, slips, step=step, wrong="No, look where the dot is."),
        answer=str(n),
    )


def _sizes(most: int) -> tuple[int, ...]:
    """The group sizes a step may use: pairs only to 10, fives too to 25, tens too to 50."""
    return tuple(k for k in (2, 5, 10) if most >= {2: 10, 5: 25, 10: 50}[k])


def groups_of(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many in all: equal groups of dots, each in its own outline, numerals to pick from."""
    most = GROUPS_TO_50 if top is None else top
    per = rng.choice(_sizes(most))
    groups = rng.randint(2, min(5, most // per))
    n = groups * per
    slips = [(groups, dx.GROUPS_COUNTED), (per, dx.GROUP_SIZE), (n + per, dx.NEAR_NUMBER), (n - per, dx.NEAR_NUMBER)]
    # The skill is to see the groups as a multiplication fact, so the right answer says it.
    right = f"{word(groups).capitalize()} groups of {word(per)} make {word(n)}. {word(groups).capitalize()} times {word(per)} is {word(n)}."
    return Body(
        prompt="How many dots are there in all?",
        drawing=GroupsDrawing(groups=groups, per_group=per),
        options=numeral_tiles(n, 1, n + 2 * per, choices, rng, right, slips, wrong="No, count the groups again."),
        answer=str(n),
    )


# ------------------------------------------------------------------------------------------------ transfer kinds
# The same skills the other way round: the numeral or the sum is given and the picture is the answer, or the picture
# is gone and the sum is left. Held out of practice (rounds.TRANSFER), each is the check that a skill carries over.


def _drawn(
    rng: random.Random,
    answer: int,
    wrong: Sequence[tuple[int, str]],
    draw: Callable[[int], Drawing],
    right: str,
    choices: int,
) -> list[Option]:
    """Tiles that are drawings, told apart by their place ("the first", "the second"), never by what they show."""
    chosen = dx.fill(rng, min(choices, MOST) - 1, wrong, [], {answer})
    tiles = [
        Option(
            id=f"n{k}",
            picture=f"n{k}",  # a drawn tile's picture is never shown: it keeps the tiles told apart
            word="",
            correct=k == answer,
            feedback=f"Yes! {right}" if k == answer else "No, look again.",
            distractor=why,
            reveal="That one." if k == answer else "",
            drawing=draw(k),
        )
        for k, why in [(answer, ""), *chosen]
    ]
    rng.shuffle(tiles)
    return [t.model_copy(update={"word": ORDINALS[i]}) for i, t in enumerate(tiles)]


ORDINALS = ("the first", "the second", "the third", "the fourth")


def blocks_for_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Tens and ones: a numeral to find among blocks (the same number, the digits swapped, the tens alone)."""
    n = rng.randint(11, 99 if top is None else top)
    tens, ones = divmod(n, 10)
    swapped = dx.reversal(n)
    wrong = [
        (k, why)
        for k, why in [
            (swapped if swapped and swapped <= (99 if top is None else top) else None, dx.REVERSAL),
            (tens * 10 if ones else None, dx.ONES_DROPPED),
        ]
        if k
    ]
    ceiling = 99 if top is None else top
    low = 10 if ceiling >= 10 + MOST else 1  # a low ceiling has too few two-digit numbers to fill the tiles
    wrong += [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, low, min(n + 10, ceiling), rng)[:6]]
    return Body(
        prompt=f"Which blocks show {n}?",
        say=f"Which blocks show {word(n)}?",
        options=_drawn(
            rng, n, wrong, lambda k: BaseTenDrawing(tens=k // 10, ones=k % 10), f"Those show {word(n)}.", choices
        ),
        answer=f"n{n}",
        read_aloud=True,
    )


def tally_for_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for the tally: a numeral to find among tallies (the bundles counted as ones, a stroke out)."""
    n = rng.randint(6, 30 if top is None else top)
    wrong = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, 1, n + 3, rng)[:6]]
    return Body(
        prompt=f"Which tally shows {n}?",
        say=f"Which tally shows {word(n)}?",
        options=_drawn(rng, n, wrong, lambda k: TallyDrawing(count=k), f"That tally shows {word(n)}.", choices),
        answer=f"n{n}",
        read_aloud=True,
    )


def line_for_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Number line: a numeral to find among lines, the dot on a different number in each."""
    high = 20 if top is None else top
    n = rng.randint(1, high - 1)
    wrong = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, 0, high, rng)[:6]]
    return Body(
        prompt=f"Which line has the dot on {n}?",
        say=f"Which line has the dot on {word(n)}?",
        options=_drawn(
            rng,
            n,
            wrong,
            lambda k: NumberLineDrawing(
                low=0, high=high, mark=k, label_every=1 if high <= 10 else 5 if high < 100 else 10
            ),
            f"The dot is on {word(n)}.",
            choices,
        ),
        answer=f"n{n}",
        read_aloud=True,
    )


def groups_sum(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Groups of: the same equal groups as a sum (5 + 5 + 5), no picture."""
    most = GROUPS_TO_50 if top is None else top
    per = rng.choice(_sizes(most))
    groups = rng.randint(2, min(5, most // per))
    n = groups * per
    slips = [(groups, dx.GROUPS_COUNTED), (per, dx.GROUP_SIZE), (n + per, dx.NEAR_NUMBER), (n - per, dx.NEAR_NUMBER)]
    sum_ = " + ".join([str(per)] * groups)
    # As in `groups_of`: the skill is the multiplication fact behind the sum, so the right answer says it.
    right = f"{sum_} makes {word(n)}. {word(groups).capitalize()} times {word(per)} is {word(n)}."
    return Body(
        prompt=f"What is {sum_}?",
        say=f"What is {' plus '.join([word(per)] * groups)}?",
        options=numeral_tiles(n, 1, n + 2 * per, choices, rng, right, slips, wrong="No, add them again."),
        answer=str(n),
    )
