"""What else a picture shows besides the word it is for, so that no wrong tile also shows the answer.

"Which picture is d, o, g?" beside the picture for "dig", a puppy digging, has two right answers (the owner,
2027-01-01). A word's name and aliases do not say so: an action, a part or a state is always drawn on somebody.
strata-etch records it with the picture (`shows.things`), which `wordsource` keeps in the word's row with the drawing's
hash, as two words may share one drawing (child, children); `SEEN` holds the
ones looked at by hand, so that the packaged words and a service that has not recorded them yet are covered too.

`clash` is asked of every round a generator draws (`templates/own_wording.py`), whatever list its words came from, and
`Thing.confusable` uses `between` where a kind picks its own wrong tiles."""

from __future__ import annotations

import json
from collections.abc import Iterable
from functools import cache
from typing import cast

from strata_python.templates import BuiltRound

from flashtap import wordsource

# Word -> what its picture can also fairly be called. Looked at one by one (2027-01-01).
SEEN: dict[str, frozenset[str]] = {
    "dig": frozenset({"dog", "puppy"}),
    "hatch": frozenset({"chick", "egg"}),
    "hug": frozenset({"teddy", "bear"}),
    "knock": frozenset({"door"}),
    "mane": frozenset({"horse"}),
    "melt": frozenset({"snowman"}),
    "roll": frozenset({"panda"}),
    "scratch": frozenset({"cat"}),
    "sniff": frozenset({"dog", "puppy"}),
    "tail": frozenset({"fox"}),
}


def _things(row: dict[str, str]) -> frozenset[str]:
    """The row's `things`, as `wordsource` wrote them."""
    return frozenset(cast("list[str]", json.loads(row.get("things") or "[]")))


@cache
def _recorded() -> dict[str, frozenset[str]]:
    """What strata-etch says is in each word's picture, by word, and the words that have the very same drawing."""
    rows = {r["word"].casefold(): r for r in (*wordsource.kept_sounds().values(), *wordsource.kept().values())}
    sharing: dict[str, set[str]] = {}
    for word, r in rows.items():
        if drawing := r.get("drawing"):
            sharing.setdefault(drawing, set()).add(word)
    return {word: _things(r) | sharing.get(r.get("drawing", ""), set()) for word, r in rows.items()}


def seen(word: str) -> frozenset[str]:
    """What else the picture of `word` shows; empty when nobody has said, which is not "nothing"."""
    key = word.casefold()
    return (SEEN.get(key, frozenset()) | _recorded().get(key, frozenset())) - {key}


def between(a: str, b: str) -> bool:
    """Whether the picture of one word shows the other. Either way round: with the picture of "dig" above, a tile that
    reads "dog" is as fair an answer as the picture of "dig" is for the word "dog"."""
    return a.casefold() in seen(b) or b.casefold() in seen(a)


def _first(words: Iterable[str], others: Iterable[str]) -> tuple[str, str] | None:
    others = tuple(others)
    return next(((a, b) for a in words for b in others if between(a, b)), None)


def clash(built: BuiltRound) -> tuple[str, str] | None:
    """Two words of the round, one of whose pictures shows the other, where taking them for each other would be marked
    wrong: the right tile and a wrong one, or any two things to match or place. None for a round with no picture."""
    laid = (*built.options, *built.pieces, *built.places)
    if not (built.pictures or any(x.picture for x in laid)):
        return None
    right = {o.word for o in built.options if o.correct and o.word}
    if built.target_word:
        right.add(built.target_word)
    wrong = [o.word for o in built.options if not o.correct and o.word]
    placed = sorted({x.word for x in (*built.pieces, *built.places) if x.word})
    return _first(sorted(right), wrong) or _first(placed, placed)
