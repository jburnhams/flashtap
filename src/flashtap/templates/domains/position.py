"""Position and direction on a row of pictures (0.55.0): where a thing is, left and right, and a hop along a line.

The pictures sit in one row, shown as the big picture (`Body.show`), and the tiles are the same pictures to tap. A row
is the simplest scene that has a left and a right, a between and a next-to, and it needs no drawing; scenes with in,
on and under come with a drawing in strata-react later (`docs/implementation-plan.md`). The row is always seen from the
front, the way the learner sees it, so left and right are the learner's own (`maths.geometry.left_right_self`): the
same row from another person's side is the later skill (`left_right_other`), not asked here.

- **Left and right** (`select_one`): "Which one is on the left?" The two ends of three pictures first, then of four,
  then a picture named by its neighbour ("Which one is next to the cat on the right?"), the probe for swapped sides.
- **Next to** (`select_one`): "Which is between the cat and the dog?", then next to, then the one beside a named
  picture on a given side's other side, in a row of four.
- **Hop** (`select_one`): a frog stands in a row; "It hops 2 to the right. What does it land on?" One hop, then two,
  then three, then either way (the probe for left taken for right when a count is added).
"""

import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Option, PictureRowDisplay
from flashtap.templates.domains.counting import word
from flashtap.templates.domains.structured import numeral_tiles

MOST = 4  # tiles at most: the pictures in the row, one tile for each

# Things a row is made of: unlike each other in shape and colour, so a tile is never taken for another's twin.
THINGS = (
    ("noto:cat-face", "the cat"),
    ("noto:dog-face", "the dog"),
    ("noto:rabbit-face", "the rabbit"),
    ("noto:fish", "the fish"),
    ("noto:red-apple", "the apple"),
    ("noto:automobile", "the car"),
    ("noto:star", "the star"),
    ("noto:deciduous-tree", "the tree"),
    ("noto:balloon", "the balloon"),
    ("noto:house", "the house"),
)
FROG = "noto:frog"
# A queue: animals told apart at a glance, so nobody in it is known by a name that has to be read.
ANIMALS = (
    ("noto:cat-face", "the cat"),
    ("noto:dog-face", "the dog"),
    ("noto:rabbit-face", "the rabbit"),
    ("noto:frog", "the frog"),
    ("noto:cow", "the cow"),
    ("noto:elephant", "the elephant"),
    ("noto:snail", "the snail"),
    ("noto:duck", "the duck"),
)

# Steps' `top`: how the question is put (the template's levels set it).
ENDS_OF_THREE, ENDS_OF_FOUR, BESIDE_NAMED = 0, 1, 2
BETWEEN, NEXT_TO, NEXT_ON_SIDE = 0, 1, 2
QUEUE_SHORTEST, QUEUE_LONGEST = 3, 7  # `top` for How many between: animals in the queue
HOP_ONE, HOP_TWO, HOP_THREE, HOP_EITHER = 1, 2, 3, 4


def _row(rng: random.Random, n: int) -> list[tuple[str, str]]:
    return rng.sample(THINGS, n)


def _show(row: list[tuple[str, str]]) -> str:
    return "  ".join(p for p, _ in row)


def _tile(thing: tuple[str, str], correct: bool, feedback: str, why: str, reveal: str) -> Option:
    return Option(
        id=thing[1].removeprefix("the "),
        picture=thing[0],
        word=thing[1],
        correct=correct,
        feedback=feedback,
        distractor="" if correct else why,
        reveal=reveal if correct else "",
    )


def _tiles(
    rng: random.Random,
    row: list[tuple[str, str]],
    answer: tuple[str, str],
    feedback: str,
    wrong: list[tuple[tuple[str, str], str]],
    choices: int,
    reveal: str,
    exclude: tuple[str, ...] = (),
    as_row: bool = False,
) -> list[Option]:
    """The right tile and wrong ones, preferred slips first, then the rest of the row; shuffled, or `as_row` in the
    row's own order. The tiles are a row of pictures too: asked which is on the right, a learner can fairly answer from
    them, and shuffled they had the wrong picture there (the nightly review, 2027-01-02)."""
    pool = [*wrong, *((t, dx.RANDOM) for t in row if t is not answer and all(t is not w for w, _ in wrong))]
    pool = [(t, why) for t, why in pool if t[1] not in exclude]
    n = max(2, min(choices, MOST, len(row)))
    tiles = [_tile(answer, True, feedback, "", reveal)] + [
        _tile(t, False, f"No, that is {t[1]}.", why, "") for t, why in pool[: n - 1]
    ]
    rng.shuffle(tiles)
    if as_row:
        at = {t[1]: i for i, t in enumerate(row)}
        tiles.sort(key=lambda o: at[o.word])
    return tiles


def left_right(rng: random.Random, choices: int, top: int | None = None) -> Body:
    step = ENDS_OF_THREE if top is None else top
    n = max(3 if step == ENDS_OF_THREE else 4, min(choices, MOST))  # a picture for every tile asked for
    if step == BESIDE_NAMED:
        n = 5  # the named one is not a tile, so four tiles need five pictures
    row = _row(rng, n)
    if step == BESIDE_NAMED:
        i = rng.randrange(n)
        side = rng.choice(("left", "right"))
        j = i - 1 if side == "left" else i + 1
        if not 0 <= j < n:  # nothing on that side of the end: ask about the other side
            side = "right" if side == "left" else "left"
            j = i - 1 if side == "left" else i + 1
        answer, named = row[j], row[i]
        # the thing on the other side of the named one (when there is one) is the swapped-sides slip
        other = i + 1 if side == "left" else i - 1
        wrong = [(row[other], dx.OTHER_SIDE)] if 0 <= other < n else []
        prompt = f"Which one is next to {named[1]} on the {side}?"
        exclude = (named[1],)
        where = f"next to {named[1]} on the {side}"
    else:
        side = rng.choice(("left", "right"))
        answer = row[0] if side == "left" else row[-1]
        wrong = [(row[-1] if side == "left" else row[0], dx.OTHER_SIDE)]
        prompt = f"Which one is on the {side}?"
        exclude = ()
        where = f"on the {side}"
    tiles = _tiles(
        rng,
        row,
        answer,
        f"Yes! {answer[1].capitalize()} is {where}.",
        wrong,
        choices,
        f"It was {answer[1]}, {where}.",
        exclude,
        as_row=True,
    )
    return Body(
        prompt=prompt,
        show=_show(row),
        display=PictureRowDisplay(items=[p for p, _ in row]),
        options=tiles,
        answer=answer[1].removeprefix("the "),
    )


def next_to(rng: random.Random, choices: int, top: int | None = None) -> Body:
    step = BETWEEN if top is None else top
    n = max(3, min(choices, MOST)) if step == BETWEEN else 5  # five: the named one and its neighbour are not tiles
    row = _row(rng, n)
    if step == BETWEEN:
        i = rng.randrange(1, n - 1)
        answer = row[i]
        prompt = f"Which one is between {row[i - 1][1]} and {row[i + 1][1]}?"
        wrong = [(row[i - 1], dx.NEAR_IN_ORDER), (row[i + 1], dx.NEAR_IN_ORDER)]
        exclude: tuple[str, ...] = ()
        feedback = f"Yes! {answer[1].capitalize()} is between them."
    else:
        i = rng.randrange(n)
        named = row[i]
        nbrs = [j for j in (i - 1, i + 1) if 0 <= j < n]
        j = rng.choice(nbrs)
        answer = row[j]
        far = [t for k, t in enumerate(row) if abs(k - i) > 1]
        wrong = [(t, dx.NEAR_IN_ORDER) for t in far]
        prompt = f"Which one is next to {named[1]}?"
        exclude = (named[1],)
        feedback = f"Yes! {answer[1].capitalize()} is next to {named[1]}."
        if step == NEXT_ON_SIDE and len(nbrs) == 2:
            # both neighbours would be right: name the side to keep one answer
            side = "left" if j < i else "right"
            prompt = f"Which one is next to {named[1]} on the {side}?"
            feedback = f"Yes! {answer[1].capitalize()} is next to {named[1]} on the {side}."
            wrong.insert(
                0, (row[nbrs[0] if nbrs[1] == j else nbrs[1]], dx.OTHER_SIDE)
            )  # the neighbour on the other side
        elif len(nbrs) == 2:  # two neighbours are right, so the other is never offered as a wrong tile
            exclude = (named[1], row[nbrs[0] if nbrs[1] == j else nbrs[1]][1])
    # With three there is no wrong picture that could stand between the two named, and in order the middle would always be right.
    tiles = _tiles(
        rng, row, answer, feedback, wrong, choices, f"It was {answer[1]}.", exclude, as_row=step == BETWEEN and n > 3
    )
    return Body(
        prompt=prompt,
        show=_show(row),
        display=PictureRowDisplay(items=[p for p, _ in row]),
        options=tiles,
        answer=answer[1].removeprefix("the "),
    )


def how_many_between(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many animals stand between two named ones in a queue of `top`: three at first, so one is between. The two
    never stand side by side: "none" is another question, and a hard one to start with."""
    row = rng.sample(ANIMALS, QUEUE_SHORTEST if top is None else top)
    # How many is drawn first, each as likely as the next: two places drawn at random are mostly one apart, and a queue
    # whose answer is nearly always "1" is answered without counting.
    n = rng.randint(1, len(row) - 2)
    first = rng.randrange(len(row) - n - 1)
    last = first + n + 1
    ends = [row[first][1], row[last][1]]
    rng.shuffle(ends)
    between = f"between {ends[0]} and {ends[1]}"
    done = f"{'One is' if n == 1 else f'{word(n).capitalize()} are'} {between}."
    # Both ends counted in, then one of them, then one too few. `spread`, as the first two are over the answer and it
    # was the smallest tile every time.
    slips = [(n + 2, dx.ENDS_COUNTED), (n + 1, dx.ENDS_COUNTED), *([(n - 1, dx.NEAR_NUMBER)] if n > 1 else [])]
    return Body(
        prompt=f"How many are {between}?",
        show=_show(row),
        display=PictureRowDisplay(items=[p for p, _ in row]),
        options=numeral_tiles(
            n, 0, max(len(row), choices), choices, rng, done, slips, spread=True, wrong=f"Not that many. How many are {between}? Count only the ones in the middle.",
        ),
        answer=str(n),
    )  # fmt: skip


def hop(rng: random.Random, choices: int, top: int | None = None) -> Body:
    most = HOP_ONE if top is None else top
    n = 5
    steps = rng.randint(1, min(most, 3))
    either = most >= HOP_EITHER
    direction = rng.choice(("right", "left")) if either else "right"
    # the frog's cell, with room to land
    lo = steps if direction == "left" else 0
    hi = n - 1 - (steps if direction == "right" else 0)
    start = rng.randint(lo, hi)
    land = start + steps if direction == "right" else start - steps
    things = _row(rng, n - 1)
    cells: list[tuple[str, str]] = [*things[:start], (FROG, "the frog"), *things[start:]]
    answer = cells[land]
    wrong: list[tuple[tuple[str, str], str]] = []
    back = start - steps if direction == "right" else start + steps  # the same hop the other way
    if 0 <= back < n:
        wrong.append((cells[back], dx.OTHER_SIDE))
    for k in (land - 1, land + 1):  # one hop short or too far: the count slip
        if 0 <= k < n and k != start:
            wrong.append((cells[k], dx.NEAR_IN_ORDER))
    wrong = [(t, why) for t, why in wrong if t is not answer]
    unit = "hop" if steps == 1 else "hops"
    tiles = _tiles(
        rng,
        cells,
        answer,
        f"Yes! It lands on {answer[1]}.",
        wrong,
        choices,
        f"It landed on {answer[1]}.",
        ("the frog",),
    )
    return Body(
        prompt=f"The frog makes {steps} {unit} to the {direction}. What does it land on?",
        show=_show(cells),
        display=PictureRowDisplay(items=[p for p, _ in cells]),
        options=tiles,
        answer=answer[1].removeprefix("the "),
    )


# Transfer kinds (held out of practice): the same three skills asked the other way round.


def _words_tile(text: str, correct: bool, feedback: str, why: str, reveal: str) -> Option:
    return Option(
        id=text.replace(" ", "_"),
        picture=text,
        word=text,
        correct=correct,
        feedback=feedback,
        distractor="" if correct else why,
        reveal=reveal if correct else "",
    )


def name_place(rng: random.Random, choices: int) -> Body:
    """Where is a named picture: its side in words read aloud (the other way round from Left and right)."""
    three = choices >= 3
    row = _row(rng, 3 if three else 2)
    i = rng.randrange(len(row))
    places = ["on the left", "in the middle", "on the right"] if three else ["on the left", "on the right"]
    right = places[i]
    tiles = [
        _words_tile(
            p,
            p == right,
            f"Yes! {row[i][1].capitalize()} is {p}." if p == right else f"No, it is {right}.",
            dx.OTHER_SIDE,
            f"It was {right}.",
        )
        for p in places
    ]
    rng.shuffle(tiles)
    return Body(
        prompt=f"Where is {row[i][1]}?",
        show=_show(row),
        display=PictureRowDisplay(items=[p for p, _ in row]),
        options=tiles,
        answer=right.replace(" ", "_"),
    )


def true_sentence(rng: random.Random, choices: int) -> Body:
    """Which sentence about the row is true: exactly one says who is between whom."""
    row = _row(rng, 5)
    mid = rng.randrange(1, 4)
    right = f"{row[mid][1].capitalize()} is between {row[mid - 1][1]} and {row[mid + 1][1]}."
    seen = {(mid, frozenset({mid - 1, mid + 1}))}
    wrong: list[str] = []
    for _ in range(60):
        b, a, c = rng.sample(range(5), 3)
        key = (b, frozenset({a, c}))  # "between a and c" is "between c and a": one sentence, however it is written
        # any pair with b between them (not only its neighbours) makes a true sentence, so it is never a wrong one
        if key in seen or min(a, c) < b < max(a, c):
            continue
        seen.add(key)
        wrong.append(f"{row[b][1].capitalize()} is between {row[a][1]} and {row[c][1]}.")
    n = max(2, min(choices, MOST))
    tiles = [_words_tile(right, True, "Yes! That is true.", "", f"It was: {right}")] + [
        _words_tile(t, False, "No, look again.", dx.NEAR_IN_ORDER, "") for t in wrong[: n - 1]
    ]
    rng.shuffle(tiles)
    return Body(
        prompt="Which is true?",
        show=_show(row),
        display=PictureRowDisplay(items=[p for p, _ in row]),
        options=tiles,
        answer=tiles[[t.correct for t in tiles].index(True)].id,
    )


def hop_back(rng: random.Random, choices: int) -> Body:
    """Where did the frog start: it has landed after a hop right, and the picture it left is the answer."""
    steps = rng.randint(1, 2)
    land = rng.randint(steps, 4)
    start = land - steps
    things = _row(rng, 4)
    cells: list[tuple[str, str]] = [*things[:land], (FROG, "the frog"), *things[land:]]
    answer = cells[start]
    wrong = [
        (cells[k], dx.NEAR_IN_ORDER)
        for k in (start - 1, start + 1)
        if 0 <= k < 5 and k != land and cells[k] is not answer
    ]
    unit = "hop" if steps == 1 else "hops"
    tiles = _tiles(
        rng,
        cells,
        answer,
        f"Yes! It started on {answer[1]}.",
        wrong,
        choices,
        f"It started on {answer[1]}.",
        ("the frog",),
    )
    return Body(
        prompt=f"The frog made {steps} {unit} to the right and landed here. What did it start on?",
        show=_show(cells),
        display=PictureRowDisplay(items=[p for p, _ in cells]),
        options=tiles,
        answer=answer[1].removeprefix("the "),
    )
