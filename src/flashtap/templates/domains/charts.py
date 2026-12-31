"""Tallies and pictograms (0.57.0): counting a tally, and reading a pictogram, each drawn by strata-react
(`TallyMarks`, `Pictogram`) as the big picture.

- **Tally count** (`select_one`, numerals): strokes counted in fives, four upright and the fifth across them, so a
  learner counts a gate as five and not as one. To 10, to 20, then to 30.
- **Which has the most** (`select_one`, the rows' names): a pictogram with one picture for each thing, rows of different
  lengths. Two rows, then three, then "the fewest" as well as "the most" (the other end is the slip that tells reading
  the question from reading the graph), then four.
- **Read the pictogram** (`select_one`, numerals): how many in a row, each picture one, then two, five and ten. The key
  is drawn on the graph and said in the question, since it is not a number to guess; the pictures counted without it
  (4 for eight, each stands for two) is the slip.

The rows are named by the picture catalogue's plurals ("Cats"), drawn as words: strata-react's `Pictogram` draws its
marks as circles, which is the point (a mark stands for a thing without drawing one), and its row labels are text, so
a learner who cannot read yet needs a grown-up to read the rows (the tiles of "which has the most" are read aloud).
"""

import random
from functools import cache

from flashtap import distractors as dx
from flashtap import pictures
from flashtap.kinds import Body
from flashtap.mechanics import Option, PictogramDrawing, PictogramRow, TallyDrawing
from flashtap.templates.domains.counting import word
from flashtap.templates.domains.structured import numeral_tiles
from flashtap.templates.helpers import (
    TALLY_TO_10 as TALLY_TO_10,
)
from flashtap.templates.helpers import (
    TALLY_TO_20 as TALLY_TO_20,
)
from flashtap.templates.helpers import (
    TALLY_TO_30 as TALLY_TO_30,
)

MOST = 4  # tiles at most

# `top` for Which has the most: 0 asks for the most, 1 for the most or the fewest.
ASK_MOST, ASK_EITHER = 0, 1
# `top` for Read the pictogram: the most the rows may show, which sets what one picture stands for (a tenth of it).
READ_TO_10, READ_TO_20, READ_TO_50, READ_TO_100 = 10, 20, 50, 100
PICTURES_AT_MOST = 10  # a row's pictures: Pictogram draws up to twelve, and ten still reads at a phone's width


def tally_count(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many strokes: a tally in gates of five, numerals to pick from."""
    high = TALLY_TO_30 if top is None else top
    n = rng.randint(1, high)
    gates = n // 5 + n % 5  # each bundle counted as one stroke, the loose strokes counted as they are
    right = f"The tally shows {word(n)}."
    return Body(
        prompt="How many does the tally show?",
        say="How many does the tally show? Count the fives, then the rest.",
        drawing=TallyDrawing(count=n),
        options=numeral_tiles(
            n, 1, high + 1, choices, rng, right, [(gates, dx.GATES_COUNTED)], wrong="No, count again."
        ),
        answer=str(n),
    )


# Names that take in other rows' things (an owl is one of the birds), so two rows could both be right.
_GROUP_NAMES = {"birds", "bugs", "flowers"}


@cache
def _pool() -> tuple[pictures.Picture, ...]:
    """Animals and living things whose title is one plain word ("Cats", never "Cow faces" or "Leaf fluttering in wind"),
    since a row's name is read by a learner and said by the voice."""
    seen: set[str] = set()  # two pictures can share a title (two dragons): a row's name must be one thing
    out: list[pictures.Picture] = []
    for p in pictures.catalogue():
        title_ok = p.title_singular.isalpha() and p.title_plural.isalpha()
        if (
            p.category == "animals-nature"
            and p.plural_checked
            and title_ok
            and p.title_plural not in seen | _GROUP_NAMES
        ):
            seen.add(p.title_plural)
            out.append(p)
    return tuple(out)


def _rows(rng: random.Random, n: int) -> list[pictures.Picture]:
    """`n` different things for the rows, chosen from `_pool`."""
    return rng.sample(_pool(), n)


def things(rng: random.Random, n: int) -> list[pictures.Picture]:
    """`n` different things for a chart's rows (the pictogram's, and a chart the learner builds, kinds/builds.py)."""
    return _rows(rng, n)


def _name(p: pictures.Picture) -> str:
    return p.title_plural.capitalize()


def _row(p: pictures.Picture) -> str:
    """The subject of a sentence about one row: "The cats row" (a plural name alone would say "Cats has the most")."""
    return f"The {p.title_plural.lower()} row"


def pictogram_most(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Which row has the most (or the fewest): a pictogram of two to four rows, the rows' names to pick from."""
    rows = max(2, min(choices, MOST))
    ask = rng.choice((ASK_MOST, ASK_EITHER)) if top is None else top
    fewest = ask == ASK_EITHER and rng.random() < 0.5
    things = _rows(rng, rows)
    values = rng.sample(range(1, PICTURES_AT_MOST + 1), rows)
    ranked = sorted(zip(values, things, strict=True), key=lambda vt: vt[0], reverse=not fewest)
    answer = ranked[0][1]
    opposite = ranked[-1][1]
    options = [
        Option(
            id=p.id,
            picture=p.id,
            word=_name(p),
            correct=p.id == answer.id,
            feedback=(
                f"Yes! {_row(p)} has the {'fewest' if fewest else 'most'}."
                if p.id == answer.id
                else f"No, {_row(p)[0].lower()}{_row(p)[1:]} does not."
            ),
            distractor="" if p.id == answer.id else (dx.OTHER_END if p.id == opposite.id else dx.OTHER_ROW),
            reveal=f"{_row(p)} had the {'fewest' if fewest else 'most'}." if p.id == answer.id else "",
        )
        for _, p in ranked
    ]
    rng.shuffle(options)
    row_data = [PictogramRow(label=_name(p), value=v) for v, p in zip(values, things, strict=True)]
    asked = "fewest" if fewest else "most"
    return Body(
        prompt=f"Which has the {asked}?",
        say=f"Look at the pictures in each row. Which has the {asked}?",
        drawing=PictogramDrawing(rows=row_data),
        options=options,
        answer=answer.id,
        read_aloud=True,
    )


def pictogram_read(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """How many in a row: a pictogram, one picture for each `each` of them (a key says which), numerals to pick from."""
    each = rng.choice((1, 2, 5, 10)) if top is None else top // PICTURES_AT_MOST
    rows = rng.randint(2, 4)
    things = _rows(rng, rows)
    pics = rng.sample(range(1, PICTURES_AT_MOST + 1), rows)
    asked = rng.randrange(rows)
    n = pics[asked] * each
    key = f" Each picture stands for {word(each)}." if each > 1 else ""
    many = things[asked].title_plural
    slips = [(pics[asked], dx.PICTURES_COUNTED)] if each > 1 else []
    return Body(
        prompt=f"How many {many}?{key}",
        say=f"How many {many}?{key}",
        drawing=PictogramDrawing(
            rows=[PictogramRow(label=_name(p), value=k * each) for p, k in zip(things, pics, strict=True)], each=each
        ),
        options=numeral_tiles(
            n,
            each,
            PICTURES_AT_MOST * each,
            choices,
            rng,
            f"There are {word(n)}.",
            [],
            step=each,
            anywhere=slips,
            wrong="No, count the pictures again.",
        ),
        answer=str(n),
    )


def pictogram_count(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Which has the most: the same one-to-one pictogram, asked how many pictures are in a row."""
    rows = rng.randint(2, 4)
    things = _rows(rng, rows)
    values = rng.sample(range(1, PICTURES_AT_MOST + 1), rows)
    asked = rng.randrange(rows)
    n = values[asked]
    many = things[asked].title_plural
    return Body(
        prompt=f"How many {many} are there?",
        drawing=PictogramDrawing(
            rows=[PictogramRow(label=_name(p), value=v) for p, v in zip(things, values, strict=True)]
        ),
        options=numeral_tiles(
            n, 1, PICTURES_AT_MOST, choices, rng, f"There are {word(n)} {many}.", wrong="No, count the pictures again."
        ),
        answer=str(n),
    )
