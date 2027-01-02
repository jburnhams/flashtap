"""The things a round can ask about: a picture (an emoji for now), the word for it, the forms a sentence needs, and the
sound it starts with.

The canonical words live in the packaged `taxonomies` (`picture-words.csv`) and `learning-research`
(`picture-words-provenance.json`) snapshots (`src/flashtap/snapshots/`), superseding `packs/words.toml`; this
module turns them into the `Thing`s the round generators use (`words()`, read once on first use). Plurals and articles
are written per word where a rule would be wrong ("sheep", "some grapes"). `onset` is the word's first GPC from the
phonics inventory, or None when its first sound is outside it; the Letters round uses only words whose first grapheme
is one letter, so "What starts with C?" never mixes /k/ (cat) with /tʃ/ (chicken).
"""

from dataclasses import dataclass, replace
from functools import cache

from flashtap import content, pictured, pictures, snapshots, soundwords, wordsource
from flashtap.content.model import GPC
from flashtap.english import plural_of, with_article


@dataclass(frozen=True)
class Thing:
    id: str
    picture: str  # an emoji today; an image path once packs carry art
    word: str  # lower case, as said in a sentence: "police car"
    category: str
    plural: str = ""  # empty: word + "s"
    article: str = ""  # empty: "an" before a vowel letter, else "a"
    onset: GPC | None = None  # the first sound, when the phonics inventory has it
    aliases: tuple[str, ...] = ()  # other names for the picture (packs/words.toml `aliases`): "peanut" for the nut
    alias_onsets: tuple[GPC, ...] = ()  # how each alias starts, and each confusable word's own first sound
    confusable_ids: frozenset[str] = (
        frozenset()
    )  # words a learner could take this one for (packs/words.toml `confusable`)
    colour: str | None = None  # shapes only
    shape: str | None = None  # shapes only
    # Every sound in order, when the pack segments the word (0.42.0): the decodable words, for the kinds that hear,
    # count and read a whole word's sounds (kinds/phonics.py). Empty for a word given only its onset.
    sounds: tuple[GPC, ...] = ()
    sentences: tuple[str, ...] = ()  # said before Hear and find's question (packs/sentences.toml, sentences.py)
    level: int = 0  # 0 every kind may use it; 1 to 3 only Matching, Hear and find and Listen, from a step that opens it
    start_unsure: bool = False  # confusable with a word whose first sound is not known
    age: float = 0  # years a sound word (soundwords.py) is usually learnt at; 0 for a packaged word

    @property
    def many(self) -> str:
        return plural_of(self.word, self.plural)

    @property
    def a(self) -> str:
        """The word as a line names it: "an elephant", "some grapes", "milk"."""
        return with_article(self.word, self.article)

    @property
    def letter(self) -> str | None:
        """The capital letter for the Letters round: the first grapheme when it is a single letter, else None."""
        return self.onset.grapheme.upper() if self.onset and len(self.onset.grapheme) == 1 else None

    @property
    def onsets(self) -> frozenset[str]:
        """The first sound of every name the picture goes by and of every word it is confusable with: a question about a
        first sound counts them all, since a learner could fairly say either."""
        own: set[str] = {self.onset.phoneme} if self.onset else set()
        return frozenset(own | {g.phoneme for g in self.alias_onsets})

    @property
    def names(self) -> frozenset[str]:
        """Every name the picture goes by."""
        return frozenset({self.word, *self.aliases})

    def confusable(self, other: "Thing") -> bool:
        """A name of this picture is a name of the other, or one picture shows the other thing too (`pictured`): a
        learner could fairly take either for the word (a boat that is also called "ship" beside the ship). Such a pair
        is never on one board as answer and wrong tile."""
        return self.id != other.id and (
            other.id in self.confusable_ids
            or bool(self.names & other.names)
            or any(pictured.between(a, b) for a in self.names for b in other.names)
        )

    @property
    def ambiguous(self) -> bool:
        """Its names, or those of words it is confusable with, do not all start with the same sound, so a first-sound
        question could take it either way. A confusable word whose first sound is not known counts as another one: the
        live list had no sounds for "mouse", so a rat drawn much like one was sorted under r."""
        return len(self.onsets) > 1 or self.start_unsure

    def starts_with(self, phoneme: str) -> bool:
        return phoneme in self.onsets

    @property
    def label(self) -> str:
        """The word as a heading: "Police car"."""
        return self.word[0].upper() + self.word[1:]


def enough_words(count: int, tiles: int) -> None:
    """Refuse a template's own word list that is shorter than a round's tiles."""
    if count < tiles:
        raise ValueError(f"words: {count} words are too few for {tiles} choices.")


@dataclass(frozen=True)
class Lexicon:
    """`everything` is the level 0 words, which every kind draws from, so a later word never changes a kind that does
    not ask for it; `all` is every word, for the voice and for `at`."""

    everything: tuple[Thing, ...]
    later: tuple[Thing, ...] = ()  # level 1 to 3 (packs/words.toml `level`), by the earliest source that has the word
    letters: tuple[GPC, ...] = ()  # the one-letter GPCs of the phonics inventory: the letters a learner is taught
    gpcs: tuple[GPC, ...] = ()  # every GPC of the inventory, digraphs and trigraphs too (sh, igh), for Sounds
    sounding: tuple[Thing, ...] = ()  # more words with their sounds, for the sound kinds only (soundwords.py)
    split: tuple[Thing, ...] = ()  # those with a split digraph (cake): only for kinds answered by ear and picture

    def category(self, name: str) -> tuple[Thing, ...]:
        return tuple(t for t in self.everything if t.category == name)

    @property
    def animals(self) -> tuple[Thing, ...]:
        return self.category("animals")

    @property
    def food(self) -> tuple[Thing, ...]:
        return self.category("food")

    @property
    def vehicles(self) -> tuple[Thing, ...]:
        return self.category("vehicles")

    @property
    def shapes(self) -> tuple[Thing, ...]:
        return self.category("shapes")

    @property
    def all(self) -> tuple[Thing, ...]:
        return self.everything + self.later

    def at(self, level: int | None) -> tuple[Thing, ...]:
        """Every word up to `level` (None: all of them), level 0 first."""
        return self.everything + tuple(t for t in self.later if level is None or t.level <= level)

    @property
    def matching_pools(self) -> tuple[tuple[Thing, ...], ...]:
        """Matching keeps a round inside one category, so a cow is never matched among buses."""
        return (self.animals, self.food, self.vehicles)

    def pools(self, level: int | None, choices: int) -> tuple[tuple[Thing, ...], ...]:
        """The categories of the words up to `level` that have enough of them for `choices` tiles (never a shape: those
        are Colours' and Shapes' words). At level 0 these are the three of `matching_pools`; a later level adds the
        categories the later words make (home, clothes, nature...) as each grows big enough."""
        words = self.at(level)
        names = sorted({t.category for t in words if t.category != "shapes" and t.category != "things"})
        pools = tuple(p for p in (tuple(t for t in words if t.category == c) for c in names) if len(p) >= choices)
        return pools or (self.animals,)

    def sound_words_at(self, level: int | None) -> tuple[Thing, ...]:
        """`sound_words` among the words up to `level`: what Listen draws from."""
        return tuple(t for t in self.at(level) if t.letter is not None and t.category != "shapes")

    @property
    def countable(self) -> tuple[Thing, ...]:
        """Pictures a learner can count in a row."""
        return self.animals + self.food

    @property
    def letter_words(self) -> tuple[Thing, ...]:
        """Words with a plain first sound, for Letters."""
        return tuple(t for t in self.animals + self.food if t.letter is not None)

    @property
    def sound_words(self) -> tuple[Thing, ...]:
        """Every picture whose word starts with a one-letter grapheme, for Listen and Sort by sound (not the shapes,
        whose words are two: "red circle")."""
        return tuple(t for t in self.everything if t.letter is not None and t.category != "shapes")

    @property
    def segmented(self) -> tuple[Thing, ...]:
        """Every picture word the pack splits into sounds, later words too (a level 1 to 3 word may give `segments`
        in place of its onset): the words Phase 4's cluster and long-word kinds draw from (kinds/phase4.py)."""
        return tuple(t for t in self.all if t.sounds) + self.sounding

    @property
    def decodable(self) -> tuple[Thing, ...]:
        """Every picture whose word the pack splits into sounds, each one GPC of the inventory (kinds/phonics.py)."""
        return tuple(t for t in self.everything if t.sounds) + self.sounding


@cache
def picture_pool() -> tuple[Thing, ...]:
    """Every Noto picture in the catalogue, as a Thing: for the picture-only kinds (kinds/calculation.py).

    Kept apart from `words()`: a catalogue picture has no phonics segments, no voice clips and no teacher-checked
    title, so only a kind whose prompts never say a plural and never speak the word draws from it. Noto only (the
    owner's choice, 2026-12-06): Lucide line icons stay in the catalogue, but are not drawn until strata-react themes
    them for dark mode, where they are hard to see.
    """
    return tuple(
        Thing(id=p.id, picture=p.id, word=p.title_singular, category=p.category, plural=p.title_plural)
        for p in pictures.catalogue()
        if p.id.startswith("noto:")
    )


# The catalogue's groups that are all single things to count. The others also hold clock faces, moons, weather, scenes
# and signs: a clock face under "1 and how many make 2?" reads as a question about the time.
_COUNTING_CATEGORIES = frozenset({"animals-nature", "food-drink"})


@cache
def counting_pool() -> tuple[Thing, ...]:
    """The part of `picture_pool` a learner counts or lines up in a sum or a pattern: animals, plants and food."""
    return tuple(t for t in picture_pool() if t.category in _COUNTING_CATEGORIES)


# Upstream `picture-words.csv` and `picture-words-provenance.json` do not yet carry per-alias onset GPC segments;
# keep them explicit here rather than guessing by bare grapheme prefix (which can pick the wrong phoneme for digraphs).
_ALIAS_ONSETS: dict[str, str] = {
    "rooster": "r",
    "chilli": "ch",
    "peanut": "p",
}


def _alias_onset(alias: str, r: content.Registry) -> GPC:
    """Resolve an alias's explicit first GPC segment from the phonics inventory."""
    seg = _ALIAS_ONSETS.get(alias)
    if seg is None:
        raise ValueError(f"Alias {alias!r} has no explicit onset GPC segment in _ALIAS_ONSETS.")
    resolved = r.resolve(seg)
    if resolved is None:
        raise ValueError(f"Alias {alias!r} onset segment {seg!r} is not an unambiguous GPC in the inventory.")
    return resolved


@cache
def words() -> Lexicon:
    """The picture words from the canonical upstream snapshots, joined with the packs' phonics inventory and sentences.

    Read on first use rather than at import so a broken pack cannot stop `flashtap content check` from reporting errors.
    """
    r = content.load()
    said = r.sentences
    raw_words = snapshots.load_picture_words()
    id_map = {w.id: snapshots.legacy_word_id(w) for w in raw_words}
    gpcs_by_id: dict[str, tuple[GPC, ...]] = {}
    onset_by_id: dict[str, GPC | None] = {}
    confusables_by_id: dict[str, set[str]] = {w.id: set(w.related_confusables) for w in raw_words}
    for w in raw_words:
        parts = w.segments or ((w.onset,) if w.onset else ())
        resolved = tuple(g for g in (r.resolve(s) for s in parts) if g is not None)
        gpcs_by_id[w.id] = resolved
        # the first segment's or none: a later sound must not be asked as the one the word starts with
        onset_by_id[w.id] = r.resolve(parts[0]) if parts else None
        for other_id in w.related_confusables:
            confusables_by_id.setdefault(other_id, set()).add(w.id)
    things = tuple(
        Thing(
            id=id_map[w.id],
            picture=snapshots.resolve_picture_id(w.picture_ref),
            word=w.word,
            category=snapshots.legacy_category(w.category, w.tier),
            plural=w.plural,
            article=w.article,
            onset=onset_by_id[w.id],
            aliases=w.aliases,
            alias_onsets=(
                *(_alias_onset(a, r) for a in w.aliases),
                *(g for cid in sorted(confusables_by_id[w.id] - {w.id}) if (g := onset_by_id.get(cid)) is not None),
            ),
            start_unsure=any(onset_by_id.get(cid) is None for cid in confusables_by_id[w.id] - {w.id}),
            confusable_ids=frozenset(id_map[cid] for cid in confusables_by_id[w.id] - {w.id} if cid in id_map),
            colour=w.colour or None,
            shape=w.shape or None,
            # part of a word's sounds would be blended as another word, so it is all of them or none
            sounds=gpcs_by_id[w.id] if w.segments and len(gpcs_by_id[w.id]) == len(w.segments) else (),
            sentences=said.get(id_map[w.id], ()) if w.word == snapshots.packaged_words().get(w.id, w.word) else (),
            level=w.tier,
        )
        for w in raw_words
        if w.picture_ref
    )
    names = {
        n for t in things if t.sounds for n in (*t.names, t.many)
    }  # a word with no sounds yet (cake) may gain them
    inventory = tuple(r.gpcs())
    # Linked last: a picture is most often shared by a picture word and a sound word ("father" and "dad").
    both = _share_pictures((*things, *_sounding(names, inventory)))
    things, sounding = both[: len(things)], both[len(things) :]
    split = tuple(t for t in sounding if any("_" in g.grapheme for g in t.sounds))
    return Lexicon(
        tuple(t for t in things if t.level == 0),
        tuple(t for t in things if t.level > 0),
        # a letter once, with its first sound (o is /ɒ/, not also /ʌ/ as in mother): a letter round offers one tile a letter
        tuple({g.grapheme: g for g in reversed(r.gpcs()) if len(g.grapheme) == 1}.values())[::-1],
        inventory,
        tuple(t for t in sounding if t not in split),
        split,
    )


def _share_pictures(things: tuple[Thing, ...]) -> tuple[Thing, ...]:
    """The same things, where words drawn with one picture ("father" and "dad") are confusable with each other: the lists
    say which drawings look alike, not which words have the very same one, so the picture of dad stood as a d beside an f."""
    by_picture: dict[str, list[Thing]] = {}
    for t in things:
        if t.picture:
            by_picture.setdefault(t.picture, []).append(t)

    def linked(t: Thing) -> Thing:
        others = [o for o in by_picture.get(t.picture, ()) if o.id != t.id]
        if not others:
            return t
        return replace(
            t,
            confusable_ids=t.confusable_ids | {o.id for o in others},
            alias_onsets=(*t.alias_onsets, *(o.onset for o in others if o.onset is not None)),
            start_unsure=t.start_unsure or any(o.onset is None for o in others),
        )

    return tuple(linked(t) for t in things)


def _sounding(taken: set[str], gpcs: tuple[GPC, ...]) -> tuple[Thing, ...]:
    """The sound words strata-taxonomy gave that the inventory can spell and no picture word already is."""
    out: list[Thing] = []
    for word, row in sorted(wordsource.kept_sounds().items()):
        sounds = soundwords.align(word, row["sounds"].split(), gpcs)
        if sounds is None or word in taken:
            continue
        concept = row.get("concept")
        out.append(
            Thing(
                id=f"sound:{word}",
                picture=snapshots.library_picture(concept, row.get("tags", ""))
                if concept
                else snapshots.resolve_picture_id(word),
                word=word,
                category="things",
                article="the",  # "that's the milk": right for a thing and for a stuff alike
                onset=sounds[0],
                sounds=sounds,
                age=float(row["age"]),
            )
        )
    return tuple(out)
