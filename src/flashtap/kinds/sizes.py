"""Put in order by length, and sort into two groups (0.64.0): two early skills the research places in its first bands
(`maths.measurement.measures.order_by_size` at L0.4, `maths.statistics.sort_by_attribute` at L0.3) that had no round. Both
are answered by an arrangement, and both draw their pieces with strata-react's `PlaceBoard` `drawings` (2.4.0), so a
piece is a drawn ribbon, pencil or shape the learner moves, never a word to read.

- **Put in order by length** (`sequence`): three to five ribbons or pencils drawn to one frame, "put them in order,
  shortest first". Steps: three far apart; three closer; four, shortest or longest first; five, one cube apart. The
  length is in a piece's name for a screen reader, and is never said aloud, so the order is read from the drawing.
- **Sort in two** (`sort`): things into two groups by one attribute, the two places named for it ("the red ones", "the
  circles", "the long ones"). Steps: by colour; by shape; by length, long against short; by length, nearer the middle.

Transfer kinds (held out of practice): **Next longer** (a length is shown; the tile is the one that comes next after it
in a row from shortest to longest) and **Long or short** (one ribbon or pencil is shown and the tile is the group it
belongs in, the words "long" and "short", so each of the two sorted groups is named without being sorted).
"""

import random
from itertools import pairwise

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import InvalidRound, LengthDrawing, LengthLook, Option, Piece, Place

FRAME = 10  # every length is drawn on a frame of ten cubes, the same on every piece (as kinds/measures.py)
ORDINALS = ("first", "second", "third", "fourth", "fifth")
MOST = 4  # tiles to pick from at most (In the middle and Which does not belong)

# `top` for Put in order by length: the step. 0 and 1 are shortest first; from 2 either end comes first.
ORDER_FAR, ORDER_NEAR, ORDER_EITHER, ORDER_CLOSE = 0, 1, 2, 3
_GAP = {ORDER_FAR: 3, ORDER_NEAR: 2, ORDER_EITHER: 2, ORDER_CLOSE: 1}  # the least difference between two lengths

# `top` for Sort in two: the attribute, and for length how far apart long and short are.
BY_COLOUR, BY_SHAPE, BY_LENGTH, BY_LENGTH_NEAR = 0, 1, 2, 3
PIECES = (4, 6)  # two groups of two or three


def _lengths(rng: random.Random, n: int, gap: int) -> list[int]:
    """`n` different lengths from 1 to FRAME, at least `gap` apart, shortest first."""
    for _ in range(1000):
        picked = sorted(rng.sample(range(1, FRAME + 1), n))
        if all(b - a >= gap for a, b in pairwise(picked)):
            return picked
    raise InvalidRound(f"no {n} lengths {gap} apart in {FRAME}")


def _piece(n: int, look: LengthLook, noun: str) -> Piece:
    # The word is the piece's label for a screen reader, which cannot see how long it is drawn, and tells the pieces
    # apart. It is never spoken (`say_on_hover` and `read_aloud` stay off), since it would give the order away.
    return Piece(
        id=f"len{n}",
        picture=f"len{n}",
        word=f"a {noun} {n} cube{'s' if n > 1 else ''} long",
        drawing=LengthDrawing(length=n, max=FRAME, look=look),
    )


def order_sizes(rng: random.Random, choices: int, top: int | None = None) -> Body:
    step = ORDER_CLOSE if top is None else top
    n = max(3, min(len(ORDINALS), choices))
    look: LengthLook = rng.choice(["ribbon", "pencil"])
    lengths = _lengths(rng, n, _GAP[step])
    shortest_first = step < ORDER_EITHER or rng.random() < 0.5
    ordered = lengths if shortest_first else lengths[::-1]
    pieces = [_piece(k, look, look) for k in lengths]
    rng.shuffle(pieces)
    first, last = ("shortest", "longest") if shortest_first else ("longest", "shortest")
    return Body(
        prompt=f"Put them in order, {first} first.",
        say=f"Put the {look}s in order. Put the {first} first and the {last} last.",
        pieces=pieces,
        places=[
            Place(id=w, picture="", word=w, takes=[f"len{k}"], holds=1) for w, k in zip(ORDINALS, ordered, strict=False)
        ],
        done_feedback=f"Yes! From the {first} to the {last}.",
    )


def _two_places(rng: random.Random, groups: list[tuple[str, str, list[Piece]]]) -> list[Place]:
    places = [Place(id=pid, picture="", word=word, takes=[p.id for p in ps], holds=len(ps)) for pid, word, ps in groups]
    rng.shuffle(places)
    return places


def sort_in_two(rng: random.Random, choices: int, top: int | None = None) -> Body:
    step = BY_LENGTH_NEAR if top is None else top
    total = max(PIECES[0], min(PIECES[1], choices))
    sizes = (total - total // 2, total // 2)
    groups: list[tuple[str, str, list[Piece]]]
    if step in (BY_COLOUR, BY_SHAPE):
        shapes = list(lexicon.words().shapes)
        attr = "colour" if step == BY_COLOUR else "shape"
        # a value that has as many shapes as the biggest group needs (a lone diamond could not fill a group)
        values = sorted(
            v
            for v in {getattr(t, attr) for t in shapes}
            if v and sum(getattr(t, attr) == v for t in shapes) >= sizes[0]
        )
        a, b = rng.sample(values, 2)
        groups = []
        for value, k in zip((a, b), sizes, strict=True):
            have = sorted((t for t in shapes if getattr(t, attr) == value), key=lambda t: t.id)
            ps = [Piece(id=t.id, picture=t.picture, word=t.word) for t in rng.sample(have, k)]
            groups.append((f"{attr}_{value}", f"the {value} ones" if step == BY_COLOUR else f"the {value}s", ps))
        prompt = (
            "Put the shapes in two groups, by colour."
            if step == BY_COLOUR
            else "Put the shapes in two groups, by shape."
        )
        done = "Yes! Each group is all one colour." if step == BY_COLOUR else "Yes! Each group is all one shape."
    else:
        look: LengthLook = rng.choice(["ribbon", "pencil"])
        short_to, long_from = (3, 8) if step == BY_LENGTH else (4, 7)
        shorts = rng.sample(range(1, short_to + 1), sizes[1])
        longs = rng.sample(range(long_from, FRAME + 1), sizes[0])
        groups = [
            ("long", "the long ones", [_piece(k, look, look) for k in longs]),
            ("short", "the short ones", [_piece(k, look, look) for k in shorts]),
        ]
        prompt = f"Put the {look}s in two groups: the long ones and the short ones."
        done = "Yes! The long ones are together, and the short ones."
    pieces = [p for _, _, ps in groups for p in ps]
    rng.shuffle(pieces)
    return Body(prompt=prompt, pieces=pieces, places=_two_places(rng, groups), done_feedback=done)


def _tile(n: int, look: LengthLook, ok: bool, feedback: str, why: str, reveal: str) -> Option:
    return Option(
        id=f"length{n}",
        picture=f"length{n}",
        word=f"a {look} {n} cube{'s' if n > 1 else ''} long",
        correct=ok,
        feedback=feedback,
        distractor="" if ok else why,
        reveal=reveal if ok else "",
        drawing=LengthDrawing(length=n, max=FRAME, look=look),
    )


def next_longer(rng: random.Random, choices: int) -> Body:
    """Transfer for Put in order by length: a length is shown, and the tile is the one that comes next after it in a row
    from the shortest to the longest, one cube longer, not the longest and not a shorter one."""
    look: LengthLook = rng.choice(["ribbon", "pencil"])
    shown = rng.randint(2, 6)
    right = shown + 1  # the next one in a row one cube apart, as Put in order by length's last step lays it out
    # the wrong ones: shorter than the one shown (the row the wrong way), or longer by more than one cube (one skipped)
    wrong = [(n, dx.OTHER_END) for n in range(1, shown)] + [(n, dx.NOT_THE_MOST) for n in range(right + 1, FRAME + 1)]
    rng.shuffle(wrong)
    k = max(2, min(MOST, choices))
    tiles = [
        _tile(
            right, look, True, "Yes! That one comes next, a little longer.", "", "That one comes next, a little longer."
        ),
        *(
            _tile(
                n,
                look,
                False,
                "No, that one is shorter." if why == dx.OTHER_END else "No, that one is too long: one comes before it.",
                why,
                "",
            )
            for n, why in wrong[: k - 1]
        ),
    ]
    rng.shuffle(tiles)
    return Body(
        prompt="Which one comes next, a little longer?",
        say="Look at this one. Which one comes next in a row from short to long? Just a little longer.",
        drawing=LengthDrawing(length=shown, max=FRAME, look=look),
        options=tiles,
        answer=f"length{right}",
    )


def long_or_short(rng: random.Random, choices: int) -> Body:
    """Transfer for Sort in two: one length is shown, and the learner says which group it would go in. Always two tiles:
    there are only two groups."""
    look: LengthLook = rng.choice(["ribbon", "pencil"])
    long = rng.random() < 0.5
    n = rng.randint(8, FRAME) if long else rng.randint(1, 3)
    said = "long" if long else "short"
    tiles = [
        Option(
            id=w,
            picture=w,
            word=w,
            correct=w == said,
            feedback=f"Yes! That one is {said}." if w == said else f"No, that one is {said}.",
            distractor="" if w == said else dx.OTHER_END,
            reveal=f"That one is {said}." if w == said else "",
        )
        for w in ("long", "short")
    ]
    rng.shuffle(tiles)
    return Body(
        prompt="Is this one long or short?",
        read_aloud=True,  # the tiles are words: a learner who cannot read yet hears them
        say_on_hover=True,
        drawing=LengthDrawing(length=n, max=FRAME, look=look),
        options=tiles,
        answer=said,
    )
