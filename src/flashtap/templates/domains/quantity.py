"""A numeral and the quantity it stands for, and the frame that makes five or ten (0.74.0): two early number skills the
research graph places in its first bands (`maths.numerals.quantity` at L0.2, `maths.composition.ten_frames` at L0.4)
that had no round. All of it is tap-the-answer or match-the-pairs over drawings Flashtap already has (groups of
pictures, a ten frame), so none needs a new strata-react piece and none asks the learner to read a word.

- **Match the number** (`select_one`): a numeral is shown big and said, and the learner taps the group with that many.
  Steps: to 3, two groups; to 5, three; to 5, four; to 8, three; to 10, four with no tile read out. Wrong groups are the
  numbers nearest to it first (`NEAR_NUMBER`), since a group one more or one fewer is the slip a learner who has not
  counted makes. Counting asks the other way (a group, a numeral); Which group is that one's held-out form, the number
  only said, so the numeral shown here is what tells the two apart (`maths.numerals.quantity`).
- **Frames and numbers** (`match_pairs`): ten frames to put with their numerals, two to four pairs. The pieces are frames
  and the places are numerals, so the learner matches a quantity to its numeral by moving, not by tapping one tile.
- **How many more?** (`select_one`): a ten frame with some counters; "how many more fill the top row (make five)" or "make
  ten". The counters already there are offered as a wrong tile first (`WHOLE_FOR_PART`: the number on the frame given as
  the number to add). Steps: to five, two then three tiles; to ten, three then four (`maths.composition.ten_frames`).

Transfer kinds (held out of practice), each the skill the other way round: **Frame for this number** (a numeral, frames
to pick from) and **Frame that needs more** (frames to pick from, the one that needs so many more to make ten).
"""

import random

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import Option, Piece, Place, TenFrameDrawing, TileGroup
from flashtap.templates.domains.counting import word
from flashtap.templates.domains.early import frame_tiles
from flashtap.templates.domains.structured import numeral_tiles

MOST = 4  # tiles to pick from at most
# `top` for Match the number and Frames and numbers: the most the numeral or frame stands for.
MATCH_TO_3, MATCH_TO_5, MATCH_TO_8, MATCH_TO_10 = 3, 5, 8, 10
# `top` for How many more?: the whole to make, the top row of the frame (five) or all of it (ten).
MAKE_FIVE, MAKE_TEN = 5, 10


def _wrong_numbers(rng: random.Random, n: int, low: int, high: int, wanted: int) -> list[tuple[int, str]]:
    """`wanted` numbers from [low, high] that are not `n`: the nearest first (half of them at least), the rest at
    random, so a tile is a miscount a learner could make before it is a number no one would tap."""
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, low, high, rng)]
    out = dx.fill(rng, max(1, (wanted + 1) // 2), near, [], {n})
    out += dx.fill(rng, wanted - len(out), [], list(range(low, high + 1)), {n, *(k for k, _ in out)})
    return out


# Match the number


def match_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    high = MATCH_TO_10 if top is None else top
    n = rng.randint(1, high)
    thing = rng.choice(lexicon.words().countable)
    top_tile = max(high, choices)  # never more tiles than different groups
    shown = [(n, ""), *_wrong_numbers(rng, n, 1, top_tile, min(choices, MOST) - 1)]
    rng.shuffle(shown)
    return Body(
        prompt="Which group has this many?",
        say=f"Which group has this many {thing.many}?",  # the numeral shown is the thing to read, so it is not said
        show=str(n),
        options=[
            Option(
                id=f"n{k}",
                picture=" ".join([thing.picture] * k),
                group=TileGroup(items=[thing.picture] * k, spread=False),
                word=f"{k} {thing.word if k == 1 else thing.many}",
                correct=k == n,
                feedback=f"Yes! {n} is this many." if k == n else f"No, that group has {k}. Count them.",
                distractor=why,
                reveal=f"The group of {n}." if k == n else "",
            )
            for k, why in shown
        ],
        answer=f"n{n}",
    )


# Frames and numbers


def frames_and_numbers(rng: random.Random, choices: int, top: int | None = None) -> Body:
    high = MATCH_TO_10 if top is None else top
    k = max(2, min(MOST, choices))
    first = rng.randint(1, high)
    # counts that are near each other, so two frames are told apart by counting and not by size at a glance
    near = [(v, dx.NEAR_NUMBER) for v in dx.near_numbers(first, 1, high, rng) if abs(v - first) <= 2]
    counts = [first, *(v for v, _ in dx.fill(rng, k - 1, near, range(1, high + 1), {first}))]
    rng.shuffle(counts)
    pieces = [
        Piece(
            id=f"frame{c}",
            picture=str(c),
            word=f"{c} counters" if c != 1 else "1 counter",
            drawing=TenFrameDrawing(count=c),
        )
        for c in counts
    ]
    rng.shuffle(pieces)
    return Body(
        prompt="Put each frame with its number.",
        pieces=pieces,
        places=[Place(id=f"number{c}", picture=str(c), word=str(c), takes=[f"frame{c}"], holds=1) for c in counts],
        done_feedback="Yes! Every frame is with its number.",
    )


# How many more?


def how_many_more(rng: random.Random, choices: int, top: int | None = None) -> Body:
    whole = MAKE_TEN if top is None else top
    n = rng.randint(1, whole - 1)
    gap = whole - n
    row = "the top row" if whole == MAKE_FIVE else "the frame"
    right = f"{word(n).capitalize()} and {word(gap)} more make {word(whole)}."
    # As in five_and: at two tiles the shown count would always be the wrong one.
    shown = [(n, dx.WHOLE_FOR_PART)] if choices > 2 else []
    return Body(
        prompt=f"How many more counters fill {row}?"
        if whole == MAKE_TEN
        else f"The top row holds {word(whole)}. How many more fill it?",
        drawing=TenFrameDrawing(count=n),
        options=numeral_tiles(gap, 1, whole - 1, choices, rng, right, anywhere=shown),
        answer=str(gap),
    )


# Transfer kinds


# The most counters a ten-frame drawing shows (`TenFrameDrawing.count`).
FRAME_HOLDS = 20


def frame_for_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Match the number and Frames and numbers: a numeral, and frames to pick from."""
    high = MATCH_TO_10 if top is None else min(top, FRAME_HOLDS)  # `top`: the largest number on any frame
    n = rng.randint(1, high)
    wrong = [(k, dx.NEAR_NUMBER) for k in (n - 1, n + 1, n + 2, n - 2) if 1 <= k <= max(high, min(choices, MOST) - 1)]
    return Body(
        prompt="Which frame has this many?",
        say=f"Which frame has {n} counters?" if n != 1 else "Which frame has 1 counter?",
        show=str(n),
        options=frame_tiles(rng, n, wrong, min(choices, MOST), f"{word(n).capitalize()} counters.", high),
        answer=f"f{n}",
    )


def frame_needs(rng: random.Random, choices: int) -> Body:
    """Transfer for How many more?: frames to pick from, the one that needs so many more to make ten."""
    gap = rng.randint(1, 9)
    n = 10 - gap
    wrong = [(gap, dx.WHOLE_FOR_PART), *((k, dx.NEAR_NUMBER) for k in (n - 1, n + 1) if 1 <= k <= 9 and k != gap)]
    if choices <= 2:  # with the number-matching frame always the other tile, "not that one" would win
        rng.shuffle(wrong)
    return Body(
        prompt=f"Which frame needs {word(gap)} more to make ten?",
        options=frame_tiles(
            rng, n, wrong, min(choices, MOST), f"{word(n).capitalize()} and {word(gap)} more make ten."
        ),
        answer=f"f{n}",
    )
