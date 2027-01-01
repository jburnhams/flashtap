"""Native overlay-backed template generators and builders for stories and spoken lessons.

Replaces `kinds/story_rounds.py`, `kinds/story_structure.py`, and `kinds/lesson_rounds.py` with two reusable
`strata_python.templates` generators:
- `flashtap.story_overlay@1`: 22 reusable story `RoundTemplate`s (`story_answer`, `story_heard`, and 20 structure kinds)
  reading `TemplateOverlay` (`overlay_kind="story"`) records and pinned peer pools.
- `flashtap.lesson_overlay@1`: 4 reusable spoken-lesson `RoundTemplate`s (`lesson_detail`, `lesson_truefalse`,
  `lesson_gap`, `lesson_new`) with `dynamic_skills=True`, collapsing the 56 skill-cloned lesson modes onto
  `(template_id, target_skill)`.

Native `BuiltRound` outputs keep `BuiltOption.picture`, `BuiltPiece.picture`, and `BuiltPlace.picture` as `None` for
text-only phrases (never leaking phrases into `picture`), with `read_aloud=False` and `say_on_hover=True`. Legacy
`Body` replay helpers (`build_story_body`, `build_lesson_body`) keep `rounds.py` and `utility@1..61` replay intact.
"""

from __future__ import annotations

import dataclasses
import random
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Generator as PyGenerator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python import lessons as sl
from strata_python.exercises import Verdict
from strata_python.stories import Story
from strata_python.stories.model import Event
from strata_python.stories.rounds import (
    CannotBuild,
    Card,
    Item,
    _sum_pair,  # pyright: ignore[reportPrivateUsage]
    cause_item,
    change_item,
    clue_item,
    compare_item,
    count_item,
    difference_item,
    first_item,
    fix_item,
    gap_item,
    order_item,
    ordinal_item,
    problem_fix_item,
    route_item,
    scene_item,
    sum_item,
)
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    VerificationContext,
    Wording,
)
from strata_python.templates.overlay import OverlayBinding, TemplateOverlay

from flashtap import lessonmodes, pictures, storypictures
from flashtap.kinds import Body
from flashtap.learners.store import arranged_right
from flashtap.mechanics import Mechanic, Mode, Option, Piece, Place, Round
from flashtap.templates.overlays import (
    OVERLAY_SOURCE_LESSON,
    OVERLAY_SOURCE_STORY,
    load_db_overlays,
    normalize_overlay_id,
    overlay_to_lesson,
    overlay_to_story,
    pack_id_of,
)
from flashtap.templates.registry import picture_or_none

StoryRoundKind = Literal[
    "answer",
    "heard",
    "first",
    "who",
    "truefalse",
    "gap",
    "fix",
    "clue",
    "ordinal",
    "sum",
    "difference",
    "feelings",
    "notin",
    "next",
    "problem_fix",
    "change",
    "count",
    "compare",
    "order",
    "route",
    "cause",
    "scene",
]
LessonRoundKind = Literal["detail", "truefalse", "gap", "new"]

MOST_STORY = 3
MOST_LESSON = 3
PICK_MOST = 4
ORDINALS: tuple[str, ...] = ("first", "second", "third", "fourth", "fifth")
TRIES = 40
SPEAKER_ICON = "speaker-high-volume"
# A tile that tells an event is read by a learner who was asked to listen: past this many words it is a reading round.
TILE_WORDS = 6
# The most events a put-in-order board holds: five labels ran into each other on the board (round review, 24 December).
MOST_IN_ORDER = 4
# The fewest stories the easiest step keeps when it takes the shortest: fewer and a learner meets the same one again.
FEWEST_SHORT = 6
# Kinds whose answer is a number the story's picture shows, so the picture is never drawn for them.
COUNTED_KINDS = frozenset({"count", "sum", "difference", "compare"})
# Kinds that never show the story's picture: it shows the number a counting kind asks for, and one moment of a story
# whose question is how a thing changed, which is as likely the start as the end (the round review, 1 January).
UNPICTURED = COUNTED_KINDS | {"change"}
# The first step of a kind that is arranged, not tapped: how far above it a step is says how long a story it may tell.
FIRST_STEP: Mapping[str, int] = {"order": 3, "route": 3}
# The most places a route lays out (every ordinal): its labels are a word or two, so five fit where five events did not.
MOST_ON_ROUTE = 5
# A step's place on a story kind's ladder (the generator's `top`), as (sentences told at most, how long a story it may
# be drawn from, whether the story's picture is shown). The rounds before a story round say one or two sentences, so
# the first places tell only the part of a story the question rests on, and a whole story comes third (the owner,
# 1 January: five sentences at once is too much to start on).
PLACES: tuple[tuple[int | None, int, bool], ...] = (
    (2, 2, True),  # one or two sentences of any story
    (4, 2, True),  # up to four
    (None, 0, True),  # a whole story, one of the shortest third
    (None, 1, False),  # one of the shortest two thirds, and no picture to hold it by
    (None, 2, False),  # any story
)
WHOLE = 2  # the first place that tells a whole story
LAST = len(PLACES) - 1
# A part of a story that opens on one of these has lost who or what it is about.
LOOSE_OPENINGS = frozenset(
    {"he", "she", "they", "it", "then", "so", "but", "and", "her", "his", "their", "its", "him", "them"}
)

# Words a child of four to seven knows for a feeling, grouped so distractors never come from the target's family.
FEELING_FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"happy", "glad", "pleased", "proud", "excited", "cheerful", "joyful", "delighted"}),
    frozenset({"sad", "unhappy", "upset", "lonely", "disappointed", "miserable"}),
    frozenset({"cross", "angry", "grumpy", "mad", "furious"}),
    frozenset({"scared", "afraid", "frightened", "worried", "nervous", "anxious"}),
    frozenset({"tired", "sleepy"}),
    frozenset({"surprised", "amazed"}),
)
FEELING_WRONG: tuple[str, ...] = ("happy", "sad", "cross", "scared", "tired", "surprised")

LESSON_TEMPLATE_IDS: tuple[str, ...] = ("lesson_detail", "lesson_truefalse", "lesson_gap", "lesson_new")
LESSON_LISTEN: Mapping[LessonRoundKind, str] = {
    "detail": "tap what it said",
    "truefalse": "tap true or false",
    "gap": "tap the missing word",
    "new": "tap what the example shows",
}
_STORY_POOL_VAR: ContextVar[_StoryPoolCache | None] = ContextVar("flashtap_story_overlay_pool", default=None)
_LESSON_POOL_VAR: ContextVar[_LessonPoolCache | None] = ContextVar("flashtap_lesson_overlay_pool", default=None)


class _StoryPoolCache:
    """Pre-decoded story overlay pool so generation, peer-pool checks, and sweeps decode each story once."""

    def __init__(self, overlays: Sequence[TemplateOverlay]) -> None:
        self.overlays: tuple[TemplateOverlay, ...] = tuple(overlays)
        self.ordered: tuple[TemplateOverlay, ...] = tuple(sorted(self.overlays, key=pack_id_of))
        self.decoded: dict[str, Story] = {ov.id: overlay_to_story(ov) for ov in self.overlays}
        self.all_stories: tuple[Story, ...] = tuple(self.decoded[ov.id] for ov in self.overlays)
        self.sentences: dict[str, tuple[str, ...]] = {
            ov.id: tuple(_story_sentences(self.decoded[ov.id])) for ov in self.ordered
        }
        self._questions: tuple[tuple[TemplateOverlay, Any], ...] | None = None
        self._pools: dict[str, tuple[tuple[TemplateOverlay, Story], ...]] = {}

    def questions(self) -> tuple[tuple[TemplateOverlay, Any], ...]:
        if self._questions is None:
            out: list[tuple[TemplateOverlay, Any]] = []
            for ov in self.ordered:
                for q in self.decoded[ov.id].questions:
                    if q.kind == "detail":
                        out.append((ov, q))
            self._questions = tuple(sorted(out, key=lambda pair: (pack_id_of(pair[0]), pair[1].id)))
        return self._questions

    def pool(self, kind: str, *, overlay_id: str | None = None) -> tuple[tuple[TemplateOverlay, Story], ...]:
        if kind not in self._pools:
            req = set(_STORY_AFFORDANCES[cast("StoryRoundKind", kind)])
            pairs: list[tuple[TemplateOverlay, Story]] = []
            for ov, story in zip(self.overlays, self.all_stories, strict=True):
                if ov.overlay_kind != "story" or not req <= set(ov.affordances):
                    continue
                try:
                    _derive_story_item(kind, story, random.Random(0), 4, self.all_stories)
                except CannotBuild:
                    continue
                pairs.append((ov, story))
            self._pools[kind] = tuple(pairs)
        cached = self._pools[kind]
        if overlay_id is None:
            return cached
        tid = normalize_overlay_id(overlay_id)
        return tuple(pair for pair in cached if pair[0].id == tid)


class _LessonPoolCache:
    """Pre-decoded spoken-lesson overlay pool so generation and sweeps decode each lesson once."""

    def __init__(self, overlays: Sequence[TemplateOverlay]) -> None:
        self.overlays: tuple[TemplateOverlay, ...] = tuple(overlays)
        self.decoded: dict[str, sl.Lesson] = {
            ov.id: overlay_to_lesson(ov) for ov in self.overlays if ov.overlay_kind == "spoken_lesson"
        }
        self._pools: dict[str, tuple[tuple[TemplateOverlay, sl.Lesson], ...]] = {}

    def pool(
        self,
        kind: LessonRoundKind,
        *,
        skill: str | None = None,
        overlay_id: str | None = None,
    ) -> tuple[tuple[TemplateOverlay, sl.Lesson], ...]:
        aff = "transfer" if kind == "new" else kind
        if kind not in self._pools:
            out: list[tuple[TemplateOverlay, sl.Lesson]] = []
            for ov in self.overlays:
                if ov.overlay_kind != "spoken_lesson" or aff not in ov.affordances:
                    continue
                lesson = self.decoded[ov.id]
                try:
                    _derive_lesson_item(kind, lesson, random.Random(0))
                except CannotBuild:
                    continue
                out.append((ov, lesson))
            self._pools[kind] = tuple(out)
        cached = self._pools[kind]
        if skill is None and overlay_id is None:
            return cached
        tid = normalize_overlay_id(overlay_id) if overlay_id is not None else None
        return tuple(
            pair
            for pair in cached
            if (tid is None or pair[0].id == tid) and (skill is None or _lesson_skill_match(pair[0], skill))
        )


_OverlayCacheKey = tuple[str, tuple[tuple[str, str, int | None, int], ...]]
_default_story_cache: tuple[_OverlayCacheKey, _StoryPoolCache] | None = None
_default_lesson_cache: tuple[_OverlayCacheKey, _LessonPoolCache] | None = None


def _overlay_cache_key(overlay_kind: str) -> tuple[str, tuple[tuple[str, str, int | None, int], ...]] | None:
    from strata_python.templates.store import OverlayStore

    from flashtap.learners import models
    from flashtap.templates import native_body

    eng = native_body.active_db_engine()
    if eng is None:
        return None
    try:
        rows = OverlayStore(eng, models.OVERLAYS).list_overlays(overlay_kind=cast("Any", overlay_kind))
    except Exception:
        return None
    return (
        str(eng.url),
        tuple((r.id, r.status, r.live_version, r.latest_version) for r in sorted(rows, key=lambda r: r.id)),
    )


def _active_story_cache(override: Sequence[TemplateOverlay] | None = None) -> _StoryPoolCache:
    global _default_story_cache
    if override is not None:
        return _StoryPoolCache(override)
    scoped = _STORY_POOL_VAR.get()
    if scoped is not None:
        return scoped
    from flashtap.templates import native_body

    key = _overlay_cache_key("story")
    if key is None or not key[1]:
        return _StoryPoolCache(())
    if _default_story_cache is not None and _default_story_cache[0] == key:
        return _default_story_cache[1]
    eng = native_body.active_db_engine()
    loaded = load_db_overlays(eng, overlay_kind="story") if eng is not None else ()
    built = _StoryPoolCache(loaded)
    _default_story_cache = (key, built)
    return built


def _active_lesson_cache(override: Sequence[TemplateOverlay] | None = None) -> _LessonPoolCache:
    global _default_lesson_cache
    if override is not None:
        return _LessonPoolCache(override)
    scoped = _LESSON_POOL_VAR.get()
    if scoped is not None:
        return scoped
    from flashtap.templates import native_body

    key = _overlay_cache_key("spoken_lesson")
    if key is None or not key[1]:
        return _LessonPoolCache(())
    if _default_lesson_cache is not None and _default_lesson_cache[0] == key:
        return _default_lesson_cache[1]
    eng = native_body.active_db_engine()
    loaded = load_db_overlays(eng, overlay_kind="spoken_lesson") if eng is not None else ()
    built = _LessonPoolCache(loaded)
    _default_lesson_cache = (key, built)
    return built


def clear_overlay_caches() -> None:
    """Drop cached DB overlay pools (called on DB URL change or in tests)."""
    global _default_story_cache, _default_lesson_cache
    _default_story_cache = None
    _default_lesson_cache = None


@contextmanager
def use_overlay_pool(
    *,
    stories: Sequence[TemplateOverlay] | None = None,
    lessons: Sequence[TemplateOverlay] | None = None,
) -> PyGenerator[None]:
    """Scope pinned story/lesson overlay pools for deterministic generation, verification, and replay."""
    tok_s = _STORY_POOL_VAR.set(_StoryPoolCache(stories) if stories is not None else None)
    tok_l = _LESSON_POOL_VAR.set(_LessonPoolCache(lessons) if lessons is not None else None)
    try:
        yield
    finally:
        _STORY_POOL_VAR.reset(tok_s)
        _LESSON_POOL_VAR.reset(tok_l)


def _active_lesson_overlays(override: Sequence[TemplateOverlay] | None = None) -> tuple[TemplateOverlay, ...]:
    return _active_lesson_cache(override).overlays


def _response_option(response: Mapping[str, Any]) -> str | None:
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _said_text(overlay: TemplateOverlay) -> str:
    raw = overlay.extensions.get("paragraphs")
    if isinstance(raw, list) and raw:
        return " ".join(str(p) for p in cast("list[Any]", raw))
    return " ".join(s.text for s in overlay.sentences)


def _story_sentences(story: Story) -> list[str]:
    """Split story text into spoken sentences of >= 3 words, matching legacy `story_rounds._sentences`."""
    paragraphs: dict[str, list[str]] = {}
    for sent in story.sentences:
        paragraphs.setdefault(sent.paragraph, []).append(sent.text)
    out: list[str] = []
    for texts in paragraphs.values():
        joined = " ".join(texts).strip()
        for part in re.split(r"(?<=[.!?\"\u201d])\s+", joined):
            if len(part.split()) >= 3:
                out.append(part)
    return out


def _words(text: str) -> set[str]:
    return {w.strip(".,!?;:\"'()").lower() for w in text.split()}


def _order(story: Story, rng: random.Random, n: int) -> Item:
    return order_item(story, n=n, seed=rng.randrange(1 << 30))


def _first(story: Story, rng: random.Random, n: int) -> Item:
    return first_item(story, seed=rng.randrange(1 << 30))


def _route(story: Story, rng: random.Random, n: int) -> Item:
    item = route_item(story, seed=rng.randrange(1 << 30))
    if len(item.key) > len(ORDINALS):
        raise CannotBuild(f"{len(item.key)} places are more than the board has ordinals for")
    return item


def _scene(story: Story, rng: random.Random, n: int) -> Item:
    count = Counter(r.a for r in story.relations if r.kind in ("position", "contains"))
    once = tuple(r for r in story.relations if r.kind not in ("position", "contains") or count[r.a] == 1)
    return scene_item(dataclasses.replace(story, relations=once))


def _count(story: Story, rng: random.Random, n: int) -> Item:
    return count_item(story, seed=rng.randrange(1 << 30))


def _compare(story: Story, rng: random.Random, n: int) -> Item:
    """A story that counts one of the two things twice ("Nell has two socks... now they both have five") has no one
    answer to "which are there more of", so only things counted once are compared."""
    item = compare_item(story)
    counted = Counter(q.entity for q in story.quantities if q.kind == "count")
    if any(counted[c.id] != 1 for c in item.cards):
        raise CannotBuild("one of the two things is counted more than once, so which there are more of changes")
    # Three buns, then "a bun fell" and "the ant ate the bun": the count the story gave is no longer how many there
    # are, and the key still said buns (the round review, 1 January). A thing the story goes on to lose or gain is
    # not compared.
    order = [s.id for s in story.sentences]
    for q in story.quantities:
        if q.kind != "count" or q.entity not in {c.id for c in item.cards} or q.sentence not in order:
            continue
        name = next((e.name for e in story.entities if e.id == q.entity), q.entity)
        thing = _stems(re.split(r"[\s-]+", name.strip())[-1])
        for later in story.sentences[order.index(q.sentence) + 1 :]:
            said = set(re.findall(r"[a-z']+", later.text.lower()))
            stems = set[str]().union(*(_stems(w) for w in said))
            if thing & stems and COUNT_CHANGES & stems:
                raise CannotBuild("the story goes on to change how many of one of the two things there are")
    return item


# Words that, said of a counted thing later in the story, mean its number is no longer the one that was told.
COUNT_CHANGES = frozenset(
    [
        "ate",
        "eat",
        "eaten",
        "fell",
        "fall",
        "lost",
        "lose",
        "gave",
        "give",
        "took",
        "take",
        "broke",
        "break",
        "popped",
        "pop",
        "burst",
        "gone",
        "left",
        "more",
        "another",
        "found",
        "find",
        "bought",
        "buy",
        "picked",
        "pick",
        "dropped",
        "drop",
        "flew",
        "fly",
        "ran",
        "away",
        "hid",
        "hide",
        "added",
        "add",
        "one",
        "only",
        "last",
        "melt",
        "melted",
        "sold",
        "sell",
        "spilled",
        "spill",
        "cracked",
        "crack",
    ]
)


def _stems(word: str) -> frozenset[str]:
    """Every word this one may be the plural of, and itself: "shoes" gives shoes, shoe and sho.

    A set, because no one rule takes a plural off: "foxes" loses "es" and "shoes" only "s", so two words are the
    same thing when their sets share a word. It errs towards a match, which only costs a story its round.
    """
    word = word.lower()
    found = {word}
    for end, keep in (("ies", "y"), ("es", ""), ("s", "")):
        if word.endswith(end) and len(word) > len(end) + 1:
            found.add(word[: -len(end)] + keep)
    return frozenset(found)


def _who(story: Story, rng: random.Random, n: int) -> Item:
    people = [e for e in story.entities if e.kind == "character"]
    if len(people) < 2:
        raise CannotBuild("needs two characters")
    by_id = {e.id: e for e in people}
    options: list[tuple[str, str, str]] = []
    for ev in story.events:
        who = by_id.get(ev.actor or "")
        caption = ev.caption or ""
        if who and caption.lower().startswith(who.name.lower() + " ") and len(caption) > len(who.name) + 1:
            options.append((who.id, "Who " + caption[len(who.name) + 1 :] + "?", ev.sentence))
    if not options:
        raise CannotBuild("needs an event whose caption begins with its character")
    actor, prompt, sentence = rng.choice(options)
    return Item("who", prompt, tuple(Card(e.id, e.name) for e in people), (actor,), (sentence,))


def _cause(story: Story, rng: random.Random, n: int) -> Item:
    return cause_item(story, seed=rng.randrange(1 << 30))


def _statements(story: Story) -> list[tuple[str, str, tuple[str, ...]]]:
    seeds = {x.fact: x for x in story.seeds}
    out: list[tuple[str, str, tuple[str, ...]]] = []
    for f in story.facts:
        seed = seeds.get(f.id)
        if not (seed and seed.wrong):
            continue
        n = len(f.text.split())
        for w in seed.wrong:
            if len(w.split()) >= n - 1 and w[:1].isupper():
                out.append((f.text, w, tuple(f.evidence)))
            elif f.must_say and f.must_say[0] in f.text:
                out.append((f.text, f.text.replace(f.must_say[0], w, 1), tuple(f.evidence)))
    facts = {f.text for f in story.facts}
    # A statement that is a sentence of the story word for word only echoes it, most of all where a step tells that
    # sentence alone. It goes with its false twin, or a fact would only ever be asked as "false".
    told = {_bare(s.text) for s in story.sentences}
    return [o for o in out if not any(f in o[1] for f in facts) and _bare(o[0]) not in told]


def _truefalse(story: Story, rng: random.Random, n: int) -> Item:
    options = _statements(story)
    if not options:
        raise CannotBuild("needs a fact with a wrong answer to say")
    true, false, evidence = rng.choice(options)
    truth = rng.random() < 0.5
    return Item("truefalse", true if truth else false, (Card("true", "True"), Card("false", "False")), truth, evidence)


def _several_words(item: Item) -> bool:
    """Whether what is missing is more than one word. Read from the answer, since a sentence of the story can say
    anything, the question's own words too."""
    return any(len(c.text.split()) > 1 for c in item.cards if c.id in _key_ids(item))


def _gap(story: Story, rng: random.Random, n: int) -> Item:
    item = gap_item(story, seed=rng.randrange(1 << 30))
    if not _several_words(item):
        return item
    # What is missing may be two words ("her room"), and then neither the question nor the heading calls it a word.
    asked = item.prompt.replace("Which word was missing?", "Which words were missing?", 1)
    return dataclasses.replace(item, prompt=asked)


def _fix(story: Story, rng: random.Random, n: int) -> Item:
    return fix_item(story, seed=rng.randrange(1 << 30))


def _clue(story: Story, rng: random.Random, n: int) -> Item:
    return clue_item(story, seed=rng.randrange(1 << 30))


def _ordinal(story: Story, rng: random.Random, n: int) -> Item:
    """A listener counts what they hear. When a sentence with no event of its own sits between the events counted, the
    reading's third event is not the third thing told, so the events up to the one asked for must be told in
    sentences that follow one another."""
    item = ordinal_item(story, seed=rng.randrange(1 << 30))
    index = {s.id: i for i, s in enumerate(story.sentences)}
    told = sorted({index[e.sentence] for e in story.events if e.sentence in index})
    asked = next((index[e.sentence] for e in story.events if e.id in _key_ids(item) and e.sentence in index), None)
    if asked is None or not told:
        raise CannotBuild("the event asked for has no sentence")
    if list(range(told[0], asked + 1)) != [i for i in told if i <= asked]:
        raise CannotBuild("a sentence with no event sits among the events counted")
    return item


def _sum(story: Story, rng: random.Random, n: int) -> Item:
    item = sum_item(story, seed=rng.randrange(1 << 30))
    if any(e.kind == "character" and re.search(rf"\b{re.escape(e.name)}s?\b", item.prompt) for e in story.entities):
        raise CannotBuild("people are not added up by name")
    pair = _sum_pair(story)  # the thing added up: another thing's count of the same number gives nothing away
    if pair and any(q.entity == pair[0].entity and q.value == item.key for q in story.quantities):
        raise CannotBuild("the story says the total before it is asked for")
    return item


def _difference(story: Story, rng: random.Random, n: int) -> Item:
    item = difference_item(story, seed=rng.randrange(1 << 30))
    if re.match(r"How many more (.+) than \1\?$", item.prompt):
        raise CannotBuild("the two things counted have the same name")
    return item


def _problem_fix(story: Story, rng: random.Random, n: int) -> Item:
    """ "What did they do about it?" is answered by something a character did. A reading may name how things turned out
    as the fix and leave the doing as another event; then the keyed tile is an outcome and the only action is marked
    wrong. So the fix, and every wrong tile, is an event a character of the story does."""
    people = {e.id for e in story.entities if e.kind == "character"}
    doing = {e.id for e in story.events if e.actor in people}
    # The library takes the first two other events as wrong tiles, whatever they are. So it is shown the story without
    # the events nobody does (but those a fix relation joins: the problem is often one), and a later thing a character
    # did is not lost behind two outcomes.
    joined = {x for r in story.relations if r.kind == "fix" for x in (r.a, r.b)}
    acted = dataclasses.replace(story, events=tuple(e for e in story.events if e.id in doing | joined))
    seed = rng.randrange(1 << 30)
    item = problem_fix_item(acted, seed=seed)
    # Another problem's fix is a true thing the story did about a problem, so it is no fair wrong tile. The library is
    # asked again without them, and with this fix's relation alone so the same seed keeps the same problem: leaving them
    # out of its two wrong tiles afterwards would lose a story whose later events are fair ones.
    # An event can mend one problem and be the next one: the problem asked about stays, or the library has no pair left.
    asked = {x for r in story.relations if r.kind == "fix" and r.b in _key_ids(item) for x in (r.a, r.b)}
    others = {r.b for r in story.relations if r.kind == "fix"} - asked
    if others:
        kept = tuple(r for r in acted.relations if r.kind != "fix" or r.b in _key_ids(item))
        fair = tuple(e for e in acted.events if e.id not in others)
        item = problem_fix_item(dataclasses.replace(acted, events=fair, relations=kept), seed=seed)
    if not _key_ids(item) <= doing:
        raise CannotBuild("the fix is not something a character does")
    # Two problems can share a fix, and `asked` keeps both: the one not asked about may itself mend something.
    mends = {r.b for r in story.relations if r.kind == "fix"} - _key_ids(item)
    cards = tuple(c for c in item.cards if c.id in doing - mends)
    if len(cards) < 2:
        raise CannotBuild("needs another thing a character did to be the wrong answer")
    return dataclasses.replace(item, cards=cards)


def _change(story: Story, rng: random.Random, n: int) -> Item:
    return _with_articles(story, change_item(story, seed=rng.randrange(1 << 30)))


def _with_articles(story: Story, item: Item) -> Item:
    """`change_item` tells a character by its bare name and asks by pronoun: right for Pip, wrong for a kind of thing
    ("Then lamb was tiny. How are they now?"). One named in lower case takes its article, and the verb and question
    follow how many it is. A thing that is several ("the leaves") gets the plural too."""
    for e in story.entities:
        common = e.name[:1].islower()
        told = e.name if e.kind == "character" else f"{e.article} {e.name}".strip()
        start = f"Then {told} was "
        if not item.prompt.startswith(start):
            continue
        # A plural the story gives settles the number: an octopus called "they" is one, whatever its last letter.
        by_name = e.pronoun == "they" and e.name.endswith("s")
        many = common and (e.plural == e.name if e.plural else by_name)
        if not (many or (common and e.kind == "character")):
            break
        named = f"{e.article} {e.name}".strip()
        # Cut at the question, not the first full stop: the state may hold one ("Mr. Fox's den").
        before = item.prompt.removeprefix(start).rsplit(". ", 1)[0]
        ask = f"How are {named} now?" if many else f"How is {named} now?"
        if e.kind != "character":
            ask = "What are they now?"
        return dataclasses.replace(item, prompt=f"Then {named} {'were' if many else 'was'} {before}. {ask}")
    return item


def _mid_sentence(story: Story, text: str) -> str:
    """A card's words as they read inside a sentence: the first letter lowered when the story itself writes that word
    in lower case (so a name keeps its capital), and a bare thing given its article ("then the barn")."""
    text = text.strip().rstrip(".")
    first = text.split(" ", 1)[0]
    named = first not in ("A", "An", "The") and any(
        e.name[:1].isupper() and first in e.name.split() for e in story.entities
    )
    if (
        first[:1].isupper()
        and not named
        and re.search(rf"\b{re.escape(first.lower())}\b", " ".join(s.text for s in story.sentences))
    ):
        text = text[0].lower() + text[1:]
    for e in story.entities:
        if e.name[:1].islower() and e.article and re.match(rf"{re.escape(e.name)}\b", text):
            return f"{e.article} {text}"
    return text


def _feelings(story: Story, rng: random.Random, n: int) -> Item:
    people = {e.id: e for e in story.entities if e.kind == "character"}
    felt: dict[str, list[tuple[str, str]]] = {}
    for r in story.relations:
        word = (r.detail or "").strip().lower()
        if r.kind == "feeling" and r.a in people and word and " " not in word:
            felt.setdefault(r.a, []).append((word, r.b))
    once = [(who, ws[0]) for who, ws in sorted(felt.items()) if len({w for w, _ in ws}) == 1]
    if not once:
        raise CannotBuild("needs a character with one feeling")
    who, (word, event_id) = rng.choice(once)
    family = next((f for f in FEELING_FAMILIES if word in f), frozenset({word}))
    # A feeling the story says of someone else comes first among the wrong tiles: when the right tile is the only
    # feeling word that was heard, it can be picked by ear without knowing who felt it. A feeling word the story says
    # that the reading gives to nobody may be this character's own at another moment, so it is never a wrong tile.
    said = _words(" ".join(s.text for s in story.sentences))
    others = {w for other, ws in felt.items() if other != who for w, _ in ws}
    loose = {w for f in FEELING_FAMILIES for w in f if w in said} - others
    heard = sorted(w for w in others if w not in family)
    rng.shuffle(heard)
    rest = [w for w in FEELING_WRONG if w not in family and w not in heard and w not in loose]
    rng.shuffle(rest)
    wrong = [*heard, *rest]
    event = next((e for e in story.events if e.id == event_id), None)
    evidence = (event.sentence,) if event and event.sentence else ()
    cards = (Card("right", word), *(Card(f"w{i}", w) for i, w in enumerate(wrong[:3])))
    return Item("feelings", f"How does {people[who].name} feel?", cards, ("right",), evidence)


def _notin(story: Story, rng: random.Random, n: int, *, peers: Sequence[Story]) -> Item:
    text = " ".join(s.text for s in story.sentences).lower()
    said = _words(text)
    own = [e for e in story.entities if e.kind in ("object", "character") and _words(e.name) and _words(e.name) <= said]
    kinds = sorted({e.kind for e in own if sum(x.kind == e.kind for x in own) >= 2}, key=str)
    if not kinds:
        raise CannotBuild("needs two things of one kind that the story names")
    kind = rng.choice(kinds)
    inside = [e for e in own if e.kind == kind]
    names = {e.name.lower() for e in story.entities}
    outside = sorted(
        {
            e.name
            for peer in peers
            if peer.id != story.id
            for e in peer.entities
            if e.kind == kind and e.name.lower() not in names and not _words(e.name) & said
        }
    )
    if not outside:
        raise CannotBuild("no other story has a thing of this kind to put in")
    odd = rng.choice(outside)
    rng.shuffle(inside)
    cards = (Card("right", odd), *(Card(f"in{i}", e.name) for i, e in enumerate(inside[:3])))
    first = story.sentences[0].id if story.sentences else ""
    return Item("notin", "Which one was not in the story?", cards, ("right",), (first,) if first else ())


def _next(story: Story, rng: random.Random, n: int) -> Item:
    events = [e for e in story.events if (e.caption or "").strip()]
    if len({(e.caption or "").strip().lower() for e in events}) < len(events) or len(events) < 3:
        raise CannotBuild("needs three different events")
    # "Right after" is asked only of two events told in that order in two sentences: in "Pip cried because the boat
    # sank" the reading lists the crying first and the key called the cause what happened next (the round review,
    # 1 January), and "before" and "after" turn the order round the same way.
    told = {s.id: (i, s.text.lower()) for i, s in enumerate(story.sentences)}

    def in_order(a: Event, b: Event) -> bool:
        first, second = told.get(a.sentence or ""), told.get(b.sentence or "")
        if not first or not second or first[0] >= second[0]:
            return False
        return not any(re.search(r"\b(because|before|after)\b", text) for _, text in (first, second))

    pairs = [k for k in range(len(events) - 1) if in_order(events[k], events[k + 1])]
    if not pairs:
        raise CannotBuild("needs two events told one after the other in two sentences")
    k = rng.choice(pairs)
    now, after = events[k], events[k + 1]
    others = [
        e
        for i, e in enumerate(events)
        if i not in (k, k + 1)
        and (e.caption or "").strip().lower()
        not in {(after.caption or "").strip().lower(), (now.caption or "").strip().lower()}
    ]
    if len(others) < 2:
        raise CannotBuild("needs two events that are neither of the two")
    rng.shuffle(others)
    cards = (Card("right", after.caption or ""), *(Card(f"o{i}", e.caption or "") for i, e in enumerate(others[:3])))
    evidence = tuple(s for s in (now.sentence, after.sentence) if s)
    return Item("next", f"What happened right after this: {now.caption}?", cards, ("right",), evidence)


Derive = Callable[[Story, random.Random, int], Item]

DERIVE: dict[str, Derive] = {
    "order": _order,
    "first": _first,
    "route": _route,
    "scene": _scene,
    "count": _count,
    "compare": _compare,
    "who": _who,
    "cause": _cause,
    "truefalse": _truefalse,
    "gap": _gap,
    "fix": _fix,
    "clue": _clue,
    "ordinal": _ordinal,
    "sum": _sum,
    "difference": _difference,
    "feelings": _feelings,
    "notin": lambda story, rng, n: _notin(story, rng, n, peers=_active_story_cache().all_stories),
    "next": _next,
    "problem_fix": _problem_fix,
    "change": _change,
}

_LISTEN: Mapping[str, str] = {
    "first": "tap what happened first",
    "who": "tap who it was",
    "count": "tap how many",
    "compare": "tap which there were more of",
    "truefalse": "tap true or false",
    "gap": "tap the missing word",
    "fix": "tap the sentence that is wrong",
    "clue": "tap the sentence that says it",
    "sum": "tap how many altogether",
    "difference": "tap how many more",
    "feelings": "tap how they feel",
    "notin": "tap the one that was not in it",
    "next": "tap what happened next",
    "problem_fix": "tap what they did about it",
    "change": "tap how it is now",
    "ordinal": "tap what happened",
}

_MAX_TAP_CHOICES: Mapping[str, int] = {
    "answer": MOST_STORY,
    "heard": MOST_STORY,
    "first": 2,
    "who": 2,
    "count": PICK_MOST,
    "compare": 2,
    "truefalse": 2,
    "gap": 2,
    "fix": 2,
    "clue": 3,
    "sum": PICK_MOST,
    "difference": PICK_MOST,
    "feelings": 3,
    "notin": 3,
    "next": 3,
    "problem_fix": 2,
    "change": 2,
    "ordinal": 2,
}

# Kinds laid out and arranged, which always tell a whole story, and the most tiles or places each kind lays out: a
# step with that many is the kind's last.
ARRANGED = frozenset({"order", "route", "cause", "scene"})
# Kinds never told in part: the arranged ones, and those whose question is about the whole story (what happened
# third, what it never named, how a thing was at the start) or whose stories are too few to cut (a sum, a fix).
WHOLE_ONLY = ARRANGED | {"ordinal", "notin", "change", "sum", "problem_fix", "fix", "clue"}
_MOST_TILES: Mapping[str, int] = {**_MAX_TAP_CHOICES, "order": MOST_IN_ORDER, "route": 3, "cause": 4, "scene": 4}

# Kinds whose tiles tell an event in the reading's own words (a caption), which `TILE_WORDS` keeps short. The kinds whose
# tiles are the story's sentences (heard, fix, clue) are sentences by design and are not in it.
EVENT_TILES = frozenset({"first", "ordinal", "next", "problem_fix"})

_STORY_AFFORDANCES: Mapping[StoryRoundKind, tuple[str, ...]] = {
    "answer": ("detail_questions",),
    "heard": ("sentences",),
    "order": ("sequence",),
    "first": ("event-pair",),
    "route": ("route",),
    "scene": ("positions",),
    "count": ("counts",),
    "compare": ("compare",),
    "who": ("actors",),
    "cause": ("causes",),
    # Four shipped stories carry whole-sentence `seed.wrong` entries without a `must_say` phrase swap, so their
    # derived affordances omit `swappable`; require `sentences` here and let `_truefalse` filter non-derivable stories.
    "truefalse": ("sentences",),
    "gap": ("swaps",),
    "fix": ("swaps", "spare-sentence"),
    "clue": ("clues",),
    "ordinal": ("ordinal",),
    "sum": ("sums",),
    "difference": ("differences",),
    "feelings": ("feelings",),
    "notin": ("entity-pool",),
    "next": ("next-event",),
    "problem_fix": ("fixes",),
    "change": ("changes",),
}


def _derive_story_item(kind: str, story: Story, rng: random.Random, n: int, peers: Sequence[Story]) -> Item:
    if kind == "notin":
        return _notin(story, rng, n, peers=peers)
    return DERIVE[kind](story, rng, n)


def story_questions(overlays: Sequence[TemplateOverlay] | None = None) -> tuple[tuple[TemplateOverlay, Any], ...]:
    """Every `detail` question across the active story overlays, sorted by `(pack_id, question_id)`."""
    return _active_story_cache(overlays).questions()


def story_pool(
    kind: str, *, overlays: Sequence[TemplateOverlay] | None = None
) -> tuple[tuple[TemplateOverlay, Story], ...]:
    """Story pool for `kind` from active DB/scoped overlays (or explicit `overlays`)."""
    return _active_story_cache(overlays).pool(kind)


def _key_ids(item: Item) -> set[str]:
    k = item.key
    if isinstance(k, bool):
        return {"true" if k else "false"}
    if isinstance(k, int):
        return {str(k)}
    return {str(x) for x in k}


def _question(item: Item) -> str:
    """What is asked, as it is said after the story: a statement to judge is introduced, and how a thing was is set at
    the start, so neither sounds like one more line of the story."""
    if item.round == "truefalse":
        return f"Is this true? {item.prompt}"
    if item.round == "change":
        # `change_item` says how the thing was and asks how it is now. With two tiles, how it was and how it is, that
        # gives the answer to a learner who heard none of the story: the tile not just named. So only the end is asked.
        # The verb goes by how the thing was told ("Bram was"), not by the pronoun asked with: "they" may be one.
        was = re.match(r"Then (?P<who>.+?) (?P<was>was|were) ", item.prompt)
        if not (was and item.prompt.endswith("now?")):
            raise CannotBuild("how a thing changed is not asked in words this round can turn into a question")
        return f"How {'is' if was['was'] == 'was' else 'are'} {was['who']} at the end of the story?"
    return item.prompt


def _part(overlay: TemplateOverlay, evidence: Sequence[str], told: int | None) -> str:
    """What a step tells of a story: all of it, or at most `told` sentences that hold every sentence the question rests
    on (`evidence`). Two sentences are told as they are; four are filled from the sentences before, so that step holds
    more than the one below it. A part never opens on a word that points back at what was not told ("She ran")."""
    if told is None:
        return _said_text(overlay)
    ids = [s.id for s in overlay.sentences]
    at = sorted(ids.index(e) for e in evidence if e in ids)
    if not at or len(at) < len(set(evidence)):
        raise CannotBuild("the question names no sentence of the story to tell on its own")
    lo, hi = at[0], at[-1]
    if hi - lo + 1 > told:
        raise CannotBuild(f"the question rests on more than {told} sentences")

    def loose(i: int) -> bool:
        first = next(iter(overlay.sentences[i].text.split()), "")
        return i > 0 and first.strip(".,!?;:\"'\u201c\u2018").lower() in LOOSE_OPENINGS

    while lo > 0 and hi - lo + 1 < told and (loose(lo) or told > 2):
        lo -= 1
    if loose(lo):
        raise CannotBuild("the part of the story would open on a word that points back")
    return " ".join(s.text for s in overlay.sentences[lo : hi + 1])


def _said_item(overlay: TemplateOverlay, item: Item, told: int | None = None) -> str:
    base = _part(overlay, item.evidence, told)
    if item.round == "fix":
        return f"{base} Now listen again. {item.prompt}"
    return f"{base} {_question(item)}"


def _not_that_one(question: str, told: str = "story") -> str:
    """A wrong tap says the question again and how to go on, never the answer or the whole telling."""
    return f"Not that one. {question} Think back to the {told}, then have another go."


def _named(text: str) -> str:
    return re.sub(r"^(a|an|the) ", "", text.strip().rstrip(".").lower())


@cache
def _titled() -> dict[str, str]:
    """The catalogue's picture for each title, Noto's colour one before a line icon."""
    out: dict[str, str] = {}
    for p in sorted(pictures.catalogue(), key=lambda p: p.id.startswith("lucide:")):
        out.setdefault(p.title_singular.lower(), p.id)
    return out


def _pictures(texts: Sequence[str]) -> list[str | None]:
    """A picture for each tile when every one names a thing the catalogue draws ("a frog", "Hat"), else none at all:
    one tile with a picture among printed ones would stand out."""
    found = [_titled().get(_named(t)) for t in texts]
    if all(found) and len(set(found)) == len(found):
        return [picture_or_none(p or "") for p in found]
    return [None] * len(texts)


def _capital(text: str) -> str:
    """A tile's words with a capital first letter, so the tiles of one board do not differ in it by accident."""
    return text[:1].upper() + text[1:]


def _bare(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum() or c == " ").strip()


def _build_answer(
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
    rung: int = 2,
    told: int | None = None,
    *,
    overlay_id: str | None = None,
) -> BuiltRound:
    qs = cache_obj.questions()
    if overlay_id is not None:
        tid = normalize_overlay_id(overlay_id)
        qs = tuple((ov, q) for ov, q in qs if ov.id == tid)
    if not qs:
        raise CannotBuild("no story overlay has detail questions")
    fits = [sq for sq in qs if len(sq[1].choices) >= min(choices, MOST_STORY)] or list(qs)
    # The shortest stories are chosen as stories, then a question of one: counted as questions, a short story with
    # many would fill the first step by itself.
    short = {o.id for o, _ in _shorter(list({o.id: (o, None) for o, _ in fits}.values()), rung)}
    fits = [sq for sq in fits if sq[0].id in short]
    rng.shuffle(fits)
    for ov, q in fits:
        try:
            said = _part(ov, q.evidence, told)
            break
        except CannotBuild:
            continue
    else:
        raise CannotBuild("no detail question rests on so few sentences")
    key_id = q.key[0]
    key_choice = next(c for c in q.choices if c.id == key_id)
    wrong = [c.text for c in q.choices if c.id != key_id]
    rng.shuffle(wrong)
    shown = [key_choice.text, *wrong[: max(1, min(choices, len(q.choices)) - 1)]]
    rng.shuffle(shown)
    answer_id = f"c{shown.index(key_choice.text)}"
    pictures = _pictures(shown)
    options = tuple(
        BuiltOption(
            id=f"c{i}",
            label=text,
            word=text,
            picture=pictures[i],
            correct=text == key_choice.text,
            feedback="Yes!" if text == key_choice.text else _not_that_one(q.prompt),
            distractor=None if text == key_choice.text else "story_wrong_answer",
            reveal=key_choice.text,
        )
        for i, text in enumerate(shown)
    )
    return BuiltRound(
        prompt="Listen to the story, then tap the answer.",
        say=f"{said} {q.prompt}",
        pictures=(SPEAKER_ICON,),
        options=options,
        answer=answer_id,
        key={
            "kind": "option",
            "option": answer_id,
            "overlay_id": ov.id,
            "distractors": {o.id: o.distractor for o in options if o.distractor},
        },
        stimulus={"mechanic": "audio_respond", "show": SPEAKER_ICON, "overlay_id": ov.id},
    )


def _build_heard(
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
    rung: int = 2,
    told: int | None = None,
    *,
    overlay_id: str | None = None,
) -> BuiltRound:
    ordered = cache_obj.ordered
    candidates = (
        [ov for ov in ordered if ov.id == normalize_overlay_id(overlay_id)] if overlay_id is not None else list(ordered)
    )
    if not candidates:
        raise CannotBuild("no story overlay available")
    ov = rng.choice([o for o, _ in _shorter([(o, None) for o in candidates], rung)])
    mine = list(cache_obj.sentences[ov.id])
    # A part of the story is its opening: the start is the one place a few sentences stand up alone.
    said = _said_text(ov) if told is None else " ".join(s.text for s in ov.sentences[:told])
    heard = [m for m in mine if m in said]
    if not heard:
        raise CannotBuild(f"story {ov.id!r} has no sentences of 3+ words")
    answer = rng.choice(heard)
    others = sorted({x for peer in ordered if peer.id != ov.id for x in cache_obj.sentences[peer.id]} - set(mine))
    shown = [answer, *rng.sample(others, min(choices, MOST_STORY, len(others) + 1) - 1)]
    rng.shuffle(shown)
    answer_id = f"c{shown.index(answer)}"
    options = tuple(
        BuiltOption(
            id=f"c{i}",
            label=text,
            word=text,
            picture=None,
            correct=text == answer,
            feedback="Yes!" if text == answer else _not_that_one("Which of these was in the story?"),
            distractor=None if text == answer else "other_story",
            reveal=answer,
        )
        for i, text in enumerate(shown)
    )
    return BuiltRound(
        prompt="Listen to the story, then tap what was in it.",
        say=f"{said} Which of these was in the story?",
        pictures=(SPEAKER_ICON,),
        options=options,
        answer=answer_id,
        key={
            "kind": "option",
            "option": answer_id,
            "overlay_id": ov.id,
            "distractors": {o.id: o.distractor for o in options if o.distractor},
        },
        stimulus={"mechanic": "audio_respond", "show": SPEAKER_ICON, "overlay_id": ov.id},
    )


def _place(kind: str, choices: int, top: int | None) -> int:
    """A step's place in `PLACES`. A step that gives no `top` is placed by its tiles, among the places that tell a
    whole story: the kind's first step takes the shortest stories, its last (the most tiles the kind lays out) any."""
    if top is not None:
        place = max(0, min(LAST, top))
    elif choices >= _MOST_TILES[kind]:
        place = LAST
    else:
        place = WHOLE + max(0, min(1, choices - FIRST_STEP.get(kind, 2)))
    return max(WHOLE, place) if kind in WHOLE_ONLY else place


def _shorter[T](pairs: Sequence[tuple[TemplateOverlay, T]], rung: int) -> Sequence[tuple[TemplateOverlay, T]]:
    """A ladder climbs in how much there is to hold, not only in tiles: the first step tells the shortest third of the
    stories, the next the shortest two thirds, the last any. Never fewer than `FEWEST_SHORT`, so a small pool still
    varies. (Every step used to draw from all of them, so the easiest step could tell the longest story.)"""
    if rung >= 2 or len(pairs) <= FEWEST_SHORT:
        return pairs
    keep = max(FEWEST_SHORT, -(-len(pairs) * (rung + 1) // 3))
    return sorted(pairs, key=lambda pair: (len(pair[0].sentences), pair[0].id))[:keep]


def _pick_structure(
    kind: str,
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    n: int,
    *,
    rung: int = 2,
    overlay_id: str | None = None,
) -> tuple[TemplateOverlay, Item]:
    pairs = cache_obj.pool(kind, overlay_id=overlay_id)
    if not pairs:
        raise CannotBuild(f"no story overlay can build a {kind} round")
    order = list(_shorter(pairs, rung))
    rng.shuffle(order)
    for ov, story in order:
        try:
            return ov, _derive_story_item(kind, story, rng, n, cache_obj.all_stories)
        except CannotBuild:
            continue
    raise CannotBuild(f"no story overlay could build this {kind} round")


def _clean_structure(
    kind: str,
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    n: int,
    make: Callable[[TemplateOverlay, Item], BuiltRound],
    *,
    rung: int = 2,
    overlay_id: str | None = None,
) -> BuiltRound:
    # The stories are admitted before their board is made, so the shortest may all fail on it (a tile too long, a part
    # that cannot be told alone). Then the step takes the next longer ones, not no round at all.
    for wider in range(rung, 3):
        for _ in range(TRIES):
            try:
                ov, item = _pick_structure(kind, cache_obj, rng, n, rung=wider, overlay_id=overlay_id)
                return make(ov, item)
            except CannotBuild:
                continue
    raise CannotBuild(f"no story overlay could build a clean {kind} round")


def _tap_built(
    kind: str, ov: TemplateOverlay, item: Item, rng: random.Random, choices: int, told: int | None = None
) -> BuiltRound:
    right = _key_ids(item)
    answers = [c for c in item.cards if c.id in right]
    wrong = [c for c in item.cards if c.id not in right]
    if not answers or not wrong:
        raise CannotBuild(f"a {kind} round needs an answer and a wrong card")
    if (
        kind != "feelings"
    ):  # its wrong cards come in order: a feeling the story says of someone else is kept (`_feelings`)
        rng.shuffle(wrong)
    shown = [answers[0], *wrong[: max(1, min(choices, PICK_MOST, len(item.cards)) - 1)]]
    rng.shuffle(shown)
    if len({c.text for c in shown}) < len(shown):
        raise CannotBuild("two cards say the same")
    if kind in EVENT_TILES and any(len(c.text.split()) > TILE_WORDS for c in shown):
        raise CannotBuild("a tile is too long to read for a round that asks for listening")
    said = answers[0].text
    if kind == "clue" and _bare(said) in _bare(item.prompt):
        raise CannotBuild("the question says the answer's own words")
    wrong_line = _not_that_one("Which sentence is wrong?" if kind == "fix" else _question(item))
    answer_id = f"c{next(i for i, c in enumerate(shown) if c.id in right)}"
    pictures = _pictures([c.text for c in shown])
    options = tuple(
        BuiltOption(
            id=f"c{i}",
            label=c.text,
            word=c.text,
            picture=pictures[i],
            correct=c.id in right,
            feedback="Yes!" if c.id in right else wrong_line,
            distractor=None if c.id in right else "story_wrong_answer",
            reveal=said,
        )
        for i, c in enumerate(shown)
    )
    return BuiltRound(
        prompt=f"Listen to the story, then {'tap the missing words' if kind == 'gap' and _several_words(item) else _LISTEN[kind]}.",
        say=_said_item(ov, item, told),
        pictures=(SPEAKER_ICON,),
        options=options,
        answer=answer_id,
        key={
            "kind": "option",
            "option": answer_id,
            "overlay_id": ov.id,
            "distractors": {o.id: o.distractor for o in options if o.distractor},
        },
        stimulus={"mechanic": "audio_respond", "show": SPEAKER_ICON, "overlay_id": ov.id},
    )


def _arranged_built(
    mechanic: str,
    ov: TemplateOverlay,
    item: Item,
    listen: str,
    places: tuple[BuiltPlace, ...],
    pieces: tuple[BuiltPiece, ...],
    done: str,
) -> BuiltRound:
    return BuiltRound(
        prompt=f"Listen to the story, then {listen}.",
        say=_said_item(ov, item),
        pictures=(),
        pieces=pieces,
        places=places,
        key={
            "kind": "placement",
            "overlay_id": ov.id,
            "piece_ids": [p.id for p in pieces],
            "places": [{"id": p.id, "takes": list(p.takes), "holds": p.holds} for p in places],
            "done_feedback": done,
        },
        stimulus={"mechanic": mechanic, "show": "", "overlay_id": ov.id, "done_feedback": done},
    )


def _build_in_order(
    kind: Literal["order", "route"],
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
    rung: int = 2,
    *,
    overlay_id: str | None = None,
) -> BuiltRound:
    listen = "put what happened in order" if kind == "order" else "put the places in the order they went"
    done_prefix = "Yes! First" if kind == "order" else "Yes! They went"

    def make(ov: TemplateOverlay, item: Item) -> BuiltRound:
        by_id = {c.id: c for c in item.cards}
        if len({c.text.strip().lower() for c in item.cards}) < len(item.cards):
            raise CannotBuild("two cards say the same")
        key = [str(k) for k in item.key][:most]  # a longer route or story is cut to the places the step asks for
        places = tuple(
            BuiltPlace(id=w, label=w, word=w, picture=None, takes=(k,), holds=1)
            for w, k in zip(ORDINALS, key, strict=False)
        )
        pieces = tuple(
            BuiltPiece(id=c.id, label=_capital(c.text), word=_capital(c.text), picture=None)
            for c in item.cards
            if c.id in key
        )
        story = next(s for o, s in cache_obj.pool(kind) if o.id == ov.id)
        done = f"{done_prefix} {', then '.join(_mid_sentence(story, by_id[k].text) for k in key)}."
        if [p.id for p in pieces] == key:  # laid out in the answer's order, the story would not be needed
            pieces = (*pieces[1:], pieces[0])
        return _arranged_built("sequence", ov, item, listen, places, pieces, done)

    most = max(3, min(MOST_IN_ORDER if kind == "order" else MOST_ON_ROUTE, choices))
    return _clean_structure(kind, cache_obj, rng, most, make, rung=rung, overlay_id=overlay_id)


def _build_cause(
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
    rung: int = 2,
    *,
    overlay_id: str | None = None,
) -> BuiltRound:
    def make(ov: TemplateOverlay, item: Item) -> BuiltRound:
        pairs: list[tuple[str, str]] = []
        for a, b in item.key:
            if all(str(a) != x and str(b) != y for x, y in pairs):
                pairs.append((str(a), str(b)))
        if len(pairs) < 2:
            raise CannotBuild("needs two cause and effect pairs with different causes and effects")
        pairs = pairs[: max(2, min(choices, len(pairs)))]
        causes = {c.id: c for c in item.cards}
        effects = {c.id: c for c in item.targets}
        if len({effects[b].text for _, b in pairs}) < len(pairs) or len({causes[a].text for a, _ in pairs}) < len(
            pairs
        ):
            raise CannotBuild("two causes or two effects say the same")
        pieces_list = [
            BuiltPiece(id=causes[a].id, label=causes[a].text, word=causes[a].text, picture=None) for a, _ in pairs
        ]
        rng.shuffle(pieces_list)
        places = tuple(
            BuiltPlace(id=b, label=effects[b].text, word=effects[b].text, picture=None, takes=(a,), holds=1)
            for a, b in pairs
        )
        return _arranged_built(
            "match_pairs",
            ov,
            item,
            "match each cause to what it made happen",
            places,
            tuple(pieces_list),
            "Yes! Each one is with what it made happen.",
        )

    return _clean_structure("cause", cache_obj, rng, 4, make, rung=rung, overlay_id=overlay_id)


def _build_scene(
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
    rung: int = 2,
    *,
    overlay_id: str | None = None,
) -> BuiltRound:
    def make(ov: TemplateOverlay, item: Item) -> BuiltRound:
        key: dict[str, str] = {str(a): str(b) for a, b in dict(item.key).items()}
        things = list(item.cards)[: max(2, min(choices, len(item.cards)))]
        keep = {c.id for c in things}
        targets = [c for c in item.targets if any(key[i] == c.id for i in keep)]
        homes: dict[str, set[str]] = {}
        for c in things:
            homes.setdefault(c.text, set()).add(key[c.id])
        if any(len(h) > 1 for h in homes.values()) or len({g.text for g in targets}) < len(targets):
            raise CannotBuild("two things that look the same belong in different places, or two places say the same")
        if {_bare(c.text) for c in things} & {_bare(g.text) for g in targets}:
            raise CannotBuild("something is both a thing to put and a place to put one")
        pieces_list = [BuiltPiece(id=c.id, label=c.text, word=c.text, picture=None) for c in things]
        rng.shuffle(pieces_list)
        places = tuple(
            BuiltPlace(
                id=g.id,
                label=g.text,
                word=g.text,
                picture=None,
                takes=tuple(c.id for c in things if key[c.id] == g.id),
                holds=sum(key[i] == g.id for i in keep),
            )
            for g in targets
        )
        return _arranged_built(
            "sort",
            ov,
            item,
            "put each thing where the story put it",
            places,
            tuple(pieces_list),
            "Yes! Every thing is where the story put it.",
        )

    return _clean_structure("scene", cache_obj, rng, 4, make, rung=rung, overlay_id=overlay_id)


def _pictured(kind: str, built: BuiltRound, pictured: bool) -> BuiltRound:
    """A kind's first steps show the story's picture, where there is one, in place of the speaker: a first listener
    holds a story by its picture, and the steps above take it away (`PLACES`). Every tapped kind has it but those in
    `UNPICTURED`: the picture gives a count away, or shows one moment of a change."""
    show = storypictures.shown(str(built.stimulus["overlay_id"])) if pictured and kind not in UNPICTURED else ""
    return dataclasses.replace(built, stimulus={**built.stimulus, "show": show}) if show else built


def _build_story_built(
    kind: StoryRoundKind,
    rng: random.Random,
    choices: int,
    *,
    top: int | None = None,
    overlay_id: str | None = None,
    overlays: Sequence[TemplateOverlay] | None = None,
) -> BuiltRound:
    """`top` is the step's place on the kind's ladder (`PLACES`: 0 tells one or two sentences, 2 the first whole story,
    4 any story with no picture). None reads it from `choices` (`_place`), which is all a kind whose steps add a tile
    needs; a kind that always has two tiles gives it, or every step would be its last."""
    cache_obj = _active_story_cache(overlays)
    # A small library may hold no story that can be told at an early place (a part of one or two sentences that stands
    # alone is rare for "which came first"), so the step takes the next place up, not no round at all: a stored
    # template could not even be saved where its first step found nothing.
    place = _place(kind, choices, top)
    for at in range(place, LAST):
        try:
            return _build_at(kind, cache_obj, rng, choices, at, overlay_id)
        except CannotBuild:
            continue
    return _build_at(kind, cache_obj, rng, choices, max(place, LAST), overlay_id)


def _build_at(
    kind: StoryRoundKind,
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
    place: int,
    overlay_id: str | None,
) -> BuiltRound:
    told, rung, pictured = PLACES[place]
    if kind == "answer":
        return _pictured(kind, _build_answer(cache_obj, rng, choices, rung, told, overlay_id=overlay_id), pictured)
    if kind == "heard":
        return _pictured(kind, _build_heard(cache_obj, rng, choices, rung, told, overlay_id=overlay_id), pictured)
    if kind in ("order", "route"):
        return _build_in_order(kind, cache_obj, rng, choices, rung, overlay_id=overlay_id)
    if kind == "cause":
        return _build_cause(cache_obj, rng, choices, rung, overlay_id=overlay_id)
    if kind == "scene":
        return _build_scene(cache_obj, rng, choices, rung, overlay_id=overlay_id)
    eff_choices = min(choices, _MAX_TAP_CHOICES[kind])
    built = _clean_structure(
        kind,
        cache_obj,
        rng,
        4,
        lambda ov, item: _tap_built(kind, ov, item, rng, eff_choices, told),
        rung=rung,
        overlay_id=overlay_id,
    )
    return _pictured(kind, built, pictured)


def _drawn(name: str | None) -> str:
    """The catalogue's reference (with its icon set) for a tile's picture name."""
    if not name:
        return ""
    return next((ref for ref in _titled().values() if picture_or_none(ref) == name), "")


def _built_to_legacy_body(built: BuiltRound) -> Body:
    """Adapt a native overlay `BuiltRound` to Flashtap's legacy `Body` (`Option.picture` kept for historical replay)."""
    if built.pieces or built.places:
        done = str(built.stimulus.get("done_feedback", ""))
        return Body(
            prompt=built.prompt,
            say=built.say,
            pieces=[Piece(id=p.id, picture=p.word, word=p.word) for p in built.pieces],
            places=[
                Place(
                    id=pl.id,
                    picture="" if pl.word in ORDINALS else pl.word,
                    word=pl.word,
                    takes=list(pl.takes),
                    holds=pl.holds or 1,
                )
                for pl in built.places
            ],
            done_feedback=done,
            say_on_hover=True,
        )
    return Body(
        prompt=built.prompt,
        say=built.say,
        show=shown
        if (shown := str(built.stimulus.get("show"))).startswith(storypictures.PREFIX)
        else "noto:speaker-high-volume",
        options=[
            Option(
                id=o.id,
                picture=_drawn(o.picture) or o.word or o.label,
                word=o.word or o.label,
                correct=o.correct,
                feedback=o.feedback,
                distractor=o.distractor or "",
                reveal=o.reveal or "",
            )
            for o in built.options
        ],
        answer=built.answer or "",
        say_on_hover=True,
    )


def build_story_body(
    kind: StoryRoundKind,
    rng: random.Random,
    choices: int,
    *,
    top: int | None = None,
    overlay_id: str | None = None,
    overlays: Sequence[TemplateOverlay] | None = None,
) -> Body:
    """Build a legacy `Body` for `rounds.py` / `utility@1..61` replay via the native story overlay engine."""
    built = _build_story_built(kind, rng, choices, top=top, overlay_id=overlay_id, overlays=overlays)
    return _built_to_legacy_body(built)


def _derive_lesson_item(kind: LessonRoundKind, lesson: sl.Lesson, rng: random.Random) -> Any:
    seed = rng.randrange(1 << 30)
    ids = [c.id for c in lesson.claims]
    rng.shuffle(ids)
    for claim in ids:
        try:
            if kind == "detail":
                return sl.detail_item(lesson, claim, seed=seed)
            if kind == "truefalse":
                return sl.true_false_item(lesson, claim, truth=rng.random() < 0.5)
            if kind == "gap":
                return sl.gap_item(lesson, claim, seed=seed)
            return sl.transfer_item(lesson, claim, seed=seed)
        except CannotBuild:
            continue
    raise CannotBuild(f"lesson {lesson.id} cannot build a {kind} round")


def _lesson_skill_match(overlay: TemplateOverlay, target_skill: str) -> bool:
    from flashtap.templates.seed import canonical_skill

    canon = canonical_skill(target_skill)
    primary = next((s.skill for s in overlay.skills if s.role == "primary"), "")
    return primary == canon


def lesson_pool(
    kind: LessonRoundKind,
    skill: str | None = None,
    *,
    overlays: Sequence[TemplateOverlay] | None = None,
    overlay_id: str | None = None,
) -> tuple[tuple[TemplateOverlay, sl.Lesson], ...]:
    """Eligible `(overlay, Lesson)` pairs for `kind` (optionally filtered to `skill` and/or `overlay_id`)."""
    return _active_lesson_cache(overlays).pool(kind, skill=skill, overlay_id=overlay_id)


def lesson_skills(overlays: Sequence[TemplateOverlay] | None = None) -> tuple[str, ...]:
    """Sorted canonical primary skills present across the active spoken-lesson overlays."""
    pool = _active_lesson_overlays(overlays)
    return tuple(
        sorted({s.skill for ov in pool if ov.overlay_kind == "spoken_lesson" for s in ov.skills if s.role == "primary"})
    )


def _lesson_built_from_item(
    kind: LessonRoundKind,
    ov: TemplateOverlay,
    item: Any,
    rng: random.Random,
    choices: int,
) -> BuiltRound:
    right = {str(x) for x in item.key} if not isinstance(item.key, bool) else {"true" if item.key else "false"}
    answers = [c for c in item.cards if c.id in right]
    wrong = [c for c in item.cards if c.id not in right]
    if not answers or not wrong:
        raise CannotBuild(f"a {kind} round needs an answer and a wrong card")
    rng.shuffle(wrong)
    shown = [answers[0], *wrong[: max(1, min(choices, MOST_LESSON, len(item.cards)) - 1)]]
    rng.shuffle(shown)
    if len({c.text for c in shown}) < len(shown):
        raise CannotBuild("two cards say the same")
    said = answers[0].text
    ask = f"Is this true? {item.prompt}" if kind == "truefalse" else item.prompt
    answer_id = f"c{next(i for i, c in enumerate(shown) if c.id in right)}"
    options = tuple(
        BuiltOption(
            id=f"c{i}",
            label=c.text,
            word=c.text,
            picture=None,
            correct=c.id in right,
            feedback="Yes!" if c.id in right else _not_that_one(ask, "lesson"),
            distractor=None if c.id in right else "lesson_wrong_answer",
            reveal=said,
        )
        for i, c in enumerate(shown)
    )
    target_skill = next((s.skill for s in ov.skills if s.role == "primary"), "")
    return BuiltRound(
        prompt=f"Listen to the lesson, then {LESSON_LISTEN[kind]}.",
        say=f"{_said_text(ov)} {ask}",
        pictures=(SPEAKER_ICON,),
        options=options,
        answer=answer_id,
        key={
            "kind": "option",
            "option": answer_id,
            "overlay_id": ov.id,
            "target_skill": target_skill,
            "distractors": {o.id: o.distractor for o in options if o.distractor},
        },
        stimulus={
            "mechanic": "audio_respond",
            "show": SPEAKER_ICON,
            "overlay_id": ov.id,
            "target_skill": target_skill,
        },
    )


def _build_lesson_built(
    kind: LessonRoundKind,
    rng: random.Random,
    choices: int,
    *,
    target_skill: str | None = None,
    overlay_id: str | None = None,
    overlays: Sequence[TemplateOverlay] | None = None,
) -> BuiltRound:
    eligible = list(lesson_pool(kind, target_skill, overlays=overlays, overlay_id=overlay_id))
    if not eligible:
        label = target_skill or "any skill"
        raise CannotBuild(f"no lesson teaching {label} can build a {kind} round")
    cap = MOST_LESSON if kind in ("detail", "new") else 2
    for _ in range(TRIES):
        ov, lesson = rng.choice(eligible)
        try:
            return _lesson_built_from_item(kind, ov, _derive_lesson_item(kind, lesson, rng), rng, min(choices, cap))
        except CannotBuild:
            continue
    raise CannotBuild(f"no lesson could build a clean {kind} round")


def build_lesson_body(
    mode: Mode,
    rng: random.Random,
    choices: int,
    *,
    overlay_id: str | None = None,
    overlays: Sequence[TemplateOverlay] | None = None,
) -> Body:
    """Build a legacy `Body` for `lesson_*_<skill>` replay in `rounds.py` via the native lesson overlay engine."""
    kind, skill = next(
        (k, s) for s in lessonmodes.skills() for k in lessonmodes.KINDS if lessonmodes.value(k, s) == mode.value
    )
    built = _build_lesson_built(
        cast("LessonRoundKind", kind),
        rng,
        choices,
        target_skill=skill,
        overlay_id=overlay_id,
        overlays=overlays,
    )
    return _built_to_legacy_body(built)


def _check_overlay_round(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    if key.get("kind") == "placement":
        raw_placement = response.get("placement")
        if not isinstance(raw_placement, dict):
            return Verdict(False, 0.0, reason="missing_placement")
        placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
        places_raw = cast("list[dict[str, Any]]", key.get("places", []))
        piece_ids = set(cast("list[str]", key.get("piece_ids", [])))
        if not set(placement) <= piece_ids or not set(placement.values()) <= {str(p["id"]) for p in places_raw}:
            return Verdict(False, 0.0, reason="unknown_piece_or_place")
        dummy = Round.model_validate(
            {
                "mode": Mode.GIVE,
                "version": 1,
                "content": {},
                "choices": 2,
                "seed": 0,
                "mechanic": Mechanic.GIVE_N,
                "skills": [],
                "prompt": "",
                "say": "",
                "pieces": [{"id": pid, "picture": pid, "word": pid} for pid in sorted(piece_ids)],
                "places": [
                    {
                        "id": str(p["id"]),
                        "picture": str(p["id"]),
                        "word": str(p["id"]),
                        "takes": list(cast("list[str]", p["takes"])),
                        "holds": int(p["holds"]),
                    }
                    for p in places_raw
                ],
            }
        )
        return Verdict(True, 1.0) if arranged_right(dummy, placement) else Verdict(False, 0.0, reason="wrong_place")
    chosen = _response_option(response)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _sample_overlay_responses(built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
    if key.get("kind") == "placement":
        placement: dict[str, str] = {}
        used: set[str] = set()
        for plc in built.places:
            limit = plc.holds if plc.holds is not None else len(plc.takes)
            chosen = [pid for pid in plc.takes if pid not in used][:limit]
            for pid in chosen:
                placement[pid] = plc.id
                used.add(pid)
        return SampleResponses(valid=({"placement": placement},), invalid=({"placement": {}},))
    answer = str(key.get("option", ""))
    return SampleResponses(valid=({"option_id": answer},), invalid=({"option_id": "__invalid__"},))


class OverlayExtensions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    overlay: OverlayBinding


class StoryOverlayParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    round_kind: StoryRoundKind
    overlay_id: str | None = None
    choices: int | None = None
    # The step's place on the kind's ladder (`_build_story_built`): a step of a two-tile kind sets it, since its tiles
    # do not say which step it is.
    top: int | None = None


class StoryOverlayGenerator:
    """Reusable generator for all 22 story `RoundTemplate`s backed by `TemplateOverlay(overlay_kind='story')`."""

    ref = "flashtap.story_overlay"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return StoryOverlayParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return OverlayExtensions

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"audio_respond", "sequence", "match_pairs", "sort"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match", "arrangement_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("StoryOverlayParams", params)
        return 2 if p.round_kind == "truefalse" else None

    def picture_refs(self, params: BaseModel, data: BaseModel) -> tuple[str, ...]:
        del data
        p = cast("StoryOverlayParams", params)
        if p.round_kind in ("order", "route", "cause", "scene"):
            return ()
        return (SPEAKER_ICON,)

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("StoryOverlayParams", params)
        choices = p.choices if p.choices is not None else (step.choices or 2)
        return _build_story_built(p.round_kind, rng, choices, top=p.top, overlay_id=p.overlay_id)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _check_overlay_round(key, response)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        return _sample_overlay_responses(built, key)


class LessonOverlayParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    round_kind: LessonRoundKind
    target_skill: str | None = None
    overlay_id: str | None = None
    choices: int | None = None


class LessonOverlayGenerator:
    """Reusable generator for the 4 spoken-lesson `RoundTemplate`s backed by `TemplateOverlay(overlay_kind='spoken_lesson')`."""

    ref = "flashtap.lesson_overlay"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return LessonOverlayParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return OverlayExtensions

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"audio_respond"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("LessonOverlayParams", params)
        return 2 if p.round_kind == "truefalse" else None

    def picture_refs(self, params: BaseModel, data: BaseModel) -> tuple[str, ...]:
        del params, data
        return (SPEAKER_ICON,)

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("LessonOverlayParams", params)
        choices = p.choices if p.choices is not None else (step.choices or 2)
        return _build_lesson_built(p.round_kind, rng, choices, target_skill=p.target_skill, overlay_id=p.overlay_id)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _check_overlay_round(key, response)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        return _sample_overlay_responses(built, key)


GENERATORS: tuple[Generator, ...] = (StoryOverlayGenerator(), LessonOverlayGenerator())

__all__ = [
    "DERIVE",
    "FEELING_FAMILIES",
    "FEELING_WRONG",
    "LESSON_TEMPLATE_IDS",
    "MOST_LESSON",
    "MOST_STORY",
    "ORDINALS",
    "OVERLAY_SOURCE_LESSON",
    "OVERLAY_SOURCE_STORY",
    "PICK_MOST",
    "LessonOverlayGenerator",
    "LessonOverlayParams",
    "StoryOverlayGenerator",
    "StoryOverlayParams",
    "build_lesson_body",
    "build_story_body",
    "clear_overlay_caches",
    "lesson_pool",
    "lesson_skills",
    "story_pool",
    "story_questions",
    "use_overlay_pool",
]
