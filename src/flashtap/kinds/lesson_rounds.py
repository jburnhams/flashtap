"""Rounds made from a lesson (0.104.0, docs/lessons.md): the round types `strata_python.lessons` derives from a lesson's claims,
wrong versions and examples, each a kind of round per skill over the pack `lessons-heard.toml`, crediting the skill the
lesson teaches.

The lesson is said first (never printed: the skill is listening to something true and keeping it), then the question; the answer
is a tap among a few phrases, as Hear a story and answer does:

- **Which did the lesson say** (`detail`): the claim among its wrong versions and the lesson's other claims.
- **True or not true** (`truefalse`): a sentence, the claim or its wrong version; tap True or False.
- **Fill the gap** (`gap`): the claim with its key word said as a short sound; tap the word.
- **Shown by a new example** (`new`, held out): an example the lesson never said, and which of its claims it shows. The same
  skill asked of something new, so a right tap is evidence the skill carries over.

The library derives the item, key and wrong answers, so the answer key cannot drift from the lesson; here an item is laid out for
the board. A lesson that cannot build a round type is left out of that kind's pool; a skill with none for a kind cannot build it
(`flashtap content check` says so before a round fails).
"""

import json
import random
from dataclasses import dataclass
from functools import cache

from strata_python import lessons as sl
from strata_python import readaloud
from strata_python.readaloud import CannotBuild, Item

from flashtap import content, lessonmodes
from flashtap.kinds import Body
from flashtap.mechanics import Mode, Option

MOST = 3  # the most answers to tap among
ITEM = {
    "detail": "detail",
    "truefalse": "truefalse",
    "gap": "gap",
    "new": "transfer",
}  # kind -> the library's round name
LISTEN = {
    "detail": "tap what it said",
    "truefalse": "tap true or false",
    "gap": "tap the missing word",
    "new": "tap what the example shows",
}

#: Every lesson kind: its `Mode`, as (kind, skill). Read from the pack's names, so it is the enum's own members.
MODES: dict[Mode, tuple[str, str]] = {
    Mode(lessonmodes.value(k, s)): (k, s) for s in lessonmodes.skills() for k in lessonmodes.KINDS
}
HELD_OUT = frozenset(m for m, (k, _) in MODES.items() if k == "new")


@dataclass(frozen=True)
class Taught:
    """A pack lesson with its model loaded: the text to say and the `Lesson` the library derives from."""

    id: str
    title: str
    lesson: sl.Lesson

    @property
    def said(self) -> str:
        return " ".join(s.text for s in self.lesson.sentences)


@cache
def taught(skill: str) -> tuple[Taught, ...]:
    """The lessons of the pack that teach this skill, in id order."""
    out = [
        Taught(p.id, p.title, readaloud.decode(sl.Lesson, json.loads(p.lesson), "lesson"))
        for p in sorted(content.load().lessons.values(), key=lambda p: p.id)
        if p.skill == skill
    ]
    return tuple(out)


def _derive(kind: str, t: Taught, rng: random.Random) -> Item:
    """One item of this round type from the lesson: a claim chosen by the seed, among those the library can build it for."""
    seed = rng.randrange(1 << 30)
    ids = [c.id for c in t.lesson.claims]
    rng.shuffle(ids)
    for claim in ids:
        try:
            if kind == "detail":
                return sl.detail_item(t.lesson, claim, seed=seed)
            if kind == "truefalse":
                return sl.true_false_item(t.lesson, claim, truth=rng.random() < 0.5)
            if kind == "gap":
                return sl.gap_item(t.lesson, claim, seed=seed)
            return sl.transfer_item(t.lesson, claim, seed=seed)
        except CannotBuild:
            continue
    raise CannotBuild(f"lesson {t.id} cannot build a {kind} round")


def pool(kind: str, skill: str) -> tuple[Taught, ...]:
    """The lessons of the skill that can build this round type (the seed only shuffles which claim)."""
    out: list[Taught] = []
    for t in taught(skill):
        try:
            _derive(kind, t, random.Random(0))  # noqa: S311  a fixed probe, not a secret
        except CannotBuild:
            continue
        out.append(t)
    return tuple(out)


def _body(kind: str, t: Taught, item: Item, rng: random.Random, choices: int) -> Body:
    right = {str(x) for x in item.key} if not isinstance(item.key, bool) else {"true" if item.key else "false"}
    answers = [c for c in item.cards if c.id in right]
    wrong = [c for c in item.cards if c.id not in right]
    if not answers or not wrong:
        raise CannotBuild(f"a {kind} round needs an answer and a wrong card")
    rng.shuffle(wrong)
    shown = [answers[0], *wrong[: max(1, min(choices, MOST, len(item.cards)) - 1)]]
    rng.shuffle(shown)
    if len({c.text for c in shown}) < len(shown):
        raise CannotBuild("two cards say the same")
    said = answers[0].text
    spoken = said.rstrip(".")
    ask = f"Is this true? {item.prompt}" if kind == "truefalse" else item.prompt
    return Body(
        prompt=f"Listen to the lesson, then {LISTEN[kind]}.",
        say=f"{t.said} {ask}",
        show="noto:speaker-high-volume",
        options=[
            Option(
                id=f"c{i}",
                picture=c.text,
                word=c.text,
                correct=c.id in right,
                feedback="Yes!" if c.id in right else f"No, it was {spoken}.",
                distractor="" if c.id in right else "lesson_wrong_answer",
                reveal=said,
            )
            for i, c in enumerate(shown)
        ],
        answer=f"c{next(i for i, c in enumerate(shown) if c.id in right)}",
        say_on_hover=True,
    )


TRIES = 40  # draws of a lesson and an item before a round gives up


def build(mode: Mode, rng: random.Random, choices: int) -> Body:
    kind, skill = MODES[mode]
    lessons = list(pool(kind, skill))
    if not lessons:
        raise CannotBuild(f"no lesson teaching {skill} can build a {kind} round: write one")
    for _ in range(TRIES):
        t = rng.choice(lessons)
        try:
            return _body(kind, t, _derive(kind, t, rng), rng, min(choices, MOST if kind in ("detail", "new") else 2))
        except CannotBuild:
            continue
    raise CannotBuild(f"no lesson teaching {skill} could build a clean {kind} round")
