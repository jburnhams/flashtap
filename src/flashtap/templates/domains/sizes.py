"""Put in order by length, and sort into two groups (0.65.0): two early skills the research places in its first bands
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

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import LengthDrawing, LengthLook, Option

FRAME = 10  # every length is drawn on a frame of ten cubes, the same on every piece (as kinds/measures.py)
ORDINALS = ("first", "second", "third", "fourth", "fifth")
MOST = 4  # tiles to pick from at most (In the middle and Which does not belong)

# `top` for Put in order by length: the step. 0 and 1 are shortest first; from 2 either end comes first.
ORDER_FAR, ORDER_NEAR, ORDER_EITHER, ORDER_CLOSE = 0, 1, 2, 3

# `top` for Sort in two: the attribute, and for length how far apart long and short are.
BY_COLOUR, BY_SHAPE, BY_LENGTH, BY_LENGTH_NEAR = 0, 1, 2, 3
PIECES = (4, 6)  # two groups of two or three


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
    wrong = [(n, dx.SHORTER) for n in range(1, shown)] + [(n, dx.SKIPPED_ONE) for n in range(right + 1, FRAME + 1)]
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
                "No, that one is shorter." if why == dx.SHORTER else "No, that one is too long: one comes before it.",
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
