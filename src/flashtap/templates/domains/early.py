"""Zero, two parts, five and some more, and the same number however it is spread (0.58.0): the four early number skills
the research graph places in its first bands (`maths.numerals.zero`, `composition.part_whole`, `subitising.conceptual`,
`cardinality.conservation`) that were in the packs with no round. All four are tap-the-answer kinds over drawings and
groups Flashtap already has (a ten frame, a number bond, a group of pictures), so they need no new strata-react piece,
and none of them is a spoken sound.

- **How many, even none** (`select_one`): a ten frame with some counters, or none, numerals to pick from. Steps: none or
  one; none to three; to five; to ten. Zero is the answer about two times in five, so it is met often and is never only a
  numeral to recognise (`zero`).
- **Two parts** (`select_one`): a frame of N counters and "which two numbers make N?", the pairs written "3 and 2". The
  wrong pairs make one more or one less (`NEAR_NUMBER`). Steps: to five; to ten (`part_whole`).
- **Five and some more** (`select_one`): a frame of six to ten counters, the top row full: "how many more than five?".
  Steps: to eight; to ten (`subitising.conceptual`: seeing seven as five and two, not as seven ones).
- **Same number?** (`select_one`): a group of pictures bunched up, then the group with the same number: the right tile is
  spread out, so it looks bigger, and the wrong tiles are one more or one fewer, bunched up (`LOOKS_THE_SAME`, the trap
  a learner who judges by room falls into, `maths.misconception.longer_is_more`) (`conservation`).

Transfer kinds (held out of practice), each the skill the other way round: **Find the empty one** (frames to pick from,
the one with none), **Which bond?** (bonds drawn on the tiles, the one that makes the whole), **Which frame?** (frames
to pick from, the one that is five and some more) and **Same, or more?** (two rows of different things, the
same number or more in one).
"""

import random

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import BondDrawing, Option, PlateDisplay, RowsDisplay, TenFrameDrawing, TileGroup
from flashtap.templates.domains.counting import word
from flashtap.templates.domains.structured import numeral_tiles

MOST = 4  # tiles to pick from at most
WIDE = "\u2003"  # an em space: what spreads a group out, as in More or fewer
KINDS_GAP = WIDE * 3  # between the two groups of Same, or more? (the web app's `KINDS_GAP`)

# `top` for How many, even none: the most counters on the frame.
NONE_TO_1, NONE_TO_3, NONE_TO_5, NONE_TO_10 = 1, 3, 5, 10
# `top` for Two parts: the whole.
PARTS_TO_5, PARTS_TO_10 = 5, 10
# `top` for Five and some more: the most counters (six or more, the top row full).
FIVE_TO_8, FIVE_TO_10 = 8, 10
# `top` for Same number?: the most pictures in a group.
SAME_TO_5, SAME_TO_8 = 5, 8


def frame_tiles(
    rng: random.Random, right: int, wrong: list[tuple[int, str]], tiles: int, said: str, most: int = 10
) -> list[Option]:
    """Ten frames to pick from: the one of `right` counters and `tiles - 1` of the `wrong` counts (named slips first), none above `most` unless that is too few to fill the tiles."""
    shown = [(right, ""), *dx.fill(rng, tiles - 1, wrong, range(0, max(most + 1, tiles)), {right})]
    rng.shuffle(shown)
    return [
        Option(
            id=f"f{k}",
            picture=str(k),  # only keeps the tiles told apart: the frame is drawn in its place
            word=f"{k} counters" if k != 1 else "1 counter",
            correct=k == right,
            feedback=f"Yes! {said}" if k == right else f"No, that has {word(k) if k else 'none'}.",
            distractor=why,
            reveal=said if k == right else "",
            drawing=TenFrameDrawing(count=k),
        )
        for k, why in shown
    ]


# How many, even none


# What goes on a plate: food a learner knows at a glance, one thing to a picture (no grapes, no pair of cherries).
PLATED = ("noto:strawberry", "noto:red-apple", "noto:banana", "noto:cookie", "noto:carrot", "noto:egg", "noto:pear")


def count_none(
    rng: random.Random, choices: int, top: int | None = None, *, none_share: float = 0.5, plate: bool = False
) -> Body:
    """`none_share` is how often the frame is empty. `plate`: things on a plate, or an empty plate, in place of the
    frame, whose empty rings look like something to count to someone who has not met one."""
    high = NONE_TO_10 if top is None else top
    n = 0 if rng.random() < none_share else rng.randint(1, high)
    right = "There are none." if n == 0 else f"There {'is' if n == 1 else 'are'} {word(n)}."
    return Body(
        prompt="How many are on the plate?" if plate else "How many counters are on the frame?",
        drawing=None if plate else TenFrameDrawing(count=n),
        display=PlateDisplay(items=[rng.choice(PLATED)] * n) if plate else None,
        # "none" is always on offer, so a frame with counters on it asks "some or none?" too
        options=numeral_tiles(
            n,
            0,
            max(high, choices - 1),
            choices,
            rng,
            right,
            anywhere=[(0, dx.NEAR_NUMBER)] if n else (),
            wrong="No, count them again." if n else "No, not that one.",
        ),
        answer=str(n),
    )


def empty_frame(rng: random.Random, choices: int) -> Body:
    """Transfer for How many, even none: the frames are the tiles, and the one with none is the answer."""
    wrong = [(k, dx.NEAR_NUMBER) for k in (1, 2, 3)]
    return Body(
        prompt="Which frame has no counters?",
        options=frame_tiles(rng, 0, wrong, min(choices, 3), "That one has none."),
        answer="f0",
    )


# Two parts


def _pair(a: int, b: int) -> str:
    return f"{a} and {b}"


def _wrong_pairs(rng: random.Random, n: int, k: int) -> list[tuple[int, int]]:
    """`k` different pairs of numbers from 1 that do not make `n`: one more, one less, then two more (never a pair that
    makes `n` the other way round, which is right)."""
    out: list[tuple[int, int]] = []
    for total in (n + 1, n - 1, n + 2, n + 3):
        if total >= 2 and len(out) < k:
            x = rng.randint(1, total - 1)
            if (x, total - x) not in out:
                out.append((x, total - x))
    return out


def two_parts(rng: random.Random, choices: int, top: int | None = None) -> Body:
    n = rng.randint(2, PARTS_TO_10 if top is None else top)
    a = rng.randint(1, n - 1)
    b = n - a
    right = (a, b)
    shown = [right, *_wrong_pairs(rng, n, max(1, min(choices, 3) - 1))]
    rng.shuffle(shown)
    said = f"{_pair(a, b)} make {n}."
    return Body(
        prompt=f"Which two numbers make {n}?",
        drawing=TenFrameDrawing(count=n),
        options=[
            Option(
                id=f"p{x}_{y}",
                picture=_pair(x, y),
                word=_pair(x, y),
                correct=x + y == n,
                feedback=f"Yes! {said}" if x + y == n else f"No, {_pair(x, y)} make {x + y}.",
                distractor="" if x + y == n else dx.NEAR_NUMBER,
                reveal=said if x + y == n else "",
            )
            for x, y in shown
        ],
        answer=f"p{a}_{b}",
    )


def which_bond(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Two parts: a frame of counters and bonds drawn on the tiles, the one for that many (the whole is left
    empty, so the two parts have to be put together; the wrong ones make one more or one less)."""
    n = rng.randint(3, PARTS_TO_10 - 1 if top is None else top)  # `top`: the largest bond asked for
    near = [
        w
        for w in (n - 1, n + 1, n - 2, n + 2)
        if 2 <= w <= (PARTS_TO_10 if top is None else max(top, min(choices, 3) + 1))
    ]  # enough to fill the tiles
    wholes = [n, *near[: max(1, min(choices, 3) - 1)]]
    tiles: list[Option] = []
    for w in wholes:
        a = rng.randint(1, w - 1)
        tiles.append(
            Option(
                id=f"b{w}",
                picture=f"{w}",
                word=f"{a} and {w - a}",
                correct=w == n,
                feedback=f"Yes! That bond is for {n}." if w == n else f"No, that bond is for {w}.",
                distractor="" if w == n else dx.NEAR_NUMBER,
                reveal=f"The bond for {n}." if w == n else "",
                drawing=BondDrawing(whole=None, parts=[a, w - a]),  # a printed whole was matched to the count
            )
        )
    rng.shuffle(tiles)
    return Body(
        prompt="Which bond is for this many counters?",
        drawing=TenFrameDrawing(count=n),
        options=tiles,
        answer=f"b{n}",
    )


# Five and some more


def five_and(rng: random.Random, choices: int, top: int | None = None) -> Body:
    n = rng.randint(6, FIVE_TO_10 if top is None else top)
    more = n - 5
    right = f"{word(more).capitalize()} more than five makes {word(n)}."
    # the count of the whole as the slip: seven counters, so "7" instead of 2 (kept whatever the tiles' range). Not
    # at two tiles, where the whole is always the larger: "tap the smaller number" would win.
    whole = [(n, dx.WHOLE_FOR_PART)] if choices > 2 else []
    return Body(
        prompt="The top row is full, that is five. How many more are on the second row?",
        drawing=TenFrameDrawing(count=n),
        options=numeral_tiles(more, 1 if choices > 2 else 0, 5, choices, rng, right, anywhere=whole),
        answer=str(more),
    )


def five_frame(rng: random.Random, choices: int) -> Body:
    """Transfer for Five and some more: frames to pick from, the one that is five and so many more."""
    more = rng.randint(1, 5)
    n = 5 + more
    wrong = [(more, dx.NEAR_NUMBER), *((k, dx.NEAR_NUMBER) for k in (n - 1, n + 1) if 6 <= k <= 10)]
    return Body(
        prompt=f"Which frame is five and {word(more)} more?",
        options=frame_tiles(rng, n, wrong, min(choices, MOST), f"Five and {word(more)} more make {word(n)}."),
        answer=f"f{n}",
    )


# Same number?


def _group(picture: str, k: int, spread: bool) -> str:
    """`k` pictures bunched up or spread out wide, as More or fewer sets them (the web app draws both the same way)."""
    gap = WIDE * 2 if spread else (" " if picture.startswith("noto:") else "")
    return gap.join([picture] * k)


def same_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    most = SAME_TO_8 if top is None else top
    n = rng.randint(2, most)
    thing = rng.choice(lexicon.words().countable)
    tiles = [(n, True, "")]  # the same number, spread out so it looks bigger
    for k in rng.sample((n - 1, n + 1), 2):  # either side, or the larger group would win at two tiles
        if 1 <= k <= most + 1 and len(tiles) < min(choices, 3):
            # A different number, bunched up like the shown one; with few tiles one of the wrong ones is spread out too,
            # or "the spread one" is always the answer.
            spread = len(tiles) == min(choices, 3) - 1 and min(choices, MOST) < MOST
            tiles.append((k, spread, dx.NEAR_NUMBER if spread else dx.LOOKS_THE_SAME))
    if len(tiles) < min(choices, MOST):  # a fourth: one more, spread out
        tiles.append((n + 1, True, dx.NEAR_NUMBER))
    rng.shuffle(tiles)
    names = {(k, s): f"g{k}{'s' if s else 'b'}" for k, s, _ in tiles}
    right = f"{n} and {n} are the same."
    return Body(
        prompt="Which group has the same number?",
        say=f"Look at {n} {thing.many}. Which group has the same number?",
        show=_group(thing.picture, n, False),
        options=[
            Option(
                id=names[(k, s)],
                picture=_group(thing.picture, k, s),
                group=TileGroup(items=[thing.picture] * k, spread=s),
                word=f"{k} {thing.word if k == 1 else thing.many}",
                correct=k == n,
                feedback=f"Yes! {right}" if k == n else f"No, that has {k}. Count them.",
                distractor=why,
                reveal=f"The right one has {n}." if k == n else "",
            )
            for k, s, why in tiles
        ],
        answer=names[(n, True)],
    )


def same_or_more(rng: random.Random, choices: int) -> Body:
    """Transfer for Same number?: two different things, one row each (`more_or_same`'s layout), and which row has more, or
    the same: the number is judged across two kinds of picture, not across one group moved."""
    a, b = rng.sample(lexicon.words().countable, 2)
    n = rng.randint(2, SAME_TO_8)
    other = n if rng.random() < 1 / 3 else n + rng.choice((-1, 1))
    right = "same" if other == n else "top" if n > other else "bottom"
    tiles = [
        ("top", "\u2191", "more in the top row"),
        ("same", "=", "the same"),
        ("bottom", "\u2193", "more in the bottom row"),
    ]
    if choices < len(tiles):  # two to pick from: the answer and one other
        keep = {right, rng.choice([i for i, _, _ in tiles if i != right])}
        tiles = [t for t in tiles if t[0] in keep]
    said = {
        "same": "There are the same in each row.",
        "top": "There are more in the top row.",
        "bottom": "There are more in the bottom row.",
    }
    return Body(
        prompt="More in one row, or the same?",
        say="Are there more in one row, or the same in each?",
        show=f"{_group(a.picture, n, False)}{KINDS_GAP}{_group(b.picture, other, False)}",
        display=RowsDisplay(rows=[[a.picture] * n, [b.picture] * other]),
        options=[
            Option(
                id=i,
                picture=picture,
                word=word_,
                correct=i == right,
                feedback=f"Yes! {said[right]}" if i == right else "No, count each row.",
                distractor="" if i == right else dx.NEAR_NUMBER,
                reveal=said[right] if i == right else "",
            )
            for i, picture, word_ in tiles
        ],
        answer=right,
    )
