"""Rounds made from a story's structure (0.90.0, docs/stories.md "Structure readings"): the round types
strata-python derives from a read story (`strata_python.stories.rounds`), each a kind of round over the pack's stories that
carry a reading (`PackStory.structure`). Credits `language.listening.story`, as Hear a story and answer does; the sum
(`story_sum`, 0.96.0) credits `maths.calculation.add` first and the story second, and the difference
(`story_difference`, 0.97.0) `maths.calculation.subtract` first.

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

import dataclasses
import json
import random
from collections import Counter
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
    if len(item.key) > n:
        # The first `n` places the story went to, in order (the level's size): a story that visits four or five places
        # was giving a learner on "3 places" all four or five to hold and order (the owner, 2026-12-15: "way too hard").
        keep = tuple(item.key[:n])
        item = dataclasses.replace(item, key=keep, cards=tuple(c for c in item.cards if c.id in set(keep)))
    if len(item.key) > len(ORDINALS):
        raise CannotBuild(f"{len(item.key)} places are more than the board has ordinals for")
    return item


def _scene(story: Story, rng: random.Random, n: int) -> Item:
    """The library refuses a story in which a thing is placed in two places (a mouse that moves from the chair to the
    bed). Such a thing has no one answer, so the board leaves it out and keeps the things the story placed once."""
    count = Counter(r.a for r in story.relations if r.kind in ("position", "contains"))
    once = tuple(r for r in story.relations if r.kind not in ("position", "contains") or count[r.a] == 1)
    return scene_item(dataclasses.replace(story, relations=once))


def _count(story: Story, rng: random.Random, n: int) -> Item:
    return count_item(story, seed=rng.randrange(1 << 30))


def _compare(story: Story, rng: random.Random, n: int) -> Item:
    return compare_item(story)


def _who(story: Story, rng: random.Random, n: int) -> Item:
    """Who did it: an event's caption with its actor's name taken out ("Nell puts a parcel on the bench" is "Who puts a
    parcel on the bench?"). The library's own prompt joins the action to the object, which reads badly aloud
    ("Who puts down parcel?")."""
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
    """(true sentence, false sentence, evidence) for each fact that has a wrong answer. A wrong answer that is a whole
    sentence is the false statement itself; a phrase replaces the fact's first `must_say` phrase. (The library's own
    composition swaps the phrase for the seed, which doubles the words when the seed is a whole sentence.)"""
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
    # a false statement that has a fact of the story inside it ("Only Mo has five socks.") is half true: leave it out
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
    """What was done about a problem: the library's problem event said, then the event that mended it among others."""
    return problem_fix_item(story, seed=rng.randrange(1 << 30))


def _change(story: Story, rng: random.Random, n: int) -> Item:
    """Then and now: how a thing was, and how it came to be."""
    return change_item(story, seed=rng.randrange(1 << 30))


# Words a child of four to seven knows for a feeling, by the family each belongs to: a wrong card is never of the right
# word's family ("glad" is not a wrong answer for "happy").
FEELING_FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"happy", "glad", "pleased", "proud", "excited", "cheerful", "joyful", "delighted"}),
    frozenset({"sad", "unhappy", "upset", "lonely", "disappointed", "miserable"}),
    frozenset({"cross", "angry", "grumpy", "mad", "furious"}),
    frozenset({"scared", "afraid", "frightened", "worried", "nervous", "anxious"}),
    frozenset({"tired", "sleepy"}),
    frozenset({"surprised", "amazed"}),
)
FEELING_WRONG = ("happy", "sad", "cross", "scared", "tired", "surprised")  # what a wrong card may say


def _feelings(story: Story, rng: random.Random, n: int) -> Item:
    """How a character felt: a feeling the reading ties to one character, who has just that one in the story (a character
    who is sad and then glad has no one answer). The wrong cards are feelings of other families."""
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


def _words(text: str) -> set[str]:
    return {w.strip(".,!?;:\"'()").lower() for w in text.split()}


def _notin(story: Story, rng: random.Random, n: int) -> Item:
    """Which one was not in the story: a thing or a character it never names, among ones it does. The odd one comes from
    another story of the pack and is of the same kind, and none of its words is said in this story."""
    text = " ".join(s.text for s in story.sentences).lower()
    said = _words(text)
    own = [
        e for e in story.entities if e.kind in ("object", "character") and _words(e.name) and _words(e.name) <= said
    ]  # said as whole words, not only read or part of another word
    kinds = sorted({e.kind for e in own if sum(x.kind == e.kind for x in own) >= 2}, key=str)
    if not kinds:
        raise CannotBuild("needs two things of one kind that the story names")
    kind = rng.choice(kinds)
    inside = [e for e in own if e.kind == kind]
    names = {e.name.lower() for e in story.entities}
    outside = sorted(
        {
            e.name
            for t in told()
            if t.story.id != story.id
            for e in t.story.entities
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
    """What happened right after an event: the next event's caption among captions of the story's other events."""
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
    "notin": _notin,
    "next": _next,
    "problem_fix": _problem_fix,
    "change": _change,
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
    order = list(stories)
    rng.shuffle(order)
    for t in order:  # the probe in `pool` is one seed: a story that fails this one gives way to the next
        try:
            return t, DERIVE[kind](t.story, rng, n)
        except CannotBuild:
            continue
    raise CannotBuild(f"no story in the pack could build this {kind} round")


TRIES = 40  # draws of a story and an item before a round gives up (a pack's 45 stories leave plenty that are clean)


def _clean(kind: str, rng: random.Random, n: int, make: Callable[[Told, Item], Body]) -> Body:
    """A round from the first story whose item makes a valid body: a story may word two cards, effects or places alike
    (two cards that say "the dog"), which a round cannot show as two options, so that draw gives way to the next."""
    for _ in range(TRIES):
        try:
            t, item = _pick(kind, rng, n)  # a draw that finds no story gives way too: the next draw has other seeds
            return make(t, item)
        except CannotBuild:
            continue
    raise CannotBuild(f"no story in the pack could build a clean {kind} round")


def _key_ids(item: Item) -> set[str]:
    k = item.key
    if isinstance(k, bool):
        return {"true" if k else "false"}
    if isinstance(k, int):
        return {str(k)}
    return {str(x) for x in k}


def _said(t: Told, item: Item) -> str:
    if item.round == "fix":  # the story, then again with one sentence changed (the item carries that second telling):
        # without the first the learner has nothing to hold the change against and can only guess
        return f"{' '.join(t.pack.paragraphs)} Now listen again. {item.prompt}"
    return f"{' '.join(t.pack.paragraphs)} {item.prompt}"


def _tap(kind: str, rng: random.Random, choices: int, listen: str) -> Body:
    return _clean(kind, rng, 4, lambda t, item: _tap_body(kind, t, item, rng, choices, listen))


def _tap_body(kind: str, t: Told, item: Item, rng: random.Random, choices: int, listen: str) -> Body:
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
    spoken = said.rstrip(".")  # "No, it was X." must not end in two stops when the card is a whole sentence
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
                feedback="Yes!" if c.id in right else f"No, it was {spoken}.",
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


def gap(rng: random.Random, choices: int) -> Body:
    return _tap("gap", rng, 2, "tap the missing word")


def fix(rng: random.Random, choices: int) -> Body:
    return _tap("fix", rng, 2, "tap the sentence that is wrong")


def clue(rng: random.Random, choices: int) -> Body:
    return _tap("clue", rng, min(choices, 3), "tap the sentence that says it")


def altogether(rng: random.Random, choices: int) -> Body:
    return _tap("sum", rng, choices, "tap how many altogether")


def how_many_more(rng: random.Random, choices: int) -> Body:
    return _tap("difference", rng, choices, "tap how many more")


def feelings(rng: random.Random, choices: int) -> Body:
    return _tap("feelings", rng, min(choices, 3), "tap how they feel")


def notin(rng: random.Random, choices: int) -> Body:
    return _tap("notin", rng, min(choices, 3), "tap the one that was not in it")


def next_event(rng: random.Random, choices: int) -> Body:
    return _tap("next", rng, min(choices, 3), "tap what happened next")


def problem_fix(rng: random.Random, choices: int) -> Body:
    return _tap(
        "problem_fix", rng, 2, "tap what they did about it"
    )  # a story may have only one other event to be wrong


def change(rng: random.Random, choices: int) -> Body:
    return _tap("change", rng, 2, "tap how it is now")


def ordinal(rng: random.Random, choices: int) -> Body:
    return _tap("ordinal", rng, 2, "tap what happened")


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
    def make(t: Told, item: Item) -> Body:
        by_id = {c.id: c for c in item.cards}
        if len({c.text.strip().lower() for c in item.cards}) < len(item.cards):
            raise CannotBuild("two cards say the same")  # a round cannot show them as two pieces
        key = [str(k) for k in item.key]
        return _arranged(
            t,
            item,
            listen,
            [Place(id=w, picture="", word=w, takes=[k], holds=1) for w, k in zip(ORDINALS, key, strict=False)],
            [_piece(c) for c in item.cards],
            f"{done} {', then '.join(by_id[k].text for k in key)}.",
        )

    return _clean(kind, rng, max(3, min(len(ORDINALS), choices)), make)


def order(rng: random.Random, choices: int) -> Body:
    return _in_order("order", rng, choices, "put what happened in order", "Yes! First")


def route(rng: random.Random, choices: int) -> Body:
    return _in_order("route", rng, choices, "put the places in the order they went", "Yes! They went")


def cause(rng: random.Random, choices: int) -> Body:
    return _clean("cause", rng, 4, lambda t, item: _cause_body(t, item, rng, choices))


def _cause_body(t: Told, item: Item, rng: random.Random, choices: int) -> Body:
    pairs: list[tuple[str, str]] = []
    for a, b in item.key:  # a place and a piece are each one id: a cause or an effect shared by two pairs is used once
        if all(str(a) != x and str(b) != y for x, y in pairs):
            pairs.append((str(a), str(b)))
    if len(pairs) < 2:
        raise CannotBuild("needs two cause and effect pairs with different causes and effects")
    pairs = pairs[: max(2, min(choices, len(pairs)))]
    causes = {c.id: c for c in item.cards}
    effects = {c.id: c for c in item.targets}
    if len({effects[b].text for _, b in pairs}) < len(pairs) or len({causes[a].text for a, _ in pairs}) < len(pairs):
        raise CannotBuild("two causes or two effects say the same")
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
    return _clean("scene", rng, 4, lambda t, item: _scene_body(t, item, rng, choices))


def _scene_body(t: Told, item: Item, rng: random.Random, choices: int) -> Body:
    key: dict[str, str] = {str(a): str(b) for a, b in dict(item.key).items()}
    things = list(item.cards)[: max(2, min(choices, len(item.cards)))]
    keep = {c.id for c in things}
    targets = [c for c in item.targets if any(key[i] == c.id for i in keep)]
    homes: dict[str, set[str]] = {}
    for c in things:  # things that look the same may share a place (the round allows it), never two places
        homes.setdefault(c.text, set()).add(key[c.id])
    if any(len(h) > 1 for h in homes.values()) or len({g.text for g in targets}) < len(targets):
        raise CannotBuild("two things that look the same belong in different places, or two places say the same")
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
                takes=[c.id for c in things if key[c.id] == g.id],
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
