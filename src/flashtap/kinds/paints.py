"""Mixing paints (0.101.0, docs/explore.md): two paints in, one colour out, over strata-react's `ColourMixer`. The research
graph's `art.techniques.colour_mixing` ("mix colours and name primary and secondary colours").

- **Mix two paints** (`mix_paints`, `art.colour.mixing`): "Mix two paints to make orange." The paints are shown, the learner
  picks two, and Check sends the pair. What a pair makes is shown only after Check: shown before, the round would be
  trying pairs until one gave the colour, and would tell nothing of what the learner knew.
- **What do they make** (`select_one`, held out): "What do red and yellow make?" as words, no mixer, to tell a learner who
  tried pairs from one who knows what they make.

Answered and judged as a set clock is: the options are every pair of the paints (three, then six), an option's id is the two
paint ids sorted and joined by "+" ("red+yellow"), so a pair in either order is the same option. The paints and what each
pair makes are data here (below), small and checked by tests, not a pack: they are a colour wheel, not content a teacher
edits. Each pair makes a colour, so every tile is a real answer to some question the round could ask. A wrong pair is named
for the slip it shows: one of the two right paints (`ONE_PAINT_RIGHT`), or a pair that makes another colour (`OTHER_MIX`).
The paint's own colour is sent as a CSS colour: it is the subject of the round, not a theme role.
"""

import itertools
import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import MixerPicture, Option, PaintMixPicture, PaintSwatch

# `top`: the three primary paints, then white as well.
PRIMARIES, WITH_WHITE = 0, 1

PAINTS = {
    "red": PaintSwatch(id="red", label="Red", css="#d63b3b"),
    "yellow": PaintSwatch(id="yellow", label="Yellow", css="#f2c230"),
    "blue": PaintSwatch(id="blue", label="Blue", css="#3a6fd8"),
    "white": PaintSwatch(id="white", label="White", css="#f6f6f2"),
}
RESULTS = {
    ("red", "yellow"): PaintSwatch(id="orange", label="Orange", css="#f08a24"),
    ("blue", "yellow"): PaintSwatch(id="green", label="Green", css="#3fa34d"),
    ("blue", "red"): PaintSwatch(id="purple", label="Purple", css="#7b4bb0"),
    ("red", "white"): PaintSwatch(id="pink", label="Pink", css="#f2a0b8"),
    ("blue", "white"): PaintSwatch(id="light blue", label="Light blue", css="#8fc1ee"),
    ("white", "yellow"): PaintSwatch(id="cream", label="Cream", css="#f7ecb5"),
}
SETS = {PRIMARIES: ("red", "yellow", "blue"), WITH_WHITE: ("red", "yellow", "blue", "white")}


def pair_id(a: str, b: str) -> str:
    return "+".join(sorted((a, b)))


def result(a: str, b: str) -> PaintSwatch:
    first, second = sorted((a, b))
    return RESULTS[first, second]  # every pair of the sets has one (a test checks)


def answer_set(top: int | None) -> int:
    """The pairs a Mix two paints round at a step's `top` offers; by hand, the fewest (the highest chance of a guess)."""
    n = len(SETS[PRIMARIES if top is None else top])
    return n * (n - 1) // 2


def _said(a: str, b: str) -> str:
    return f"{a} and {b}"


def mix_paints(rng: random.Random, choices: int, top: int | None = None) -> Body:
    ids = SETS[rng.choice(list(SETS)) if top is None else top]
    pairs = list(itertools.combinations(sorted(ids), 2))
    right = rng.choice(pairs)
    made = result(*right)
    colour = made.label.lower()
    options: list[Option] = []
    for a, b in pairs:
        good = (a, b) == right
        why = "" if good else dx.ONE_PAINT_RIGHT if set(right) & {a, b} else dx.OTHER_MIX
        options.append(
            Option(
                id=pair_id(a, b),
                picture=pair_id(a, b),
                word=_said(a, b),
                correct=good,
                feedback=f"Yes! Those two paints make {colour}."
                if good
                else "No, those two paints make another colour.",
                distractor=why,
                reveal=f"{a.capitalize()} and {b} make {colour}." if good else "",
            )
        )
    ask = f"Mix two paints to make {colour}."
    return Body(
        prompt=ask,
        say=ask,
        options=options,
        answer=pair_id(*right),
        mixer=MixerPicture(
            title="Mix two paints",
            paints=[PAINTS[i] for i in ids],
            mixes=[PaintMixPicture(a=a, b=b, result=result(a, b)) for a, b in pairs],
        ),
    )


def mix_makes(rng: random.Random, choices: int, top: int | None = None) -> Body:
    ids = SETS[rng.choice(list(SETS)) if top is None else top]
    a, b = rng.choice(list(itertools.combinations(sorted(ids), 2)))
    answer = result(a, b)
    others = [r for p, r in RESULTS.items() if p[0] in ids and p[1] in ids and r.id != answer.id]
    rng.shuffle(others)
    # one of the paints it was made from is the slip of a learner who has not seen them run together
    wrong = [(PAINTS[rng.choice((a, b))].label, dx.ONE_PAINT_RIGHT), *((r.label, dx.OTHER_MIX) for r in others)]
    shown = [(answer.label, ""), *wrong[: max(1, min(choices, 4) - 1)]]
    rng.shuffle(shown)
    ask = f"What do {a} and {b} make?"
    return Body(
        prompt=ask,
        say=ask,
        options=[
            Option(
                id=label.lower(),
                picture=label.lower(),
                word=label.lower(),
                correct=not why,
                feedback="Yes!" if not why else "No, that is not what they make.",
                distractor=why,
                reveal=f"{a.capitalize()} and {b} make {answer.label.lower()}." if not why else "",
            )
            for label, why in shown
        ],
        answer=answer.id,
        read_aloud=True,
    )
