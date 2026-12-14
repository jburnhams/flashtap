"""Things that go round (0.99.0, docs/cycles.md): the seasons and a living thing's life, from a pack's `[[cycles]]`
(`packs/science.toml`), over strata-react's `CycleWheel`. `science.earth.seasons` and `science.biology.life_cycles`.

The practice kinds are a ring: one card is fixed at the top (the seasons may start at any; a life starts where it begins)
and the learner puts the others in the order they follow, round the circle the way a clock goes. The ring is only how a
sequence is drawn: the places are the slots after the fixed card, in order, so the answer is judged as any sequence is
(`Round.ring`, which `mechanics.check` holds to that). The held-out forms ask the same knowledge as a word pick, "which
season comes after summer", with no ring drawn, so a learner who only learnt to arrange the cards is told from one who
knows what follows what.
"""

import random

from flashtap import content
from flashtap.content.model import card_id
from flashtap.kinds import Body
from flashtap.mechanics import Mode, Option, Piece, Place, RingPicture

ORDINALS = ("second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth")

MODES = frozenset({Mode.SEASONS_RING, Mode.LIFE_RING, Mode.SEASON_AFTER, Mode.STAGE_AFTER})
SEASONS = "science.earth.seasons"
LIFE = "science.biology.life_cycles"


_id = card_id


def _list(labels: list[str]) -> str:
    return ", ".join(labels[:-1]) + f" and {labels[-1]}"


def ring(cycle_id: str, rng: random.Random) -> Body:
    """The cycle as a ring to arrange: its fixed card at the top and the rest to put in order after it."""
    c = content.load().cycles[cycle_id]
    n = len(c.items)
    start = rng.randrange(n) if c.rotates else 0
    order = [c.items[(start + i) % n] for i in range(n)]
    pieces = [Piece(id=_id(w), picture=w, word=w) for w in order[1:]]
    rng.shuffle(pieces)
    return Body(
        prompt=f"Put {c.title.lower()} in order round the ring, starting with {order[0]}.",
        pieces=pieces,
        places=[
            Place(id=ORDINALS[i], picture="", word=ORDINALS[i], takes=[_id(w)], holds=1)
            for i, w in enumerate(order[1:])
        ],
        done_feedback=f"Yes! {_list(order)}, and round again to {order[0]}.",
        ring=RingPicture(title=c.title, anchor=order[0], slots=n),
    )


def seasons_ring(rng: random.Random, choices: int) -> Body:
    return ring("cycle.seasons", rng)


def life_ring(rng: random.Random, choices: int) -> Body:
    return ring(rng.choice(_lives()), rng)


def _lives() -> list[str]:
    return sorted(c.id for c in content.load().cycles.values() if c.skill == LIFE)


def _after(
    label: str,
    noun: str,
    answer: str,
    before: str | None,
    others: list[str],
    rng: random.Random,
    choices: int,
    within: str = "",
) -> Body:
    """Pick what follows `label`: the answer, the one just before it (the slip of a learner who has the ring backwards)
    and the rest, as many as `choices` asks for (two to four)."""
    wrong = ([before] if before is not None else []) + [o for o in others if o != before]
    seen = {_id(answer), _id(label)}
    kept: list[str] = []
    for w in wrong:
        if _id(w) not in seen:
            seen.add(_id(w))
            kept.append(w)
    question = f"Which {noun} comes after {label}?"
    if within:
        question = within + question[0].lower() + question[1:]
    shown = [answer, *kept[: max(1, min(choices, 4) - 1)]]
    rng.shuffle(shown)
    return Body(
        prompt=question,
        say=question,
        options=[
            Option(
                id=_id(w),
                picture=w,
                word=w,
                correct=w == answer,
                feedback="Yes!"
                if w == answer
                else (f"No, {w} comes before {label}." if w == before else f"No, that is not after {label}."),
                distractor="" if w == answer else ("backwards" if w == before else "not_next"),
                reveal=answer,
            )
            for w in shown
        ],
        answer=_id(answer),
        read_aloud=True,
    )


def season_after(rng: random.Random, choices: int) -> Body:
    items = content.load().cycles["cycle.seasons"].items
    n = len(items)
    i = rng.randrange(n)
    others = [
        items[(i + 2) % n],
        *[w for w in items if w not in (items[i], items[(i + 1) % n], items[(i - 1) % n], items[(i + 2) % n])],
    ]
    return _after(items[i], "season", items[(i + 1) % n], items[(i - 1) % n], others, rng, choices)


def stage_after(rng: random.Random, choices: int) -> Body:
    cycles = content.load().cycles
    c = cycles[rng.choice(_lives())]
    i = rng.randrange(
        len(c.items) - 1
    )  # the last stage is followed by the first only in a ring: a life is asked as a line
    here = [w for w in c.items if w not in (c.items[i], c.items[i + 1])]
    elsewhere = sorted({w for k in _lives() if k != c.id for w in cycles[k].items})
    rng.shuffle(elsewhere)
    # Named, because "egg" is in every life and a learner who knows the butterfly's would be marked wrong for its caterpillar
    return _after(
        c.items[i],
        "stage",
        c.items[i + 1],
        c.items[i - 1] if i > 0 else None,
        [*here, *elsewhere],
        rng,
        choices,
        within=f"In {c.title[0].lower() + c.title[1:]}, ",
    )
