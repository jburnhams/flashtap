"""Reading the packs and checking them as a whole: the Ontology Registry of spec §14.

`read(folder)` parses every `*.toml` file and returns the packs with any problems found on the way; `Registry` indexes
them; `check(registry)` finds what no single entry can show: an id used twice, an edge or mapping that points nowhere, a
`prerequisite_strong` or `part_of` cycle, a skill parameter outside its dimension, a word whose graphemes do not spell
it. `load()` is what the app uses: the packaged packs, read once, refused if any problem is found, so a bad pack stops
the server at start and fails `flashtap content check` in CI rather than reaching a learner.

TOML, not YAML: `tomllib` is in the standard library (no new dependency, no implicit typing such as `no` read as false),
and pydantic checks every table.
"""

import json
import re
import tomllib
from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, cast

from pydantic import ValidationError
from strata_python.stories import StoryError, structure_story

from flashtap.content.model import (
    GPC,
    Dimension,
    Domain,
    Edge,
    Misconception,
    Objective,
    Pack,
    PackCycle,
    PackLesson,
    PackMap,
    PackStory,
    Phonics,
    Relation,
    Skill,
    Source,
    Strand,
    Word,
    card_id,
)
from flashtap.english import plural_of

PACKS = Path(__file__).resolve().parent.parent / "packs"


@dataclass(frozen=True)
class Problem:
    where: str  # the pack file, or the id the problem is about
    message: str

    def __str__(self) -> str:
        return f"{self.where}: {self.message}"


class ContentError(ValueError):
    """The packs do not pass `check`: a content bug, caught before any round is built from it."""

    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems
        super().__init__(f"{len(problems)} content problem(s); first: {problems[0]}")


def read(folder: Path = PACKS) -> tuple[list[Pack], list[Problem]]:
    packs: list[Pack] = []
    problems: list[Problem] = []
    files = sorted(folder.glob("*.toml"))
    if not files:
        problems.append(Problem(str(folder), "no *.toml packs"))
    for f in files:
        try:
            packs.append(Pack.model_validate(tomllib.loads(f.read_text(encoding="utf-8"))))
        except tomllib.TOMLDecodeError as e:
            problems.append(Problem(f.name, f"not TOML: {e}"))
        except ValidationError as e:
            for err in e.errors():
                at = ".".join(str(p) for p in err["loc"])
                problems.append(Problem(f.name, f"{at}: {err['msg']}" if at else err["msg"]))
    return packs, problems


@dataclass
class Registry:
    packs: list[Pack]
    sources: dict[str, Source] = field(default_factory=dict[str, Source])
    domains: dict[str, Domain] = field(default_factory=dict[str, Domain])
    strands: dict[str, Strand] = field(default_factory=dict[str, Strand])
    dimensions: dict[str, Dimension] = field(default_factory=dict[str, Dimension])
    skills: dict[str, Skill] = field(default_factory=dict[str, Skill])
    misconceptions: dict[str, Misconception] = field(default_factory=dict[str, Misconception])
    phonics: dict[str, Phonics] = field(default_factory=dict[str, Phonics])
    words: dict[str, Word] = field(default_factory=dict[str, Word])
    # The curriculum's objectives and the titles of their frameworks come from the bundle (content/bundle.py
    # `imported_objectives`), added after the packs are read like `imported` edges: no pack states one.
    objectives: dict[str, Objective] = field(default_factory=dict[str, Objective])
    frameworks: dict[str, str] = field(default_factory=dict[str, str])
    duplicates: list[Problem] = field(default_factory=list[Problem])
    # Edges the curriculum bundle states (content/bundle.py `imported_edges`), added after the packs are read: the packs
    # keep the edges the bundle does not carry, so an edge is written in one place only.
    imported: list[Edge] = field(default_factory=list[Edge])

    def __post_init__(self) -> None:
        seen: dict[str, str] = {}  # one id space across every kind, so an id names one thing wherever it is quoted

        def add(kind: str, table: dict[str, Any], key: str, item: object, pack: str) -> None:
            if key in seen:
                self.duplicates.append(Problem(key, f"id used twice ({seen[key]}, and {kind} in {pack})"))
                return
            seen[key] = f"{kind} in {pack}"
            table[key] = item

        for p in self.packs:
            for s in p.sources:
                add("source", self.sources, s.id, s, p.pack)
            for d in p.domains:
                add("domain", self.domains, d.id, d, p.pack)
            for st in p.strands:
                add("strand", self.strands, st.id, st, p.pack)
            for dim in p.dimensions:
                add("dimension", self.dimensions, dim.id, dim, p.pack)
            for sk in p.skills:
                add("skill", self.skills, sk.id, sk, p.pack)
            for m in p.misconceptions:
                add("misconception", self.misconceptions, m.id, m, p.pack)
            for ph in p.phonics:
                add("phonics sequence", self.phonics, ph.id, ph, p.pack)
                for gs in ph.sets:
                    add("phonics set", {}, gs.id, gs, p.pack)
            for w in p.words:
                add("word", self.words, w.id, w, p.pack)
            for cy in p.cycles:
                add("cycle", {}, cy.id, cy, p.pack)
            for mp in p.maps:
                add("map", {}, mp.id, mp, p.pack)  # a map shares the one id space; its regions' ids are its own

    @property
    def sentences(self) -> dict[str, tuple[str, ...]]:
        """Word id -> the sentences that use it, from every pack's `sentences` (checked by `_sentences`)."""
        out: dict[str, list[str]] = defaultdict(list)
        for p in self.packs:
            for x in p.sentences:
                out[x.word].append(x.text)
        return {k: tuple(v) for k, v in out.items()}

    @property
    def cycles(self) -> dict[str, PackCycle]:
        """Cycle id -> the cycle, from every pack's `cycles` (checked by `check_cycles`; the first of a repeated id wins)."""
        out: dict[str, PackCycle] = {}
        for p in self.packs:
            for x in p.cycles:
                out.setdefault(x.id, x)
        return out

    @property
    def maps(self) -> dict[str, PackMap]:
        """Map id -> the map, from every pack's `maps` (checked by `check_maps`; the first of a repeated id wins)."""
        out: dict[str, PackMap] = {}
        for p in self.packs:
            for x in p.maps:
                out.setdefault(x.id, x)
        return out

    @property
    def stories(self) -> dict[str, PackStory]:
        """Story id -> the story, from every pack's `stories` (checked by `check_stories`; the first of a repeated id wins)."""
        out: dict[str, PackStory] = {}
        for p in self.packs:
            for x in p.stories:
                out.setdefault(x.id, x)
        return out

    @property
    def lessons(self) -> dict[str, PackLesson]:
        """Lesson id -> the lesson, from every pack's `lessons` (checked by `check_lessons`; the first of a repeated id wins)."""
        out: dict[str, PackLesson] = {}
        for p in self.packs:
            for x in p.lessons:
                out.setdefault(x.id, x)
        return out

    @property
    def edges(self) -> list[Edge]:
        """Every skill edge: the packs' and the bundle's."""
        return self.pack_edges + self.imported

    @property
    def pack_edges(self) -> list[Edge]:
        """The edges written on the packs' skills, turned so `source` -relation-> `target` whichever end it was on."""
        out: list[Edge] = []
        for sk in self.skills.values():
            for e in sk.edges:
                src, tgt = (sk.id, e.to) if e.to is not None else (e.from_ or "", sk.id)
                out.append(
                    Edge(
                        source=src,
                        target=tgt,
                        relation=e.relation,
                        confidence=e.confidence,
                        provenance=e.source,
                        note=e.note,
                    )
                )
        return out

    def gpcs(self) -> list[GPC]:
        """The GPC inventory: every correspondence in any sequence, once each."""
        seen: dict[str, GPC] = {}
        for ph in self.phonics.values():
            for gs in ph.sets:
                for g in gs.gpcs:
                    seen.setdefault(g.key, g)
        return list(seen.values())

    def resolve(self, segment: str) -> GPC | None:
        """A word segment ("s", or "th:ð" where a grapheme has two sounds) as one GPC; None if unknown or ambiguous."""
        grapheme, _, phoneme = segment.partition(":")
        found = [g for g in self.gpcs() if g.grapheme == grapheme and (not phoneme or g.phoneme == phoneme)]
        return found[0] if len(found) == 1 else None

    def word_gpcs(self, w: Word) -> list[GPC]:
        """The word's GPCs in order: all of them when it is segmented, its first only when it gives an onset."""
        parts = w.segments or ((w.onset,) if w.onset else ())
        return [g for g in (self.resolve(s) for s in parts) if g is not None]

    def onset(self, w: Word) -> GPC | None:
        gs = self.word_gpcs(w)
        return gs[0] if gs else None

    def confusable_ids(self, w: Word) -> tuple[str, ...]:
        """The ids of the words confusable with `w`, named on either side."""
        mine = set(w.confusable)
        mine |= {o.id for o in self.words.values() if w.id in o.confusable}
        return tuple(sorted(mine - {w.id}))

    def alias_onsets(self, w: Word) -> tuple[GPC, ...]:
        """The first GPC of each alias of the word."""
        return tuple(g for g in (self.resolve(a.onset) for a in w.aliases) if g is not None)

    def decodable_after(self, w: Word, sequence: str) -> str | None:
        """The first set of `sequence` after which every GPC in the segmented word has been taught, or None."""
        if not w.segments:
            return None
        taught: set[str] = set()
        needed = {g.key for g in self.word_gpcs(w)}
        if len(needed) == 0:
            return None
        for gs in self.phonics[sequence].sets:
            taught |= {g.key for g in gs.gpcs}
            if needed <= taught:
                return gs.id
        return None

    def stages_of(self, skill: str) -> list[str]:
        """The curriculum stage labels whose objectives map to `skill`. Labels only: nothing is gated on them."""
        return sorted({o.stage for o in self.objectives.values() if skill in o.skills})


def check(r: Registry) -> list[Problem]:
    problems = list(r.duplicates)

    def need(where: str, what: str, key: str, table: Mapping[str, object]) -> None:
        if key not in table:
            problems.append(Problem(where, f"{what} {key!r} does not exist"))

    for st in r.strands.values():
        need(st.id, "domain", st.domain, r.domains)
    for sk in r.skills.values():
        need(sk.id, "strand", sk.strand, r.strands)
        for dim_id, values in sk.dimensions.items():
            dim = r.dimensions.get(dim_id)
            if dim is None:
                problems.append(Problem(sk.id, f"dimension {dim_id!r} does not exist"))
                continue
            problems.extend(Problem(sk.id, m) for m in _dimension_values(dim, values))
    for e in r.edges:
        where = e.source if e.source in r.skills else e.target  # the end that exists: the skill it was written on
        for end in (e.source, e.target):
            need(where, "edge end", end, r.skills)
        need(where, "source", e.provenance, r.sources)
        if e.source == e.target:
            problems.append(Problem(where, f"{e.relation} edge to itself"))
    seen_edges: set[tuple[str, str, Relation]] = set()
    for e in r.edges:
        k = (e.source, e.target, e.relation)
        if k in seen_edges:
            problems.append(Problem(e.target, f"{e.relation} from {e.source} written twice"))
        seen_edges.add(k)
    for rel in (Relation.PREREQUISITE_STRONG, Relation.PART_OF):
        cycle = _cycle([(e.source, e.target) for e in r.edges if e.relation is rel])
        if cycle:
            problems.append(Problem(cycle[0], f"{rel} cycle: {' -> '.join(cycle)}"))
    for m in r.misconceptions.values():
        need(m.id, "source", m.source, r.sources)
        for s in m.skills:
            need(m.id, "skill", s, r.skills)
    for ph in r.phonics.values():
        need(ph.id, "source", ph.source, r.sources)
        keys = [g.key for gs in ph.sets for g in gs.gpcs]
        problems.extend(Problem(ph.id, f"{k} taught twice") for k in sorted({k for k in keys if keys.count(k) > 1}))
    problems.extend(_words(r))
    problems.extend(_sentences(r))
    problems.extend(check_stories(r))
    problems.extend(check_lessons(r))
    problems.extend(check_maps(r))
    problems.extend(check_cycles(r))
    for o in r.objectives.values():
        if o.framework not in r.frameworks:
            problems.append(Problem(o.id, f"framework {o.framework!r} has no title in ids.toml [frameworks]"))
        for s in o.skills:
            need(o.id, "skill", s, r.skills)
    return problems


def _dimension_values(dim: Dimension, values: tuple[int, int] | tuple[str, ...]) -> list[str]:
    if dim.kind == "range":
        if len(values) != 2:
            return [f"{dim.id} is a range: give [low, high]"]
        lo, hi = values
        if not isinstance(lo, int) or not isinstance(hi, int):
            return [f"{dim.id} is a range: give [low, high]"]
        low, high = dim.low or 0, dim.high or 0  # Dimension's validator: a range has both
        if not low <= lo <= hi <= high:
            return [f"{dim.id} [{lo}, {hi}] is outside {low} to {high} or reversed"]
        return []
    bad = [str(v) for v in values if v not in dim.values]
    if bad or not values:
        return [f"{dim.id}: {', '.join(bad) or 'no values'} (allowed: {', '.join(dim.values)})"]
    return []


def _words(r: Registry) -> list[Problem]:
    problems: list[Problem] = []
    pictures: dict[str, str] = {}
    labels = {w.word: w.id for w in r.words.values()}
    for w in r.words.values():
        for c in w.confusable:
            if c not in r.words:
                problems.append(Problem(w.id, f"confusable {c!r} is not a word"))
            elif c == w.id:
                problems.append(Problem(w.id, "a word is not confusable with itself"))
        if r.confusable_ids(w) and not w.differs:
            problems.append(
                Problem(
                    w.id,
                    f"is confusable with {', '.join(r.confusable_ids(w))} but does not say how it `differs` "
                    "(two words kept apart need a differentiator; words that are interchangeable are one word and an alias)",
                )
            )
        for a in w.aliases:
            if a.word in labels and labels[a.word] != w.id:
                problems.append(
                    Problem(
                        w.id,
                        f"alias {a.word!r} is also the word {labels[a.word]!r}: overlapping names are not told apart; "
                        "make the two `confusable` instead",
                    )
                )
            if r.resolve(a.onset) is None:
                problems.append(Problem(w.id, f"alias {a.word!r}: {a.onset!r} is not one GPC in the inventory"))
            elif not _spelling(a.word).startswith(a.onset.partition(":")[0]):
                problems.append(Problem(w.id, f"alias {a.word!r} does not start with {a.onset!r}"))
        if w.picture:
            if w.picture in pictures:
                problems.append(Problem(w.id, f"picture {w.picture} is also {pictures[w.picture]}"))
            pictures[w.picture] = w.id
        for s in w.segments or ((w.onset,) if w.onset else ()):
            if r.resolve(s) is None:
                problems.append(
                    Problem(w.id, f"segment {s!r} is not one GPC in the inventory (write it as grapheme:phoneme)")
                )
        if w.segments:
            spelt = "".join(s.partition(":")[0] for s in w.segments)
            if spelt != _spelling(w.word):
                problems.append(Problem(w.id, f"segments spell {spelt!r}, not {w.word!r}"))
        elif w.onset and not _spelling(w.word).startswith(w.onset.partition(":")[0]):
            problems.append(Problem(w.id, f"onset {w.onset!r} is not how {w.word!r} starts"))
    return problems


def _sentences(r: Registry) -> list[Problem]:
    from flashtap import snapshots
    from flashtap.sentences import check

    replaced: set[str] = set()
    if r.words:
        words_by_id = {w.id: (w.word, plural_of(w.word, w.plural)) for w in r.words.values()}
    else:
        words_by_id = {
            snapshots.legacy_word_id(w): (w.word, plural_of(w.word, w.plural))
            for w in snapshots.load_picture_words()
            # A word shown otherwise than it is packaged (British for American) has no sentences of its own yet.
            if w.word == snapshots.packaged_words().get(w.id)
        }
        replaced = {
            snapshots.legacy_word_id(w)
            for w in snapshots.load_picture_words()
            if w.id in snapshots.packaged_words() and w.word != snapshots.packaged_words()[w.id]
        }
    everything = {x for word, plural in words_by_id.values() for x in (word, plural)}
    problems: list[Problem] = []
    for wid, texts in r.sentences.items():
        entry = words_by_id.get(wid)
        if wid in replaced:
            continue
        if entry is None:
            problems.append(Problem(wid, "a sentence for a word that is not in the packs"))
            continue
        word, plural = entry
        for t in texts:
            why = check(word, plural, t, everything)
            if why is not None:
                problems.append(Problem(wid, f"sentence {t!r}: {why}"))
    return problems


def _structure_problems(s: PackStory, skills: Collection[str]) -> list[Problem]:
    """A story's reading must be JSON that loads as a `Story` over its text, or a hand edit breaks the rounds built from it."""
    try:
        reading = json.loads(s.structure)
    except ValueError as e:
        return [Problem(s.id, f"structure is not JSON: {e}")]
    if not isinstance(reading, dict):
        return [Problem(s.id, "structure must be a JSON object")]
    try:
        story = structure_story(
            {"title": s.title, "paragraphs": list(s.paragraphs)}, cast("dict[str, Any]", reading), id=s.id
        )
    except StoryError as e:
        return [Problem(s.id, f"structure does not fit the story: {e}")]
    # A hook names the skills a story can practise in another subject (`hook_skills`): one that is not a skill of the
    # packs would credit nothing, so a typo must stop the pack rather than quietly drop the story from a subject.
    return [
        Problem(s.id, f"hook {h.id} names {k!r}, which is not a skill of the packs")
        for h in story.hooks
        for k in h.skills
        if k not in skills
    ]


def _area(points: Sequence[tuple[float, float]]) -> float:
    """A polygon's area by the shoelace sum (zero for a line, however long)."""
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]], strict=True))) / 2


def check_cycles(r: Registry) -> list[Problem]:
    """A cycle a round can use: its skill is a skill and no two cards share a name (a card is told apart by its name, and
    a held-out round asks which follows which, so a repeated name would have two answers)."""
    problems: list[Problem] = []
    for p in r.packs:
        for c in p.cycles:
            if c.skill not in r.skills:
                problems.append(Problem(c.id, f"skill {c.skill!r} does not exist"))
            names = [card_id(i) for i in c.items]
            problems.extend(
                Problem(c.id, f"card {v!r} used twice") for v in sorted({v for v in names if names.count(v) > 1})
            )
    return problems


def check_maps(r: Registry) -> list[Problem]:
    """A map a round can use: its skill is a skill, every region is a real polygon inside the picture, and no two regions
    share an id or a name (a find-it round names one and the others must be told apart by name)."""
    problems: list[Problem] = []
    seen: set[str] = set()
    for p in r.packs:
        for m in p.maps:
            if m.id in seen:
                problems.append(Problem(m.id, "map id used twice"))
            seen.add(m.id)
            if m.skill not in r.skills:
                problems.append(Problem(m.id, f"skill {m.skill!r} does not exist"))
            for key, values in (("id", [g.id for g in m.regions]), ("label", [g.label.lower() for g in m.regions])):
                problems.extend(
                    Problem(m.id, f"region {key} {v!r} used twice")
                    for v in sorted({v for v in values if values.count(v) > 1})
                )
            for g in m.regions:
                where = f"{m.id} {g.id}"
                if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in g.points):
                    problems.append(Problem(where, "a corner is outside the picture (0 to 1 across and down)"))
                if _area(g.points) < 0.003:
                    problems.append(Problem(where, "a region this small cannot be tapped"))
    return problems


def check_lessons(r: Registry) -> list[Problem]:
    """A lesson must load as a `strata_python.lessons.Lesson`, pass the library's own checks (`problems`: wording, sources, a
    wrong version for every claim) and be tested well enough (`coverage`: two round kinds, one on a new example), and credit a
    skill of the packs; a hand edit of the pack must not break a round."""
    from strata_python import lessons as sl
    from strata_python import readaloud

    from flashtap.content import bundle  # here, not at the top: bundle.py imports this module

    problems: list[Problem] = []
    seen: set[str] = set()
    for p in r.packs:
        for x in p.lessons:
            if x.id in seen:
                problems.append(Problem(x.id, "lesson id used twice"))
            seen.add(x.id)
            if x.skill not in r.skills:
                problems.append(Problem(x.id, f"skill {x.skill!r} is not a skill of the packs"))
            try:
                lesson = readaloud.decode(sl.Lesson, json.loads(x.lesson), "lesson")
            except (ValueError, readaloud.ReadAloudError) as e:
                problems.append(Problem(x.id, f"the lesson cannot be read: {e}"))
                continue
            if lesson.id != x.id or bundle.load_ids().skills.get(lesson.skill, lesson.skill) != x.skill:
                problems.append(Problem(x.id, "the lesson's own id and skill must be the pack entry's"))
            problems.extend(Problem(x.id, m) for m in sl.problems(lesson))
            problems.extend(Problem(x.id, f"claim {c.claim}: {c.problem}") for c in sl.coverage(lesson) if c.problem)
    return problems


def check_stories(r: Registry) -> list[Problem]:
    """A story's questions must be answerable from what the pack says: a key among the choices, no choice twice, the
    events of a sequence all offered, evidence that points at a sentence. Text is checked by the Stories screen's own
    scores before export; this only keeps a hand edit of the pack from breaking a round."""
    problems: list[Problem] = []
    seen: set[str] = set()
    for p in r.packs:
        for s in p.stories:
            if s.id in seen:
                problems.append(Problem(s.id, "story id used twice"))
            seen.add(s.id)
            if s.structure:
                problems.extend(_structure_problems(s, r.skills))
            sentences = sum(len(re.findall(r"[.!?]+[\"'”’)]*(?:\s|$)", para)) or 1 for para in s.paragraphs)
            ids: set[str] = set()
            for q in s.questions:
                where = f"{s.id} {q.id}"
                if q.id in ids:
                    problems.append(Problem(where, "question id used twice"))
                ids.add(q.id)
                if len(set(q.choices)) != len(q.choices) or len(q.choices) < 2:
                    problems.append(Problem(where, "needs two or more different choices"))
                keys = [k.strip() for k in q.key.split(">")] if q.kind == "sequence" else [q.key]
                problems.extend(
                    Problem(where, f"key {k!r} is not one of the choices") for k in keys if k not in q.choices
                )
                if q.kind == "sequence" and sorted(keys) != sorted(q.choices):
                    problems.append(Problem(where, "a sequence's key must put every choice in order"))
                problems.extend(
                    Problem(where, f"evidence {e} is not a sentence of the story")
                    for e in q.evidence
                    if not 1 <= e <= sentences
                )
    return problems


def _spelling(word: str) -> str:
    return word.replace(" ", "")


def _cycle(edges: list[tuple[str, str]]) -> list[str]:
    """One cycle in the directed graph, as a path that returns to its start; [] when there is none."""
    out: dict[str, list[str]] = defaultdict(list)
    for a, b in edges:
        out[a].append(b)
    state: dict[str, int] = {}  # 1: on the current path, 2: finished
    path: list[str] = []

    def visit(n: str) -> list[str]:
        state[n] = 1
        path.append(n)
        for m in out[n]:
            if state.get(m) == 1:
                return [*path[path.index(m) :], m]
            if m not in state:
                found = visit(m)
                if found:
                    return found
        state[n] = 2
        path.pop()
        return []

    for n in sorted(out):
        if n not in state:
            found = visit(n)
            if found:
                return found
    return []


def build(
    folder: Path = PACKS,
    edges: Callable[[Registry], list[Edge]] | None = None,
    objectives: Callable[[Registry], tuple[dict[str, str], list[Objective]]] | None = None,
) -> tuple[Registry, list[Problem]]:
    """Read and check `folder`'s packs; `edges` and `objectives` (the bundle's, once the skills are known) add what they do not hold."""
    packs, problems = read(folder)
    r = Registry(packs)
    if edges is not None:
        r.imported = edges(r)
    if objectives is not None:
        r.frameworks, found = objectives(r)
        r.objectives = {o.id: o for o in found}
    return r, problems + check(r)


@cache
def load(folder: Path = PACKS) -> Registry:
    """The packs in `folder` (the packaged ones by default), checked. Raises ContentError on any problem; read once."""
    from flashtap.content import bundle  # here, not at the top: bundle.py imports this module

    b = bundle.load() if folder == PACKS else None
    r, problems = build(
        folder,
        (lambda r: bundle.imported_edges(r, b)) if b else None,
        (lambda r: bundle.imported_objectives(r, b)) if b else None,
    )
    if problems:
        raise ContentError(problems)
    return r
