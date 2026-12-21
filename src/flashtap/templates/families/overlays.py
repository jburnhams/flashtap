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
from strata_python.stories.rounds import (
    CannotBuild,
    Card,
    Item,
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
    CurriculumSpec,
    EmptyModel,
    Generator,
    GeneratorSpec,
    IconRef,
    InputBinding,
    ManualChoices,
    MechanicsSpec,
    RoundTemplate,
    SampleResponses,
    SchedulingSpec,
    SkillLink,
    Step,
    StepAids,
    StimulusSpec,
    VerificationContext,
    Wording,
)
from strata_python.templates.overlay import OverlayBinding, TemplateOverlay

from flashtap import lessonmodes, rounds
from flashtap.kinds import Body
from flashtap.learners.store import arranged_right
from flashtap.mechanics import Mechanic, Mode, Option, Piece, Place, QRole, Round
from flashtap.templates.overlays import (
    load_pack_overlays,
    normalize_overlay_id,
    overlay_to_lesson,
    overlay_to_story,
    pack_id_of,
)
from flashtap.templates.registry import strip_icon_prefix
from flashtap.templates.seed import canonical_skill, scaffolding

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
LESSON_TITLES: Mapping[LessonRoundKind, tuple[str, str]] = {
    "detail": ("Which did the lesson say", "Hear a short lesson and tap what it said"),
    "truefalse": ("True or not true", "Hear a short lesson and a sentence, and tap true or false"),
    "gap": ("The missing word", "Hear a short lesson and a sentence with a word missing, and tap the word"),
    "new": (
        "Shown by a new example",
        "Hear a short lesson and a new example, and tap what the lesson said that it shows",
    ),
}
LESSON_ICONS: Mapping[LessonRoundKind, str] = {
    "detail": "open-book",
    "truefalse": "check-mark-button",
    "gap": "memo",
    "new": "light-bulb",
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


@cache
def _default_story_cache() -> _StoryPoolCache:
    return _StoryPoolCache(load_pack_overlays()[0])


@cache
def _default_lesson_cache() -> _LessonPoolCache:
    return _LessonPoolCache(load_pack_overlays()[1])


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


def _active_story_cache(override: Sequence[TemplateOverlay] | None = None) -> _StoryPoolCache:
    if override is not None:
        return _StoryPoolCache(override)
    scoped = _STORY_POOL_VAR.get()
    return scoped if scoped is not None else _default_story_cache()


def _active_lesson_cache(override: Sequence[TemplateOverlay] | None = None) -> _LessonPoolCache:
    if override is not None:
        return _LessonPoolCache(override)
    scoped = _LESSON_POOL_VAR.get()
    return scoped if scoped is not None else _default_lesson_cache()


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
    return compare_item(story)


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
    return [o for o in out if not any(f in o[1] for f in facts)]


def _truefalse(story: Story, rng: random.Random, n: int) -> Item:
    options = _statements(story)
    if not options:
        raise CannotBuild("needs a fact with a wrong answer to say")
    true, false, evidence = rng.choice(options)
    truth = rng.random() < 0.5
    return Item("truefalse", true if truth else false, (Card("true", "True"), Card("false", "False")), truth, evidence)


def _gap(story: Story, rng: random.Random, n: int) -> Item:
    return gap_item(story, seed=rng.randrange(1 << 30))


def _fix(story: Story, rng: random.Random, n: int) -> Item:
    return fix_item(story, seed=rng.randrange(1 << 30))


def _clue(story: Story, rng: random.Random, n: int) -> Item:
    return clue_item(story, seed=rng.randrange(1 << 30))


def _ordinal(story: Story, rng: random.Random, n: int) -> Item:
    return ordinal_item(story, seed=rng.randrange(1 << 30))


def _sum(story: Story, rng: random.Random, n: int) -> Item:
    return sum_item(story, seed=rng.randrange(1 << 30))


def _difference(story: Story, rng: random.Random, n: int) -> Item:
    return difference_item(story, seed=rng.randrange(1 << 30))


def _problem_fix(story: Story, rng: random.Random, n: int) -> Item:
    return problem_fix_item(story, seed=rng.randrange(1 << 30))


def _change(story: Story, rng: random.Random, n: int) -> Item:
    return change_item(story, seed=rng.randrange(1 << 30))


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
    wrong = [w for w in FEELING_WRONG if w not in family and not any(w in f and word in f for f in FEELING_FAMILIES)]
    rng.shuffle(wrong)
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
    k = rng.randrange(len(events) - 1)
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

_STORY_MODES: dict[StoryRoundKind, Mode] = {
    "answer": Mode.STORY_ANSWER,
    "heard": Mode.STORY_HEARD,
    "first": Mode.STORY_FIRST,
    "who": Mode.STORY_WHO,
    "truefalse": Mode.STORY_TRUEFALSE,
    "gap": Mode.STORY_GAP,
    "fix": Mode.STORY_FIX,
    "clue": Mode.STORY_CLUE,
    "ordinal": Mode.STORY_ORDINAL,
    "sum": Mode.STORY_SUM,
    "difference": Mode.STORY_DIFFERENCE,
    "feelings": Mode.STORY_FEELINGS,
    "notin": Mode.STORY_NOTIN,
    "next": Mode.STORY_NEXT,
    "problem_fix": Mode.STORY_PROBLEM_FIX,
    "change": Mode.STORY_CHANGE,
    "count": Mode.STORY_COUNT,
    "compare": Mode.STORY_COMPARE,
    "order": Mode.STORY_ORDER,
    "route": Mode.STORY_ROUTE,
    "cause": Mode.STORY_CAUSE,
    "scene": Mode.STORY_SCENE,
}

_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}


def _derive_story_item(kind: str, story: Story, rng: random.Random, n: int, peers: Sequence[Story]) -> Item:
    if kind == "notin":
        return _notin(story, rng, n, peers=peers)
    return DERIVE[kind](story, rng, n)


def story_questions(overlays: Sequence[TemplateOverlay] | None = None) -> tuple[tuple[TemplateOverlay, Any], ...]:
    """Every `detail` question across the active story overlays, sorted by `(pack_id, question_id)`."""
    return _active_story_cache(overlays).questions()


def story_pool(kind: str) -> tuple[tuple[TemplateOverlay, Story], ...]:
    """Pack-level story pool for `kind` (mirrors legacy `story_structure.pool`)."""
    return _default_story_cache().pool(kind)


def story_without_stories() -> frozenset[Mode]:
    """Any story-structure mode with zero eligible overlays in the shipped pack."""
    return frozenset(Mode(f"story_{kind}") for kind in DERIVE if not story_pool(kind))


def _key_ids(item: Item) -> set[str]:
    k = item.key
    if isinstance(k, bool):
        return {"true" if k else "false"}
    if isinstance(k, int):
        return {str(k)}
    return {str(x) for x in k}


def _said_item(overlay: TemplateOverlay, item: Item) -> str:
    base = _said_text(overlay)
    if item.round == "fix":
        return f"{base} Now listen again. {item.prompt}"
    return f"{base} {item.prompt}"


def _build_answer(
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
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
    ov, q = rng.choice(fits)
    key_id = q.key[0]
    key_choice = next(c for c in q.choices if c.id == key_id)
    wrong = [c.text for c in q.choices if c.id != key_id]
    rng.shuffle(wrong)
    shown = [key_choice.text, *wrong[: max(1, min(choices, len(q.choices)) - 1)]]
    rng.shuffle(shown)
    answer_id = f"c{shown.index(key_choice.text)}"
    options = tuple(
        BuiltOption(
            id=f"c{i}",
            label=text,
            word=text,
            picture=None,
            correct=text == key_choice.text,
            feedback="Yes!" if text == key_choice.text else f"No, it was {key_choice.text}.",
            distractor=None if text == key_choice.text else "story_wrong_answer",
            reveal=key_choice.text,
        )
        for i, text in enumerate(shown)
    )
    return BuiltRound(
        prompt="Listen to the story, then tap the answer.",
        say=f"{_said_text(ov)} {q.prompt}",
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
    *,
    overlay_id: str | None = None,
) -> BuiltRound:
    ordered = cache_obj.ordered
    candidates = (
        [ov for ov in ordered if ov.id == normalize_overlay_id(overlay_id)] if overlay_id is not None else list(ordered)
    )
    if not candidates:
        raise CannotBuild("no story overlay available")
    ov = rng.choice(candidates)
    mine = list(cache_obj.sentences[ov.id])
    if not mine:
        raise CannotBuild(f"story {ov.id!r} has no sentences of 3+ words")
    answer = rng.choice(mine)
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
            feedback="Yes!" if text == answer else f"No, it was {answer}",
            distractor=None if text == answer else "other_story",
            reveal=answer,
        )
        for i, text in enumerate(shown)
    )
    return BuiltRound(
        prompt="Listen to the story, then tap what was in it.",
        say=f"{_said_text(ov)} Which of these was in the story?",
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


def _pick_structure(
    kind: str,
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    n: int,
    *,
    overlay_id: str | None = None,
) -> tuple[TemplateOverlay, Item]:
    pairs = cache_obj.pool(kind, overlay_id=overlay_id)
    if not pairs:
        raise CannotBuild(f"no story overlay can build a {kind} round")
    order = list(pairs)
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
    overlay_id: str | None = None,
) -> BuiltRound:
    for _ in range(TRIES):
        try:
            ov, item = _pick_structure(kind, cache_obj, rng, n, overlay_id=overlay_id)
            return make(ov, item)
        except CannotBuild:
            continue
    raise CannotBuild(f"no story overlay could build a clean {kind} round")


def _tap_built(kind: str, ov: TemplateOverlay, item: Item, rng: random.Random, choices: int) -> BuiltRound:
    right = _key_ids(item)
    answers = [c for c in item.cards if c.id in right]
    wrong = [c for c in item.cards if c.id not in right]
    if not answers or not wrong:
        raise CannotBuild(f"a {kind} round needs an answer and a wrong card")
    rng.shuffle(wrong)
    shown = [answers[0], *wrong[: max(1, min(choices, PICK_MOST, len(item.cards)) - 1)]]
    rng.shuffle(shown)
    if len({c.text for c in shown}) < len(shown):
        raise CannotBuild("two cards say the same")
    said = answers[0].text
    spoken = said.rstrip(".")
    answer_id = f"c{next(i for i, c in enumerate(shown) if c.id in right)}"
    options = tuple(
        BuiltOption(
            id=f"c{i}",
            label=c.text,
            word=c.text,
            picture=None,
            correct=c.id in right,
            feedback="Yes!" if c.id in right else f"No, it was {spoken}.",
            distractor=None if c.id in right else "story_wrong_answer",
            reveal=said,
        )
        for i, c in enumerate(shown)
    )
    return BuiltRound(
        prompt=f"Listen to the story, then {_LISTEN[kind]}.",
        say=_said_item(ov, item),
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
    *,
    overlay_id: str | None = None,
) -> BuiltRound:
    listen = "put what happened in order" if kind == "order" else "put the places in the order they went"
    done_prefix = "Yes! First" if kind == "order" else "Yes! They went"

    def make(ov: TemplateOverlay, item: Item) -> BuiltRound:
        by_id = {c.id: c for c in item.cards}
        if len({c.text.strip().lower() for c in item.cards}) < len(item.cards):
            raise CannotBuild("two cards say the same")
        key = [str(k) for k in item.key]
        places = tuple(
            BuiltPlace(id=w, label=w, word=w, picture=None, takes=(k,), holds=1)
            for w, k in zip(ORDINALS, key, strict=False)
        )
        pieces = tuple(BuiltPiece(id=c.id, label=c.text, word=c.text, picture=None) for c in item.cards)
        done = f"{done_prefix} {', then '.join(by_id[k].text for k in key)}."
        return _arranged_built("sequence", ov, item, listen, places, pieces, done)

    return _clean_structure(kind, cache_obj, rng, max(3, min(len(ORDINALS), choices)), make, overlay_id=overlay_id)


def _build_cause(
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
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

    return _clean_structure("cause", cache_obj, rng, 4, make, overlay_id=overlay_id)


def _build_scene(
    cache_obj: _StoryPoolCache,
    rng: random.Random,
    choices: int,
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

    return _clean_structure("scene", cache_obj, rng, 4, make, overlay_id=overlay_id)


def _build_story_built(
    kind: StoryRoundKind,
    rng: random.Random,
    choices: int,
    *,
    overlay_id: str | None = None,
    overlays: Sequence[TemplateOverlay] | None = None,
) -> BuiltRound:
    cache_obj = _active_story_cache(overlays)
    if kind == "answer":
        return _build_answer(cache_obj, rng, choices, overlay_id=overlay_id)
    if kind == "heard":
        return _build_heard(cache_obj, rng, choices, overlay_id=overlay_id)
    if kind in ("order", "route"):
        return _build_in_order(kind, cache_obj, rng, choices, overlay_id=overlay_id)
    if kind == "cause":
        return _build_cause(cache_obj, rng, choices, overlay_id=overlay_id)
    if kind == "scene":
        return _build_scene(cache_obj, rng, choices, overlay_id=overlay_id)
    eff_choices = min(choices, _MAX_TAP_CHOICES[kind])
    return _clean_structure(
        kind,
        cache_obj,
        rng,
        4,
        lambda ov, item: _tap_built(kind, ov, item, rng, eff_choices),
        overlay_id=overlay_id,
    )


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
        show="noto:speaker-high-volume",
        options=[
            Option(
                id=o.id,
                picture=o.word or o.label,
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
    overlay_id: str | None = None,
    overlays: Sequence[TemplateOverlay] | None = None,
) -> Body:
    """Build a legacy `Body` for `rounds.py` / `utility@1..61` replay via the native story overlay engine."""
    built = _build_story_built(kind, rng, choices, overlay_id=overlay_id, overlays=overlays)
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
    spoken = said.rstrip(".")
    ask = f"Is this true? {item.prompt}" if kind == "truefalse" else item.prompt
    answer_id = f"c{next(i for i, c in enumerate(shown) if c.id in right)}"
    options = tuple(
        BuiltOption(
            id=f"c{i}",
            label=c.text,
            word=c.text,
            picture=None,
            correct=c.id in right,
            feedback="Yes!" if c.id in right else f"No, it was {spoken}.",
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
        return _build_story_built(p.round_kind, rng, choices, overlay_id=p.overlay_id)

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


def build_story_template(mode: Mode) -> RoundTemplate:
    """Build one of the 22 native `flashtap.story_overlay@1` `RoundTemplate`s."""
    kind = cast("StoryRoundKind", mode.value.removeprefix("story_"))
    tpl = rounds.TEMPLATES[mode]
    is_arranged = kind in ("order", "route", "cause", "scene")
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    transfer_for = (canonical_skill(primary),) if tpl.held_out else ()
    total = len(tpl.levels)
    steps = tuple(
        Step(
            label=lv.says,
            scaffolding=scaffolding(idx, total, heard=lv.heard),
            choices=lv.choices,
            aids=StepAids(read_aloud=False, say_on_hover=True, hide_cue=lv.heard, worked_example=False),
            params={},
            traps=(),
        )
        for idx, lv in enumerate(tpl.levels)
    )
    binding = OverlayBinding(
        overlay_kind="story",
        round_kind=kind,
        required_affordances=_STORY_AFFORDANCES[kind],
        skill_mode="template_primary",
        requires_peer_pool=kind in ("heard", "notin"),
    )
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="transfer" if tpl.held_out else "practice",
        title=tpl.name,
        description=tpl.description,
        icon=IconRef(picture=strip_icon_prefix(rounds.PICTURES[mode]), look="early"),
        area="listening",
        curriculum=CurriculumSpec(
            skills=skills,
            dynamic_skills=False,
            scales=(),
            misconceptions=(),
            transfer_for=transfer_for,
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="none", prompt_modality="spoken_and_text"),
            interaction=tpl.mechanic.value,
            scoring="arrangement_match" if is_arranged else "option_match",
            option_renderer=None if is_arranged else "word_tile",
        ),
        inputs={"overlay": InputBinding(source="overlay:story")},
        generator=GeneratorSpec(ref="flashtap.story_overlay", version=1, params={"round_kind": kind}, data={}),
        wording=Wording(),
        steps=steps,
        scheduling=SchedulingSpec(
            manual_choices=None if is_arranged else ManualChoices(min=rounds.MIN_CHOICES, max=tpl.most),
        ),
        extensions={"overlay": binding.model_dump(mode="json")},
    )


def build_lesson_template(kind: LessonRoundKind) -> RoundTemplate:
    """Build one of the 4 reusable native `flashtap.lesson_overlay@1` `RoundTemplate`s (`dynamic_skills=True`)."""
    title, description = LESSON_TITLES[kind]
    is_transfer = kind == "new"
    choice_steps = (2, 3) if kind in ("detail", "new") else (2,)
    total = len(choice_steps)
    steps = tuple(
        Step(
            label=f"{n} to pick from",
            scaffolding=scaffolding(idx, total, heard=False),
            choices=n,
            aids=StepAids(read_aloud=False, say_on_hover=True, hide_cue=False, worked_example=False),
            params={},
            traps=(),
        )
        for idx, n in enumerate(choice_steps)
    )
    binding = OverlayBinding(
        overlay_kind="spoken_lesson",
        round_kind=kind,
        required_affordances=("transfer" if kind == "new" else kind,),
        skill_mode="overlay_primary",
        requires_peer_pool=False,
    )
    most = MOST_LESSON if kind in ("detail", "new") else 2
    return RoundTemplate(
        schema_version=1,
        id=f"lesson_{kind}",
        role="transfer" if is_transfer else "practice",
        title=title,
        description=description,
        icon=IconRef(picture=LESSON_ICONS[kind], look="early"),
        area="lessons",
        curriculum=CurriculumSpec(
            skills=(),
            dynamic_skills=True,
            scales=(),
            misconceptions=(),
            transfer_for=(),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="none", prompt_modality="spoken_and_text"),
            interaction="audio_respond",
            scoring="option_match",
            option_renderer="word_tile",
        ),
        inputs={"overlay": InputBinding(source="overlay:spoken_lesson")},
        generator=GeneratorSpec(ref="flashtap.lesson_overlay", version=1, params={"round_kind": kind}, data={}),
        wording=Wording(),
        steps=steps,
        scheduling=SchedulingSpec(
            band_override="L0.2",
            manual_choices=ManualChoices(min=rounds.MIN_CHOICES, max=most),
        ),
        extensions={"overlay": binding.model_dump(mode="json")},
    )


GENERATORS: tuple[Generator, ...] = (StoryOverlayGenerator(), LessonOverlayGenerator())
STORY_BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = dict.fromkeys(_STORY_MODES.values(), build_story_template)
LESSON_BUILDERS: dict[str, Callable[[], RoundTemplate]] = {
    f"lesson_{k}": (lambda kind=k: build_lesson_template(kind)) for k in ("detail", "truefalse", "gap", "new")
}

__all__ = [
    "DERIVE",
    "FEELING_FAMILIES",
    "FEELING_WRONG",
    "LESSON_BUILDERS",
    "LESSON_TEMPLATE_IDS",
    "MOST_LESSON",
    "MOST_STORY",
    "ORDINALS",
    "PICK_MOST",
    "STORY_BUILDERS",
    "LessonOverlayGenerator",
    "LessonOverlayParams",
    "StoryOverlayGenerator",
    "StoryOverlayParams",
    "build_lesson_body",
    "build_lesson_template",
    "build_story_body",
    "build_story_template",
    "lesson_pool",
    "lesson_skills",
    "story_pool",
    "story_questions",
    "story_without_stories",
    "use_overlay_pool",
]
