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
from collections.abc import Collection, Iterable
from dataclasses import dataclass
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
    "lamp": frozenset({"light"}),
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
    """What strata-etch says is in each word's picture, by word, and the words that have the very same drawing. Where
    the two lists draw a word differently, both drawings count for it: a pair kept apart without need costs one more
    draw, a missed one is a round with two right answers."""
    things: dict[str, set[str]] = {}
    drawings: dict[
        str, set[str]
    ] = {}  # word -> its drawings: both lists may have the word, either with more said of it
    sharing: dict[str, set[str]] = {}
    for r in (*wordsource.kept_sounds().values(), *wordsource.kept().values()):
        if not (word := r.get("word", "").casefold()):  # a live row may lack any cell
            continue
        things.setdefault(word, set()).update(_things(r))
        if drawing := r.get("drawing"):
            drawings.setdefault(word, set()).add(drawing)
            sharing.setdefault(drawing, set()).add(word)
    for word, held in drawings.items():
        things[word].update(*(sharing[d] for d in held))
    return {word: frozenset(names) for word, names in things.items()}


def seen(word: str) -> frozenset[str]:
    """What else the picture of `word` shows; empty when nobody has said, which is not "nothing"."""
    key = word.casefold()
    return (SEEN.get(key, frozenset()) | _recorded().get(key, frozenset())) - {key}


def between(a: str, b: str) -> bool:
    """Whether the picture of one word shows the other. Either way round: with the picture of "dig" above, a tile that
    reads "dog" is as fair an answer as the picture of "dig" is for the word "dog"."""
    return a.casefold() in seen(b) or b.casefold() in seen(a)


@cache
def _drawn(words: int) -> dict[str, frozenset[str]]:
    """Each picture's own words, so that a picture a template lays for another word still counts as what it is. `words`
    is the word list's identity: a refresh makes another."""
    from flashtap import lexicon  # lexicon asks `between`
    from flashtap.templates.registry import strip_icon_prefix  # as does a generator it registers

    del words
    out: dict[str, set[str]] = {}
    for t in lexicon.words().everything:
        out.setdefault(strip_icon_prefix(t.picture), set()).add(t.word.casefold())
    return {ref: frozenset(w) for ref, w in out.items()}


def _own(ref: str) -> frozenset[str]:
    """The words a picture is for."""
    from flashtap import lexicon
    from flashtap.templates.registry import strip_icon_prefix

    return _drawn(id(lexicon.words())).get(strip_icon_prefix(ref), frozenset())


@dataclass(frozen=True)
class _Laid:
    """A word of the round, and the picture the learner sees for it, if any."""

    word: str
    picture: str | None
    given: bool = False  # by a template, in place of the word's own

    def shows(self, word: str) -> bool:
        """Whether the picture on the board could also be called `word`."""
        if not self.picture:
            return False
        own = _own(self.picture) or frozenset({self.picture.rpartition(":")[2].replace("-", " ").casefold()})
        # A picture the template gave in place of the word's own shows what it shows, not what the word's own did.
        called = own | {name for w in own for name in seen(w)} | (frozenset[str]() if self.given else seen(self.word))
        return word.casefold() in called - {self.word.casefold()}


def _first(some: Iterable[_Laid], others: Iterable[_Laid]) -> tuple[str, str] | None:
    others = tuple(others)
    return next(
        (
            (a.word, b.word)
            for a in some
            for b in others
            if a.word.casefold() != b.word.casefold()
            and (
                a.shows(b.word)
                or b.shows(a.word)
                or ((a.given or b.given) and a.picture is not None and a.picture == b.picture)
            )
        ),
        None,
    )


def clash(built: BuiltRound, given: Collection[str] = ()) -> tuple[str, str] | None:
    """Two words of the round, one of whose pictures shows the other, where taking them for each other would be marked
    wrong: the right tile and a wrong one, or any two things to match or place. Only a picture on the board counts: a
    tile that reads "dig" beside the picture of a dog is plainly wrong. `given` are the words a template gave a picture
    of its own, two of which may then be the same one."""
    chosen = {w.casefold() for w in given}

    def laid(word: str, ref: str | None) -> _Laid:
        return _Laid(word, ref or None, word.casefold() in chosen)

    right = [laid(o.word, o.picture) for o in built.options if o.correct and o.word]
    for word in sorted({x.word for x in right} | ({built.target_word} if built.target_word else set())):
        for ref in built.pictures:
            own = _own(ref)  # a question may have a picture of something other than its answer, which says nothing
            if not own or word.casefold() in own or word.casefold() in chosen:
                right.append(laid(word, ref))
    wrong = [laid(o.word, o.picture) for o in built.options if not o.correct and o.word]
    placed = sorted({(x.word, x.picture or "") for x in (*built.pieces, *built.places) if x.word})
    things = [laid(word, ref) for word, ref in placed]
    return _first(right, wrong) or _first(things, things)
