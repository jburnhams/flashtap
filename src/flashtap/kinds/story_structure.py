"""Rounds made from a story's structure (0.90.0, docs/stories.md "Structure readings"): the nine round types
strata-python derives from a read story (`strata_python.stories.rounds`), each a kind of round over the pack's stories that
carry a reading (`PackStory.structure`). Credits `language.listening.story`, as Hear a story and answer does.

The story is said first (never printed: the skill is listening), then the question; the answer is a tap or an
arrangement, by the round type's interaction:

- **tap one** (`first`, `who`, `count`, `compare`, `truefalse`): `Mechanic.AUDIO_RESPOND` over short phrases, as Hear a
  story and answer does. The phrases say themselves on hover, never in turn, which would cut the story short.
- **put in order** (`order`, `route`): `Mechanic.SEQUENCE`, the events or places as cards to put first, second, third...
- **match** (`cause`): `Mechanic.MATCH_PAIRS`, each cause onto what it made happen.
- **place** (`scene`): `Mechanic.SORT`, each thing onto the place the story put it.

The library derives the item, key and wrong answers from the reading, so the answer key cannot drift from the story;
here an item is only laid out for the board. A story that cannot build a round type (no counts, no causes) is left out
of that kind's pool, and a pack with no story for a kind means the kind cannot be built (`flashtap content check` says
so before a round fails).
"""

import json
import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any

from strata_python.stories import Story, structure_story
from strata_python.stories.rounds import (
    CannotBuild,
    Card,
    Item,
    cause_item,
    compare_item,
    count_item,
    first_item,
    order_item,
    route_item,
    scene_item,
    true_false_item,
    who_item,
)

from flashtap import content
from flashtap.content.model import PackStory
from flashtap.kinds import Body
from flashtap.mechanics import Mode, Option, Piece, Place

MOST = 3  # the most answers to tap among, as Hear a story and answer offers
ORDINALS = ("first", "second", "third", "fourth", "fifth")
PICK_MOST = 4  # the library gives `who` up to four, `count` four


@dataclass(frozen=True)
class Told:
    """A pack story with its reading loaded: the text to say and the `Story` the library derives from."""

    pack: PackStory
    story: Story


@cache
def told() -> tuple[Told, ...]:
    """Every story in the pack that carries a reading, in id order."""
    out: list[Told] = []
    for p in sorted(content.load().stories.values(), key=lambda s: s.id):
        if p.structure:
            reading: dict[str, Any] = json.loads(p.structure)
            out.append(Told(p, structure_story({"title": p.title, "paragraphs": list(p.paragraphs)}, reading, id=p.id)))
    return tuple(out)


Derive = Callable[[Story, random.Random, int], Item]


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
    return scene_item(story)


def _count(story: Story, rng: random.Random, n: int) -> Item:
    return count_item(story, seed=rng.randrange(1 << 30))


def _compare(story: Story, rng: random.Random, n: int) -> Item:
    return compare_item(story)


def _who(story: Story, rng: random.Random, n: int) -> Item:
    return who_item(story)


def _cause(story: Story, rng: random.Random, n: int) -> Item:
    return cause_item(story, seed=rng.randrange(1 << 30))


def _truefalse(story: Story, rng: random.Random, n: int) -> Item:
    return true_false_item(story, truth=rng.random() < 0.5)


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
}


@cache
def pool(kind: str) -> tuple[Told, ...]:
    """The stories that can build this round type (at least one derivation must succeed; the seed only shuffles)."""
    out: list[Told] = []
    for t in told():
        try:
            DERIVE[kind](t.story, random.Random(0), 4)  # noqa: S311  a fixed probe, not a secret
        except CannotBuild:
            continue
        out.append(t)
    return tuple(out)


def _pick(kind: str, rng: random.Random, n: int) -> tuple[Told, Item]:
    stories = pool(kind)
    if not stories:
        raise CannotBuild(f"no story in the pack can build a {kind} round: describe and export some")
    t = rng.choice(stories)
    return t, DERIVE[kind](t.story, rng, n)


def _key_ids(item: Item) -> set[str]:
    k = item.key
    if isinstance(k, bool):
        return {"true" if k else "false"}
    if isinstance(k, int):
        return {str(k)}
    return {str(x) for x in k}


def _said(t: Told, item: Item) -> str:
    return f"{' '.join(t.pack.paragraphs)} {item.prompt}"


def _tap(kind: str, rng: random.Random, choices: int, listen: str) -> Body:
    t, item = _pick(kind, rng, 4)
    right = _key_ids(item)
    answers = [c for c in item.cards if c.id in right]
    wrong = [c for c in item.cards if c.id not in right]
    rng.shuffle(wrong)
    shown = [answers[0], *wrong[: max(1, min(choices, PICK_MOST, len(item.cards)) - 1)]]
    rng.shuffle(shown)
    said = answers[0].text
    return Body(
        prompt=f"Listen to the story, then {listen}.",
        say=_said(t, item),
        show="noto:speaker-high-volume",
        options=[
            Option(
                id=f"c{i}",
                picture=c.text,
                word=c.text,
                correct=c.id in right,
                feedback="Yes!" if c.id in right else f"No, it was {said}.",
                distractor="" if c.id in right else "story_wrong_answer",
                reveal=said,
            )
            for i, c in enumerate(shown)
        ],
        answer=f"c{next(i for i, c in enumerate(shown) if c.id in right)}",
        say_on_hover=True,
    )


def first(rng: random.Random, choices: int) -> Body:
    return _tap("first", rng, 2, "tap what happened first")


def who(rng: random.Random, choices: int) -> Body:
    return _tap("who", rng, min(choices, 2), "tap who it was")


def count(rng: random.Random, choices: int) -> Body:
    return _tap("count", rng, choices, "tap how many")


def compare(rng: random.Random, choices: int) -> Body:
    return _tap("compare", rng, 2, "tap which there were more of")


def truefalse(rng: random.Random, choices: int) -> Body:
    return _tap("truefalse", rng, 2, "tap true or false")


def _piece(c: Card) -> Piece:
    return Piece(id=c.id, picture=c.text, word=c.text)


def _arranged(t: Told, item: Item, listen: str, places: list[Place], pieces: list[Piece], done: str) -> Body:
    return Body(
        prompt=f"Listen to the story, then {listen}.",
        say=_said(t, item),
        pieces=pieces,
        places=places,
        done_feedback=done,
        say_on_hover=True,
    )


def _in_order(kind: str, rng: random.Random, choices: int, listen: str, done: str) -> Body:
    t, item = _pick(kind, rng, max(3, min(len(ORDINALS), choices)))
    by_id = {c.id: c for c in item.cards}
    key = [str(k) for k in item.key]
    return _arranged(
        t,
        item,
        listen,
        [Place(id=w, picture="", word=w, takes=[k], holds=1) for w, k in zip(ORDINALS, key, strict=False)],
        [_piece(c) for c in item.cards],
        f"{done} {', then '.join(by_id[k].text for k in key)}.",
    )


def order(rng: random.Random, choices: int) -> Body:
    return _in_order("order", rng, choices, "put what happened in order", "Yes! First")


def route(rng: random.Random, choices: int) -> Body:
    return _in_order("route", rng, choices, "put the places in the order they went", "Yes! They went")


def cause(rng: random.Random, choices: int) -> Body:
    t, item = _pick("cause", rng, 4)
    pairs = [(str(a), str(b)) for a, b in item.key][: max(2, min(choices, len(item.key)))]
    causes = {c.id: c for c in item.cards}
    effects = {c.id: c for c in item.targets}
    pieces = [_piece(causes[a]) for a, _ in pairs]
    rng.shuffle(pieces)
    return _arranged(
        t,
        item,
        "match each cause to what it made happen",
        [Place(id=b, picture=effects[b].text, word=effects[b].text, takes=[a], holds=1) for a, b in pairs],
        pieces,
        "Yes! Each one is with what it made happen.",
    )


def scene(rng: random.Random, choices: int) -> Body:
    t, item = _pick("scene", rng, 4)
    key: dict[str, str] = {str(a): str(b) for a, b in dict(item.key).items()}
    things = list(item.cards)[: max(2, min(choices, len(item.cards)))]
    keep = {c.id for c in things}
    targets = [c for c in item.targets if any(key[i] == c.id for i in keep)]
    pieces = [_piece(c) for c in things]
    rng.shuffle(pieces)
    return _arranged(
        t,
        item,
        "put each thing where the story put it",
        [
            Place(
                id=g.id,
                picture=g.text,
                word=g.text,
                takes=[i for i in keep if key[i] == g.id],
                holds=sum(key[i] == g.id for i in keep),
            )
            for g in targets
        ],
        pieces,
        "Yes! Every thing is where the story put it.",
    )


def without_stories() -> frozenset[Mode]:
    """The story-structure kinds no story in the pack can build yet, so Mixed and the engine never reach them."""
    return frozenset(Mode(f"story_{kind}") for kind in DERIVE if not pool(kind))
