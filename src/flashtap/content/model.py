"""The shapes a content pack is written in (spec §3, "Ontology architecture"): what each TOML table may hold.

These models check one entry on its own (types, required fields, id format). What needs the whole registry (an edge's
other end exists, `prerequisite_strong` has no cycle, every skill is in the research) is `content.check`.

Why these shapes:

- **Skills, not ages or years.** A skill is a capability plus the parameter ranges it is defined over (spec §3: "core
  capability + parameters", never one skill per Cartesian combination). Nothing here holds an age, a year group or a
  stage: curriculum stages are labels on objectives (`Objective.stage`), and an objective points at skills. Objectives
  are not written here at all: they come from the curriculum bundle, so a skill from a later stage is one more
  `[[skills]]` entry and, if the research maps it, it shows under its objectives with no schema change.
- **Typed edges with provenance.** Every edge names its relation, its confidence and the source it rests on, because
  the spec warns that ordering is often probabilistic and never to be inferred from curriculum order alone (§2, §3).
  An edge is written on either end (`to` or `from`) so an author can keep a skill's prerequisites with the skill.
- **Phonics as data.** A phonics sequence is a list of sets of grapheme-phoneme correspondences in IPA (UK English by
  default, §5). It is configurable (another programme is another sequence), but each one is kept in its own order.
- **Words with their sounds.** A word carries its spelling split into graphemes, each resolved to a phoneme through
  the GPC inventory, so "what starts with /k/" and "decodable after set 3" are computed, not hand-kept lists.
"""

import re
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")


def _id(v: str) -> str:
    if not _ID.match(v):
        raise ValueError(f"{v!r} is not an id: lower case words joined by dots, such as maths.counting.objects")
    return v


Id = Annotated[str, AfterValidator(_id)]


class Strict(BaseModel):
    """Every content model refuses keys it does not know: a misspelt key in a pack is an error, not a silent default."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Source(Strict):
    id: Id
    title: str
    url: str = Field(pattern=r"^https://")
    publisher: str = ""
    edition: str = ""  # the version read: "Effective 1 September 2026"
    checked: date | None = None  # when someone compared what the packs claim with the source itself; None: not yet


class Domain(Strict):
    id: Id
    title: str


class Strand(Strict):
    id: Id
    domain: Id
    title: str


class Dimension(Strict):
    """A parameter a skill is defined over (spec §4-§6): a number range, a set of representations, an ordered scale."""

    id: Id
    title: str
    kind: Literal["range", "set", "ordered"]
    low: int | None = None  # range only: the smallest value any skill may use
    high: int | None = None
    values: tuple[str, ...] = ()  # set and ordered: every value a skill may use (ordered: easiest first)
    description: str = ""

    @model_validator(mode="after")
    def _kind_fits(self) -> "Dimension":
        if self.kind == "range":
            if self.low is None or self.high is None or self.low > self.high or self.values:
                raise ValueError(f"dimension {self.id}: a range needs low <= high and no values")
        elif not self.values or self.low is not None or self.high is not None:
            raise ValueError(f"dimension {self.id}: a {self.kind} needs values and no low or high")
        elif len(set(self.values)) != len(self.values):
            raise ValueError(f"dimension {self.id}: repeated values")
        return self


class Relation(StrEnum):
    """Skill-to-skill relations from spec §3. The others it lists live elsewhere: `maps_to_curriculum` is an objective's
    `skills`, `misconception_of` is a misconception's `skills`, and the mechanic relations (`teaches`, `practises`,
    `assesses_*`) arrive with the mechanics (plan PR 3)."""

    PREREQUISITE_STRONG = "prerequisite_strong"  # normally necessary for the target; ask for evidence of it first
    FACILITATES = "facilitates"  # helps, not required
    PART_OF = "part_of"  # taxonomy, not order
    RELATED_TO = "related_to"  # overlap, no causal claim
    CONFOUNDED_BY = "confounded_by"  # the other skill can explain errors on this one


class Confidence(StrEnum):
    # Words, not a probability: these are judgements from guidance and literature, and a number would claim precision
    # nobody has measured. The learner model (plan PR 4) estimates from evidence instead.
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EdgeSpec(Strict):
    """An edge as written on a skill: exactly one of `to` (this skill -> other) or `from` (other -> this skill)."""

    relation: Relation
    to: Id | None = None
    from_: Id | None = Field(default=None, alias="from")
    confidence: Confidence
    source: Id
    note: str = ""

    @model_validator(mode="after")
    def _one_end(self) -> "EdgeSpec":
        if (self.to is None) == (self.from_ is None):
            raise ValueError("an edge names exactly one of to or from")
        return self


class Edge(Strict):
    """A directed edge: `source` -relation-> `target`. For `prerequisite_strong`, `source` is the prerequisite."""

    source: str
    target: str
    relation: Relation
    confidence: Confidence
    provenance: str  # a Source id
    note: str = ""


DimensionValues = tuple[int, int] | tuple[str, ...]  # a range's [low, high], or the set or ordered values that apply


class Skill(Strict):
    id: Id
    title: str
    strand: Id
    description: str = ""
    dimensions: dict[str, DimensionValues] = Field(default_factory=dict[str, DimensionValues])
    edges: tuple[EdgeSpec, ...] = ()


class Misconception(Strict):
    """A named error pattern (spec §3 `misconception_of`): what it looks like and how to tell it from a slip."""

    id: Id
    title: str
    skills: tuple[Id, ...] = Field(min_length=1)
    signs: str  # what a learner does
    probe: str  # an item that separates it from a slip
    source: Id


class GPC(Strict):
    """One grapheme-phoneme correspondence: the letters and the sound (IPA, UK English) they stand for."""

    # Letters, or a split digraph ("a_e" in "cake"), which only `soundwords` makes: no pack teaches one yet (Phase 5),
    # and a segment list cannot place its second letter after the next consonant.
    grapheme: str = Field(pattern=r"^([a-z]+|[aeiou]_e)$")
    phoneme: str = Field(min_length=1)
    example: str = ""  # a word that shows it: "sun"
    # More words it is heard in (0.23.0): a Sounds round says the sound in three words, since a sound on its own is
    # hard to catch and a word is where it makes sense (the owner, 2026-11-28).
    examples: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _heard_in_its_words(self) -> "GPC":
        for w in (self.example, *self.examples):
            if w and self.grapheme not in w:
                raise ValueError(f"gpc {self.key}: {w!r} is not spelt with {self.grapheme!r}")
        if self.examples and not self.example:
            raise ValueError(f"gpc {self.key}: examples without an example")
        return self

    @property
    def words(self) -> tuple[str, ...]:
        """Every word it is heard in, the first example first."""
        return tuple(dict.fromkeys(w for w in (self.example, *self.examples) if w))

    @property
    def key(self) -> str:
        return f"{self.grapheme}:{self.phoneme}"


class GPCSet(Strict):
    id: Id
    title: str
    gpcs: tuple[GPC, ...] = Field(min_length=1)


class Phonics(Strict):
    """A phonics sequence: sets taught in this order. Several may exist; a learner follows one (spec §5)."""

    id: Id
    title: str
    dialect: str = "en-GB"
    source: Id
    sets: tuple[GPCSet, ...] = Field(min_length=1)


class Alias(Strict):
    """Another name for a picture ("peanut" for the nut picture) and how it starts, so a question about first sounds
    counts every name: a picture is never a wrong answer for a sound one of its names starts with."""

    word: str
    onset: str  # a GPC segment as for Word.segments: "p", or "ch:tʃ"


class Word(Strict):
    """A word a round can use. `segments` splits the spelling into graphemes; a bare grapheme resolves through the GPC
    inventory when only one correspondence has it, otherwise it is written "th:ð". A word with no segmentation yet gives
    only its `onset`; a word whose first sound is outside the inventory gives neither and is left out of sound rounds."""

    id: Id
    word: str  # lower case, as said in a sentence: "police car"
    category: str
    picture: str = ""  # an emoji for now; none: the word cannot be shown as a picture
    plural: str = ""  # empty: word + "s"
    article: str = ""  # empty: "an" before a vowel letter, else "a"
    segments: tuple[str, ...] = ()
    onset: str = ""
    aliases: tuple[Alias, ...] = ()  # other names the picture goes by, each with its first sound
    # Words a learner could fairly take this one for (the boat and the ship), by id. Overlapping aliases are a red flag
    # (two words that go by each other's name are not told apart): the differentiator is this link and each word's own
    # definition. It is symmetric (naming it on one word is enough) and the two are never on one board.
    confusable: tuple[Id, ...] = ()
    differs: str = (
        ""  # how it differs from the words it is confusable with: required when it is (either side names the link)
    )
    colour: str = ""  # shapes only
    shape: str = ""
    # 0: a word every kind may use. 1 to 3: a later word, by the earliest of its sources (`source`), that only the kinds
    # that name a picture by ear or look and the one that hears a word and taps its first letter draw from, once a step
    # opens that level (docs/words.md); it needs a picture and says where it comes from.
    level: int = Field(default=0, ge=0, le=3)
    source: str = ""

    @model_validator(mode="after")
    def _one_way(self) -> "Word":
        if self.level and not (self.source and self.picture and (self.onset or self.segments)):
            raise ValueError(
                f"word {self.id}: a level {self.level} word needs a source, a picture and an onset or segments"
            )
        if self.segments and self.onset:
            raise ValueError(f"word {self.id}: give segments or onset, not both (the onset comes from the segments)")
        return self


class Objective(Strict):
    """One curriculum statement, read from the curriculum bundle (content/bundle.py `imported_objectives`), never written in
    a pack: the research holds the wording, the framework and the skills it maps to; Flashtap only turns the skill ids
    into its own. `stage` is the framework's own label (EYFS, KS1, Early level): a label, nothing is gated on it."""

    id: str
    framework: str
    stage: str
    area: str
    text: str
    skills: tuple[Id, ...]


class Sentence(Strict):
    """A sentence that uses a word, said before Hear and find asks for it (sentences.py checks it on every read)."""

    word: Id
    text: str


class StoryQuestion(Strict):
    """One question about a story, as the Stories screen keeps it (docs/stories.md). `kind` is `detail` (tap the answer to
    a question), `gap` (a sentence with a blank), `order` or `sequence` (the events in order, the key written `a > b > c`).
    `evidence` counts the story's sentences from 1 that show the answer."""

    id: str
    kind: Literal["detail", "gap", "order", "sequence"]
    skill: str  # the research's own label for what the question asks (detail, cause, inference, missing-word, order)
    prompt: str
    choices: tuple[str, ...]
    key: str
    evidence: tuple[int, ...] = ()


class PackStory(Strict):
    """A story kept in a pack: the text a reviewed attempt had when it was exported from the Stories screen, so a round
    built from it is a pure function of the pack's version and stays replayable (and the offline player can have it).
    Stories name no learner and no age: `band` is a pathway band (empty when not placed yet). The id is the story's id in
    the store, a slug that may hold hyphens (so it is not an `Id`)."""

    id: str
    title: str
    band: str = ""
    paragraphs: tuple[str, ...] = Field(min_length=1)
    questions: tuple[StoryQuestion, ...] = ()
    # A reading of the story's structure (strata-models' `describe-story`, held to the text by
    # `strata_python.stories.structure_checks`), as the JSON it came as: entities, events, facts, quantities, relations
    # and seeds. Empty: not read yet, so only the question rounds use the story. Kept as text because the pack is TOML
    # and the reading is a tree of lists; `content/registry.py` `check_stories` loads it as a `Story` and refuses one a
    # round cannot use.
    structure: str = ""


class PackLesson(Strict):
    """A lesson kept in a pack (docs/lessons.md): a read-aloud text of true claims, each with its source, wrong versions and new
    examples, as a `strata_python.lessons.Lesson` in its JSON form (`lesson`), so a round built from it is a pure function of the
    pack's version. `skill` is the one skill its rounds credit (the lesson's own, a skill of the packs) and `band` its level
    (L0.1...), as the lesson names them. The id is the lesson's id, a slug that may hold hyphens. Lessons name no learner."""

    id: str
    title: str
    skill: Id
    band: str = ""
    lesson: str = Field(min_length=2)


class PackRegion(Strict):
    """One region of a map: a name and a polygon, its corners 0 to 1 across and down the picture."""

    id: Id
    label: str
    points: tuple[tuple[float, float], ...] = Field(min_length=3)


class PackMap(Strict):
    """A map drawn from its regions (0.98.0, docs/maps.md): a find-it round shows the regions as one picture and the
    tap on a region is the answer, so there is no picture file to keep in step with the shapes. `skill` is the skill a
    round over it credits; `aspect` is the picture's width over its height. A schematic map, not to scale: the shapes
    say which is which, and where, not how big."""

    id: Id
    title: str
    skill: Id
    aspect: float = Field(gt=0)
    regions: tuple[PackRegion, ...] = Field(min_length=3)


def card_id(label: str) -> str:
    """A cycle card's id in a round: its name, lowercased, with underscores for spaces. Two names with one id would be two
    pieces a round cannot tell apart, so the pack check and the round builder use this one rule."""
    return label.lower().replace(" ", "_")


class PackCycle(Strict):
    """A ring of cards that follow one another (0.99.0, docs/cycles.md): the seasons, a life cycle. `items` are in order,
    the last followed by the first; a round fixes one card at the top and the learner puts the rest in order round the
    ring (strata-react's `CycleWheel`, three to twelve slots). `rotates`: any card may be the fixed one (the seasons have
    no first); otherwise the first item is (a life begins at the egg). `skill` is the skill a round over it credits."""

    id: Id
    title: str
    skill: Id
    items: tuple[str, ...] = Field(min_length=3, max_length=12)
    rotates: bool = False


class Pack(Strict):
    """One TOML file under `packs/`. Every section is optional; ids are global across all packs."""

    pack: Id
    version: int = Field(ge=1)  # raise it with every change to the pack's content, so evidence can name what it saw
    title: str
    status: Literal["draft", "reviewed"]  # draft: written from sources, not yet checked by a person who teaches it
    sources: tuple[Source, ...] = ()
    domains: tuple[Domain, ...] = ()
    strands: tuple[Strand, ...] = ()
    dimensions: tuple[Dimension, ...] = ()
    skills: tuple[Skill, ...] = ()
    misconceptions: tuple[Misconception, ...] = ()
    phonics: tuple[Phonics, ...] = ()
    words: tuple[Word, ...] = ()
    sentences: tuple[Sentence, ...] = ()
    stories: tuple[PackStory, ...] = ()
    lessons: tuple[PackLesson, ...] = ()
    maps: tuple[PackMap, ...] = ()
    cycles: tuple[PackCycle, ...] = ()
