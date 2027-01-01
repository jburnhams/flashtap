"""Tiles that must not be read out before the tap: spellings of one another.

A step's `read_aloud` and `say_on_hover` let a learner who cannot read yet hear each tile. Where the tiles differ by a
letter or two (`cities` | `citys`, `cat` | `cot`, `Monday` | `monday`), the question is which one is written right, and
saying them either gives the answer away or says the same thing twice. A generator marks such a round in its stimulus
(`QUIET_TILES`), since the aids are the step's and only the round knows its tiles.

Saying a tile's name as a mouse comes over it is no longer something a kind asks for (the owner, 2027-01-01: "voice on
mouse over ... should be universal"): `names_said` is the one rule, on unless the name would answer the question. A
step's `say_on_hover` can still turn it on where the rule would not, and never turns it off.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, NamedTuple, Protocol, cast

if TYPE_CHECKING:
    from flashtap.mechanics import Option, Piece, Round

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


class Tile(NamedTuple):
    """A tile, piece or place as the rule sees it."""

    word: str
    picture: str
    drawn: bool  # a clock, a group, a length, a shape in parts: its name says what the learner is to work out from it


class _Named(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def word(self) -> str: ...
    @property
    def picture(self) -> str | None: ...


# Skills whose printed tiles are what is to be read, and those among them where the tiles only say the answer. Each by
# both its names: a built-in kind has the packs', a template learning-research's (`curriculum/ids.toml`).
_ENGLISH = ("literacy.", "english.word_reading.", "english.transcription.", "english.comprehension.")
READING = (
    *_ENGLISH,
    *(f"maths.{of}numerals.{what}" for of in ("", "number.") for what in ("recognise", "read_write", "same", "words")),
)
NOT_READING = ("literacy.letters.alphabet_order", "english.word_reading.alphabet_order")
_SMALL = frozenset(
    [
        "the",
        "and",
        "for",
        "its",
        "one",
        "picture",
        "group",
        "same",
        "different",
        "am",
        "an",
        "as",
        "at",
        "be",
        "by",
        "do",
        "go",
        "he",
        "if",
        "in",
        "is",
        "it",
        "me",
        "my",
        "no",
        "of",
        "on",
        "or",
        "so",
        "to",
        "up",
        "us",
        "we",
    ]
)  # by hand, not by length: an ox is a name
_DRAWN = ("clocks", "drawings", "fractions", "groups", "plates")


def _names(text: str) -> set[str]:
    """The words of a name or a question that can give a tile away, singular: "Find all the circles" names "circle"."""
    words = set(re.findall(r"[a-z]{2,}|\d+", text.casefold())) - _SMALL
    return {w.removesuffix("s") for w in words} - _SMALL


def _printed(tile: Tile) -> bool:
    """A tile that is letters or digits, not a picture (a picture is an emoji or a name such as `noto:duck`)."""
    return ":" not in tile.picture and any(c.isalnum() for c in tile.picture)


def names_said(
    *, quiet: bool, authored: bool, skill: str, said: str, answers: Sequence[Tile], tiles: Sequence[Tile]
) -> bool:
    """Whether a tile says its name as a mouse comes over it. `said` is all that is said before the first tap, `answers`
    the tiles whose naming would answer it: the right option, or every piece of a round of placing."""
    if quiet or not any(t.word for t in tiles):
        return False
    if authored:
        return True
    if any(
        t.drawn or (":" in t.picture and len(t.picture.split()) > 1) for t in tiles
    ):  # three ducks, a clock, a ribbon 5 cubes long
        return False
    if any(map(_printed, tiles)) and skill.startswith(READING) and not skill.startswith(NOT_READING):
        # "How many sounds in rain?" is answered with a number, which is not what is being read.
        return skill.startswith(_ENGLISH) and all(t.word.isdigit() for t in tiles)
    # A number on its own is not called for: the 3 of "3 and what make 6?" is given, not asked for.
    asked = _names(said)
    names = [_names(t.word) for t in tiles if not t.word.isdigit()]
    right = [_names(t.word) for t in answers if not t.word.isdigit()]
    wrong = [_names(t.word) for t in tiles if t not in answers]
    if not wrong and all(map(_printed, tiles)):  # "Start with Tuesday": its name is given, the order is asked for
        return True
    # "Which one is yellow?": a word of the question that is the answer's and no wrong tile's, nor every tile's ("Put 3
    # ducks in the basket").
    if (asked & set[str]().union(*right)) - set[str]().union(*wrong) - set[str].intersection(*(names or [set[str]()])):
        return False
    # "Find the yellow circle" among a yellow square and a red circle: only the answer is the whole of it.
    return not any(n and n <= asked for n in right) or any(n <= asked for n in wrong) or not wrong


def tiles_of(tiles: Iterable[_Named], stimulus: Mapping[str, Any]) -> list[Tile]:
    """A template round's tiles: what is drawn on one in place of its picture is in the stimulus, by its id.
    One with no picture prints its words; a picture's name comes without its `noto:` (`registry.picture_or_none`)."""
    found = (stimulus.get(f"{of}_{what}") for of in ("option", "piece") for what in _DRAWN)
    drawn = {i for by_id in found if by_id for i, drawing in cast("Mapping[str, object]", by_id).items() if drawing}

    def shown(t: _Named) -> str:
        if not t.picture:
            return t.word
        named = ":" not in t.picture and any(c.isalpha() for c in t.picture) and not any(map(str.isspace, t.picture))
        return f"picture:{t.picture}" if named else t.picture

    return [Tile(t.word, shown(t), t.id in drawn or getattr(t, "clock", None) is not None) for t in tiles]


def with_names(r: Round, *, quiet: bool = False) -> Round:
    """A built-in kind's round with `say_on_hover` by the rule (`names_said`)."""

    def tile(t: Option | Piece) -> Tile:
        given = (
            t.drawing,
            getattr(t, "clock", None),
            getattr(t, "fraction", None),
            getattr(t, "group", None),
            getattr(t, "plates", None),
        )
        return Tile(t.word, t.picture, any(g is not None for g in given))

    said = names_said(
        quiet=quiet,
        authored=r.say_on_hover,
        skill=next((s.skill for s in r.skills if s.role == "primary"), ""),
        said=" ".join((*r.lead, r.say, r.hear)),
        answers=[tile(t) for t in ([o for o in r.options if o.correct] or r.pieces)],
        tiles=[tile(t) for t in (*r.options, *r.pieces)],
    )
    return r if said == r.say_on_hover else r.model_copy(update={"say_on_hover": said})
