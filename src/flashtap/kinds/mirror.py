"""Mirror pictures (0.101.0, docs/explore.md): a picture that is the same each side of a line, stamped on strata-react's
`StampGrid`. The research graph's `maths.geometry.shapes.line_symmetry` ("find a line of symmetry by folding or with a
mirror"), the making that comes before the finding.

- **Make it match** (`stamp_grid`, `maths.geometry.symmetry`): a grid and a stamp. At the first step the mirror does half
  the work (each stamp is reflected as it is made) and a picture to copy is shown; at the next the learner is given one
  half of a picture and stamps the other so it is the same each side of the line, the mirror gone.
- **The mirror's side** (`select_one`, held out): the same knowledge as words, no grid: "a star is in column 1 on the left,
  which column is the matching star in on the right", so a learner who stamped by copying the picture is told from one
  who knows where a mirror puts things.

Answered and judged as a set clock is: the options are every grid the board can reach (with the mirror, every grid the same
each side of its line, 16 or 64; without, every grid that keeps the half given, 16 or 64: `mechanics.check`), an option's id
is the grid ("#..#/.##.", a row to each "/"), and Check sends the one on the screen. The grids are small so the list is: a
picture to 4 across stops at 64 states. A wrong grid is named for the slip it shows: the half copied across and not
reflected, or one square wrong (`flashtap.distractors`). Said and printed lines are the same few for every grid (feedback
is one line), as a line is made once for every sentence a round can say.
"""

import itertools
import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Option, StampPicture

# `top` for Make it match: the mirror does half, then a 2 by 4 to finish, then a 3 by 4 (or 4 by 3) across or down.
MIRROR_HELPS, FINISH_SMALL, FINISH_LARGE = 0, 1, 2
# `top` for The mirror's side: how many columns wide the picture is.
WIDE_4, WIDE_6, WIDE_8 = 0, 1, 2
WIDTHS = {WIDE_4: 4, WIDE_6: 6, WIDE_8: 8}
STAMPS = (
    ("noto:star", "star"),
    ("noto:balloon", "balloon"),
    ("noto:sailboat", "boat"),
    ("noto:duck", "duck"),
    ("noto:red-apple", "apple"),
)

Grid = tuple[tuple[bool, ...], ...]


def grid_id(rows: list[str]) -> str:
    return "/".join(rows)


def answer_set(top: int | None) -> int:
    """How many grids a Make it match round at a step's `top` offers: 2 to the free cells (4 at the first two steps, 6 at
    the last). A round by hand (`top` None) is the smallest, the chance of a guess at its highest."""
    return 2 ** (6 if top == FINISH_LARGE else 4)


def _row(cells: tuple[bool, ...]) -> str:
    return "".join("#" if c else "." for c in cells)


def _reflect(half: list[tuple[bool, ...]], rows: int, columns: int, vertical: bool) -> list[str]:
    """The whole picture from its first half: each row reversed after itself (a line down the middle), or the rows
    reversed after themselves (a line across)."""
    if vertical:
        return [_row(r + r[::-1]) for r in half]
    return [_row(r) for r in half] + [_row(r) for r in half[::-1]]


def _copied(half: list[tuple[bool, ...]], vertical: bool) -> list[str]:
    """The slip: the half repeated beside itself, not reflected."""
    if vertical:
        return [_row(r + r) for r in half]
    return [_row(r) for r in half] + [_row(r) for r in half]


def make_match(rng: random.Random, choices: int, top: int | None = None) -> Body:
    step = rng.choice((MIRROR_HELPS, FINISH_SMALL, FINISH_LARGE)) if top is None else top
    vertical = step != FINISH_LARGE or rng.random() < 0.5
    rows, columns = (2, 4) if step != FINISH_LARGE else ((3, 4) if vertical else (4, 3))
    half_rows, half_columns = (rows, columns // 2) if vertical else (rows // 2, columns)
    free = half_rows * half_columns
    given = tuple(tuple(rng.random() < 0.5 for _ in range(half_columns)) for _ in range(half_rows))
    if not any(c for r in given for c in r):  # a picture with nothing in it is no picture to make
        given = (tuple(True for _ in range(half_columns)), *given[1:])
    picture, label = rng.choice(STAMPS)
    target = _reflect(list(given), rows, columns, vertical)
    where = "down the middle" if vertical else "across the middle"
    empty = ["." * columns] * rows
    start: list[str]
    shown_target: list[str]
    keep = [_row(r) for r in given]

    def halves(bits: tuple[bool, ...]) -> list[tuple[bool, ...]]:
        return [bits[i * half_columns : (i + 1) * half_columns] for i in range(half_rows)]

    if step == MIRROR_HELPS:
        prompt = f"Copy the picture. The mirror {where} stamps both sides."
        start = empty
        shown_target = target

        def reach(bits: tuple[bool, ...]) -> list[str]:
            return _reflect(halves(bits), rows, columns, vertical)  # the mirror makes every grid the same each side

    else:
        # the given half stays; the other half is every way it can be filled
        prompt = f"Finish the picture so it is the same each side of the line {where}."
        start = [r + "." * (columns - half_columns) for r in keep] if vertical else [*keep, *empty[: rows - half_rows]]
        shown_target = []

        def reach(bits: tuple[bool, ...]) -> list[str]:
            other = [_row(o) for o in halves(bits)]
            return [a + b for a, b in zip(keep, other, strict=True)] if vertical else [*keep, *other]

    copied = _copied(list(given), vertical)
    options: list[Option] = []
    for bits in itertools.product((False, True), repeat=free):
        grid = reach(bits)
        right = grid == target
        # how many of the free cells differ from the right ones
        off = sum(a != b for a, b in zip("".join(grid), "".join(target), strict=True))
        why = (
            ""
            if right
            else dx.MIRROR_COPIED
            if grid == copied and step != MIRROR_HELPS
            else dx.ONE_CELL_OFF
            if off == (1 if step != MIRROR_HELPS else 2)
            else dx.RANDOM
        )
        options.append(
            Option(
                id=grid_id(grid),
                picture=grid_id(grid),
                word=f"{sum(r.count('#') for r in grid)} {label}s"
                if sum(r.count("#") for r in grid) != 1
                else f"1 {label}",
                correct=right,
                feedback="Yes! It is the same each side of the line."
                if right
                else "No, look at each side of the line.",
                distractor=why,
                reveal="Here is the picture that matches on both sides." if right else "",
            )
        )
    return Body(
        prompt=prompt,
        say=prompt,
        options=options,
        answer=grid_id(target),
        stamps=StampPicture(
            title="Your picture",
            rows=rows,
            columns=columns,
            stamp=picture,
            label=label,
            mirror=("vertical" if vertical else "horizontal") if step == MIRROR_HELPS else None,
            start=start,
            target=shown_target,
        ),
    )


def mirror_side(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Where the matching square is: a square in column c of a picture n squares across, mirrored down the middle."""
    n = WIDTHS[rng.choice(list(WIDTHS)) if top is None else top]
    c = rng.randint(1, n // 2)
    answer = n + 1 - c
    others = [k for k in range(1, n + 1) if k != answer]
    named = {c + n // 2: dx.MIRROR_COPIED, answer - 1: dx.NEXT_SQUARE, answer + 1: dx.NEXT_SQUARE}
    pool = [k for k in named if k in others and k != answer]
    pool += [k for k in others if k not in pool]
    shown = [answer, *pool[: max(1, min(choices, 4) - 1)]]
    rng.shuffle(shown)
    ask = (
        f"A picture is {n} squares across with a line of symmetry down the middle. On the left, a star is in column {c}. "
        "Which column is its matching star in, on the right?"
    )
    return Body(
        prompt=ask,
        say=ask,
        options=[
            Option(
                id=str(k),
                picture=f"column {k}",
                word=f"column {k}",
                correct=k == answer,
                feedback="Yes! The mirror puts it as far from the middle on the other side."
                if k == answer
                else "No, a mirror puts it the same way from the middle, on the other side.",
                distractor="" if k == answer else named.get(k, dx.RANDOM),
                reveal=f"The matching star is in column {answer}." if k == answer else "",
            )
            for k in shown
        ],
        answer=str(answer),
        read_aloud=True,
    )
