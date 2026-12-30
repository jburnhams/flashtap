"""A template's own words for the reading and spelling rounds (`words`), in place of the built-in pool.

Authoring agents could not choose -tion or -ture words, or keep a round to the words of a lesson (2026-12-30). A word the
app already has keeps its picture, article and sounds; any other says which picture shows it. Checked when the template
is saved, so a list that cannot make a round says why then."""

from __future__ import annotations

import re
from collections.abc import Sequence
from functools import cache
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, model_validator

from flashtap import lexicon, pictures, snapshots
from flashtap.lexicon import Thing, enough_words
from flashtap.templates.domains.spelling import ORDINALS
from flashtap.templates.registry import picture_or_none

_WORD = re.compile(r"I|[a-z]+(?:['-][a-z]+)?")
MAX_LETTERS = 20
# Not asked of a young learner, whoever writes the list. Short on purpose: sad, bad and lost are words to read.
UNSUITABLE = frozenset(
    [
        "arse",
        "ass",
        "bitch",
        "blood",
        "cock",
        "crap",
        "damn",
        "dead",
        "death",
        "dick",
        "fuck",
        "gun",
        "hell",
        "kill",
        "piss",
        "sex",
        "shit",
        "slut",
    ]
)
# The American spellings an author is likeliest to type; not every one (the taxonomy's list is read only live).
AMERICAN = {
    "airplane": "aeroplane", "aluminum": "aluminium", "center": "centre", "color": "colour", "donut": "doughnut",
    "favorite": "favourite", "flavor": "flavour", "gray": "grey", "harbor": "harbour", "math": "maths", "mom": "mum",
    "neighbor": "neighbour", "pajamas": "pyjamas", "theater": "theatre",
}  # fmt: skip
# Said alike, so a round that says the word could mean either.
HOMOPHONES = tuple(
    frozenset(group.split())
    for group in (
        "to too two", "there their", "no know", "see sea", "be bee", "I eye", "for four", "by buy bye", "here hear",
        "one won", "so sew", "some sum", "son sun", "right write", "our hour", "knight night", "tail tale",
    )
)  # fmt: skip


MOST_TILES = len(ORDINALS)  # one place each, each named


class OwnWord(BaseModel):
    """One word of a template's own list; a bare string is the word alone."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    word: str
    picture: str = ""
    """A picture ref ('noto:station', 'picture:adventure' for one not drawn yet); empty for a word the app knows."""
    article: str = ""
    """How a line names it: 'a', 'an', 'some', 'the'. Empty: the word's own, or 'the' for a new word."""
    parts: tuple[str, ...] = ()
    """Spelling only: the letter tiles in order ('s', 't', 'a', 'tion'). Empty: the sounds of a word the app knows."""

    @model_validator(mode="before")
    @classmethod
    def _bare(cls, value: Any) -> Any:
        return {"word": value} if isinstance(value, str) else value


def check_picture(ref: str) -> str:
    """`ref`, if it names a picture there is: a `noto:` or `lucide:` id must be in the catalogue or Etch's library."""
    bad = picture_or_none(ref) is None
    # Told by the cleaned prefix, matched as written: "NOTO:x" or a padded id is in no catalogue.
    if (
        not bad
        and ref.strip().lower().startswith(("noto:", "lucide:"))
        and not ref.startswith(snapshots.LIBRARY_PICTURE)
    ):
        bad = ref not in _catalogue()
    if bad:
        raise ValueError(
            f"Not a picture there is: {ref!r} (e.g. 'noto:chicken', or 'picture:name' for one to be drawn)."
        )
    return ref


@cache
def _catalogue() -> frozenset[str]:
    return frozenset(p.id for p in pictures.catalogue())


@cache
def _known() -> dict[str, Thing]:
    words = lexicon.words()
    return {t.word: t for t in (*words.sounding, *words.split, *words.all)}  # a picture word wins


enough = enough_words


def check_words(words: Sequence[OwnWord]) -> None:
    """Each word suitable and British, none twice, and no two said alike."""
    seen: set[str] = set()
    for w in words:
        if len(w.word) > MAX_LETTERS or not _WORD.fullmatch(w.word):
            raise ValueError(f"words: {w.word!r} is not one word in small letters (or 'I').")
        if w.word in UNSUITABLE:
            raise ValueError(f"words: {w.word!r} is not a word to ask a young learner.")
        if w.word in AMERICAN:
            raise ValueError(f"words: {w.word!r} is the American spelling; write {AMERICAN[w.word]!r}.")
        if w.word in seen:
            raise ValueError(f"words: {w.word!r} is listed twice.")
        for group in HOMOPHONES:
            if w.word in group and (other := seen & group):
                raise ValueError(f"words: {w.word!r} and {min(other)!r} sound the same.")
        seen.add(w.word)


def things(words: Sequence[OwnWord]) -> tuple[Thing, ...]:
    """The words as things with a picture each, no two sharing one or confusable with each other."""
    out: list[Thing] = []
    for w in words:
        known = _known().get(w.word)
        if w.picture:
            picture = check_picture(w.picture)
        elif known:
            picture = known.picture
        else:
            raise ValueError(f"words: the app has no picture for {w.word!r}; give it one, {{word, picture}}.")
        thing = Thing(
            id=known.id if known else f"own_{w.word}",
            picture=picture,
            word=w.word,
            category=known.category if known else "things",
            article=w.article or (known.article if known else "the"),
            sounds=known.sounds if known else (),
            aliases=known.aliases if known else (),
            confusable_ids=known.confusable_ids if known else frozenset(),
        )
        for other in out:
            if picture_or_none(other.picture) == picture_or_none(thing.picture):
                raise ValueError(f"words: {other.word!r} and {thing.word!r} have the same picture.")
            if thing.confusable(other) or other.confusable(thing):
                raise ValueError(f"words: {other.word!r} and {thing.word!r} could be taken for each other.")
        out.append(thing)
    return tuple(out)


def parts(word: OwnWord) -> tuple[str, ...]:
    """The tiles that spell `word`."""
    known = _known().get(word.word)
    got = word.parts or tuple(g.grapheme for g in (known.sounds if known else ()))
    if not got or any("_" in p for p in got):
        raise ValueError(f"words: give {word.word!r} its letter tiles, {{word, parts}}.")
    if "".join(got) != word.word or len(got) < 2 or not all(got):
        raise ValueError(f"words: parts {list(got)} must be two or more that spell {word.word!r}.")
    if len(got) > MOST_TILES:
        raise ValueError(f"words: {word.word!r} has {len(got)} tiles; a word takes at most {MOST_TILES}.")
    if len(set(got)) != len(got):  # two equal tiles belong to two places and a tile may belong to one
        raise ValueError(f"words: {word.word!r} repeats a tile ({'-'.join(got)}), so it cannot be spelt by placing.")
    return cast("tuple[str, ...]", got)
