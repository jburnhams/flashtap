"""Round builders grounded in live `strata-taxonomy` world facts and `strata_python.scene_questions`."""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Literal

from strata_python.clients.taxonomy import Concept, WorldFacts
from strata_python.scene import Node, Scene
from strata_python.scene_questions import Moment, Question, SpatialRelation, Telling

from flashtap import lexicon, worldfacts
from flashtap.english import with_article
from flashtap.kinds import Body
from flashtap.mechanics import Option


def _world_map(concepts: Mapping[str, Concept]) -> dict[str, WorldFacts]:
    return {c.name: c.world for c in concepts.values() if c.world is not None}


def compare_world_fact(
    rng: random.Random,
    concepts: Mapping[str, Concept],
    *,
    about: Literal["size", "mass"] = "size",
    min_ratio: float = 2.0,
) -> Body | None:
    """Build a size (`bigger`/`smaller`) or movable-mass (`heavier`/`lighter`) choice round from live world facts."""
    pairs = (
        worldfacts.size_comparisons(concepts.values(), min_ratio=min_ratio)
        if about == "size"
        else worldfacts.mass_comparisons(concepts.values(), min_ratio=min_ratio)
    )
    if not pairs:
        return None
    pair = rng.choice(pairs)
    want_larger = rng.choice((True, False))
    value = ("bigger" if want_larger else "smaller") if about == "size" else ("heavier" if want_larger else "lighter")
    scene = Scene(
        nodes=(
            Node(id="item-a", type="object", at=(100, 100), props={"kind": pair.larger}),
            Node(id="item-b", type="object", at=(250, 100), props={"kind": pair.smaller}),
        )
    )
    world = _world_map(concepts)
    meanings = {c.name: c.meaning or c.name for c in concepts.values() if c.name in (pair.larger, pair.smaller)}
    meanings.setdefault("whole", "whole")
    telling = Telling(moments=(Moment(scene=scene),), meanings=meanings, world=world, min_ratio=min_ratio)
    q = Question(ask="compare", about=about, value=value, things=("item-a", "item-b"))
    winner_id = telling.answer(q)
    winner = pair.larger if winner_id == "item-a" else pair.smaller
    loser = pair.smaller if winner_id == "item-a" else pair.larger
    prompt = telling.text(q)
    known = {t.word: t.a for t in lexicon.words().all}
    a_winner, a_loser = (known.get(w) or with_article(w) for w in (winner, loser))
    said = f"{a_winner[0].upper()}{a_winner[1:]} is {value} than {a_loser}."
    options = [
        Option(
            id=winner,
            picture=winner,
            word=winner,
            correct=True,
            feedback=f"Yes! In real life, {a_winner} is {value} than {a_loser}.",
            reveal=said,
        ),
        Option(
            id=loser,
            picture=loser,
            word=loser,
            correct=False,
            feedback=f"Not quite: {a_winner} is {value} than {a_loser}.",
        ),
    ]
    rng.shuffle(options)
    return Body(prompt=prompt, options=options)


def ask_scene_question(
    concepts: Mapping[str, Concept],
    moments: tuple[Moment, ...],
    question: Question,
    *,
    extra_meanings: Mapping[str, str] | None = None,
) -> Body | None:
    """Validate and build a choice round for an affordance, spatial-relation, or occluded scene question."""
    world = _world_map(concepts)
    meanings = {c.name: c.meaning or c.name for c in concepts.values()}
    if extra_meanings:
        meanings |= extra_meanings
    # Ensure every word visible in the scene moments has an entry so Telling validates cleanly.
    for m in moments:
        for node in m.things().values():
            kind = node.props["kind"]
            meanings.setdefault(kind, kind)
            meanings.setdefault("whole", "whole")
            if state := node.props.get("state"):
                meanings.setdefault(str(state), str(state))
        for show in m.shows.values():
            for val in show.values():
                if val:
                    meanings.setdefault(val, val)
    if question.ask not in ("which", "compare"):
        return None
    telling = Telling(moments=moments, meanings=meanings, world=world)
    if telling.problem(question) is not None:
        return None
    right_id = telling.answer(question)
    idx = len(moments) - 1 if question.moment < 0 else question.moment
    moment = moments[idx]
    things = moment.things()
    options: list[Option] = []
    for ident, node in things.items():
        kind = node.props["kind"]
        if question.kind is not None and kind != question.kind:
            continue
        shown = moment.shows.get(ident, {})
        state = str(shown.get("state") or node.props.get("state") or "")
        colour = str(shown.get("colour") or node.props.get("colour") or "")
        desc = ", ".join(part for part in (state, colour) if part)
        caption = ", ".join(
            part for attr, part in (("state", state), ("colour", colour)) if part and question.about != attr
        )
        word = f"{desc} {kind}".strip()
        options.append(
            Option(
                id=ident,
                picture=str(node.props.get("art") or kind),
                word=word,
                caption=caption,
                correct=(ident == right_id),
                feedback="Yes!" if ident == right_id else "Look closely at the picture.",
            )
        )
    return Body(prompt=telling.text(question), options=options)


__all__ = ["SpatialRelation", "ask_scene_question", "compare_world_fact"]
