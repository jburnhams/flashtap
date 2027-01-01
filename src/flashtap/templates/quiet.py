"""Tiles that must not be read out before the tap: spellings of one another.

A step's `read_aloud` and `say_on_hover` let a learner who cannot read yet hear each tile. Where the tiles differ by a
letter or two (`cities` | `citys`, `cat` | `cot`, `Monday` | `monday`), the question is which one is written right, and
saying them either gives the answer away or says the same thing twice. A generator marks such a round in its stimulus
(`QUIET_TILES`), since the aids are the step's and only the round knows its tiles.
"""

from __future__ import annotations

from collections.abc import Sequence

QUIET_TILES = "quiet_tiles"
# The other way about: this round's tiles are read out after the question whatever its step says, because what a picture
# is called is not the skill and a learner who does not know it can only guess (Letters' first steps).
READ_TILES = "read_tiles"
MOST_EDITS = 2  # "cities" | "citys"; "solid" | "liquid" is further apart, and reading those helps


def _letters(tile: str) -> str:
    """The letters of a tile of one or two words ("a lot" | "alot"), else "": sentences and numbers are not spellings."""
    if len(tile.split()) > 2:
        return ""
    kept = "".join(c for c in tile.casefold() if c.isalnum())
    return kept if kept.isalpha() else ""


def _edits(a: str, b: str) -> int:
    """Letters added, dropped, changed or swapped with a neighbour, to turn `a` into `b`."""
    before: list[int] = []
    last = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            cost = min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and y == a[i - 2]:
                cost = min(cost, before[j - 2] + 1)
            row.append(cost)
        before, last = last, row
    return last[-1]


def look_alike(answer: str, others: Sequence[str]) -> bool:
    """Whether a wrong tile is a near spelling of the right one: at most `MOST_EDITS`, and at most half its letters."""
    right = _letters(answer)
    if not right:
        return False
    return any(
        wrong and _edits(right, wrong) <= min(MOST_EDITS, max(1, max(len(right), len(wrong)) // 2))
        for wrong in map(_letters, others)
    )
