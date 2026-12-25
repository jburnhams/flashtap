"""What strata-taxonomy's `key-concepts` list (the things a picture library should show) has and Flashtap has no
picture for. Read-only: it asks the service for three lists, compares them with Flashtap's own words and catalogue, and
writes nothing.

The comparison is strata-python's (`clients.taxonomy.missing`, which strata-etch and strata-threedee use too): by
meaning first, so a palm tree does not answer for the palm of a hand, and by name only where one side has no meaning.
What this module says is which pictures Flashtap would show:

- a picture word or one of its aliases (`lexicon.words()`), or a Noto catalogue picture's name or title;
- the meaning of a picture word, as the taxonomy's `picture-words` list has it: the word "sheep" is drawn with the
  ewe, so it shows a sheep whatever the catalogue says the ewe is;
- the meaning of such a picture, as the taxonomy's shared catalogue (`pictures`) has it.

Only an `exact` item gives a meaning, since a `broad` one is one kind of it (a 1st place medal is not "medal").

A catalogue picture's search tags never count (they do not name it), nor do Lucide line icons (in the catalogue but
not drawn, see `lexicon.picture_pool`). No group is left out: a picture can show an action or the weather.
"""

from __future__ import annotations

from pydantic import BaseModel
from strata_python.clients.taxonomy import TaxonomyClient, WordList
from strata_python.clients.taxonomy import missing as items_missing

from flashtap import lexicon, pictures, snapshots

KEY_CONCEPTS = "key-concepts"


class MissingItem(BaseModel):
    word: str
    group: str
    level: int  # 1 for the words young children meet most, 3 for the least
    meaning: str
    definition: str


class Tally(BaseModel):
    level: int
    covered: int
    total: int


class MissingResult(BaseModel):
    word_list: str
    version: str
    pictures_version: str
    wanted: int
    levels: list[Tally]
    missing: list[MissingItem]  # in the list's order


def _by_name() -> dict[str, str]:
    """Every name Flashtap draws a picture for. A picture word wins over the catalogue: it is what a round shows."""
    out: dict[str, str] = {}
    for word in lexicon.words().all:
        for name in (word.word, *word.aliases):
            out.setdefault(name.lower(), word.picture)
    for thing in lexicon.picture_pool():  # its word is the catalogue's title
        out.setdefault(thing.word.lower(), thing.picture)
    for p in pictures.catalogue():
        if p.id.startswith("noto:"):
            out.setdefault(p.name.lower(), p.id)
    return out


def _meanings(shared: WordList, names: dict[str, str]) -> dict[str, set[str]]:
    """Flashtap's picture -> the meanings it shows, from the shared catalogue's items that Flashtap has."""
    out: dict[str, set[str]] = {}
    for item in shared.items:
        if not item.meaning or item.relation != "exact":
            continue
        name = item.fields.get("name", item.label)
        # The catalogue's own name first; else the Etch concept name a picture word is drawn by. Never the item's
        # aliases: they are search keywords.
        ref = names.get(name.lower())
        if ref is None:
            try:
                ref = snapshots.resolve_picture_id(name)
            except ValueError:
                continue
        if ref.startswith("noto:"):
            out.setdefault(ref, set()).add(item.meaning)
    return out


def _held(shared: WordList, picture_words: WordList) -> tuple[set[str], dict[str, str | None]]:
    """The meanings Flashtap can show, and each name it draws with that name's meaning (None: nobody has said)."""
    refs = _by_name()
    shown = _meanings(shared, refs)
    # `missing` asks only whether a name has a meaning to compare (all of them are in the set), so any one will do.
    names: dict[str, str | None] = {name: min(shown[ref]) if ref in shown else None for name, ref in refs.items()}
    meanings = {m for ms in shown.values() for m in ms}
    words = lexicon.words().all
    listed = {i.label.lower(): i.meaning for i in picture_words.items if i.meaning and i.relation == "exact"}
    for word in words:  # an alias's own meaning is recorded nowhere, so it answers by name
        names |= {a.lower(): None for a in word.aliases}
    for word in words:
        if meaning := listed.get(word.word.lower()):
            names[word.word.lower()] = meaning
            meanings.add(meaning)
    return meanings, names


def missing(client: TaxonomyClient, *, group: str = "", level: int = 0) -> MissingResult:
    """The key concepts Flashtap has no picture for; `level` leaves out the rarer words, `group` all other groups.

    Raises the client's `Unavailable` or `Rejected` when the service does not answer for a list, and `ValueError`
    for a group the list does not have.
    """
    wanted = client.word_list(KEY_CONCEPTS)
    shared = client.word_list("pictures")
    groups = sorted({i.fields.get("group", "") for i in wanted.items})
    if group and group not in groups:
        raise ValueError(f"no group {group!r} on {KEY_CONCEPTS}; it has {', '.join(groups)}")
    items = [
        i
        for i in wanted.items
        if (not group or i.fields.get("group") == group) and (not level or int(i.fields.get("level", 0)) <= level)
    ]
    meanings, names = _held(shared, client.word_list("picture-words"))
    gaps = items_missing(items, meanings=meanings, names=names)
    gap_ids = {i.id for i in gaps}
    levels: list[Tally] = []
    for n in sorted({int(i.fields.get("level", 0)) for i in items}):
        at = [i for i in items if int(i.fields.get("level", 0)) == n]
        levels.append(Tally(level=n, covered=sum(i.id not in gap_ids for i in at), total=len(at)))
    return MissingResult(
        word_list=wanted.name,
        version=wanted.version,
        pictures_version=shared.version,
        wanted=len(items),
        levels=levels,
        missing=[
            MissingItem(
                word=i.label,
                group=i.fields.get("group", ""),
                level=int(i.fields.get("level", 0)),
                meaning=i.meaning or "",
                definition=wanted.meanings[i.meaning].definition if i.meaning and i.meaning in wanted.meanings else "",
            )
            for i in gaps
        ],
    )
