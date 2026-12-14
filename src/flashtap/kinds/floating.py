"""Float or sink (0.101.0, docs/explore.md): predict, run it, see, in strata-react's `Experiment` frame over its `SinkFloat`
tank. The research graph's `science.materials.everyday_properties` ("identify and compare everyday materials by observable
properties"), whose own misconception is "heavy things sink and light things float", so the things asked about include
ones that go the other way (a big boat floats, a paperclip sinks).

- **Will it float** (`select_one`, `science.materials.properties`): one thing is held over the tank, the learner says whether
  it will float or sink, and Run it drops it and marks the guess. The pick is judged as any pick is; Run it is the
  moment it is sent (`Round.experiment`).
- **Which one floats** (`select_one`, held out): the same knowledge as a pick among things, no tank, so a learner who only
  watched the tank is told from one who knows what floats.

Two steps: things a learner can see are light or heavy for their size, then the tricky ones. A wrong answer is the other one
(`FLOAT_SINK_SWAPPED`). The things are data here (below), each in the picture catalogue, and each of them floats or sinks as
it would in a plain bowl of water, whole and left alone: a thing that floats until it fills (a sponge) is not asked about.
"""

import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import ExperimentPicture, Option

# `top`: things that are plainly light or heavy, then the ones that go the other way from how they look.
PLAIN, TRICKY = 0, 1

# (picture, name, floats)
THINGS: dict[int, tuple[tuple[str, str, bool], ...]] = {
    PLAIN: (
        ("noto:feather", "feather", True),
        ("noto:balloon", "balloon", True),
        ("noto:wood", "piece of wood", True),
        ("noto:duck", "duck", True),
        ("noto:rock", "rock", False),
        ("noto:key", "key", False),
        ("noto:coin", "coin", False),
        ("noto:brick", "brick", False),
    ),
    TRICKY: (
        ("noto:sailboat", "boat", True),
        ("noto:candle", "candle", True),
        ("noto:paperclip", "paperclip", False),
        ("noto:gem-stone", "gem", False),
    ),
}
EVERY = tuple(t for step in THINGS.values() for t in step)


def things_to(top: int | None) -> tuple[tuple[str, str, bool], ...]:
    """What a step may ask about: the plain things, and from the next step the tricky ones too."""
    return EVERY if top is None or top >= TRICKY else THINGS[PLAIN]


def will_it_float(rng: random.Random, choices: int, top: int | None = None) -> Body:
    picture, name, floats = rng.choice(things_to(top))
    word = "floats" if floats else "sinks"
    ask = f"Will the {name} float or sink?"
    options = [
        Option(
            id=w,
            picture=w,
            word=w,
            correct=w == word,
            feedback=f"Yes! The {name} {w}." if w == word else f"No, the {name} {word}.",
            distractor="" if w == word else dx.FLOAT_SINK_SWAPPED,
            reveal=f"The {name} {word}." if w == word else "",
        )
        for w in ("floats", "sinks")
    ]
    return Body(
        prompt=ask,
        say=ask,
        options=options,
        answer=word,
        experiment=ExperimentPicture(title="Float or sink", thing=picture, label=name),
    )


def which_floats(rng: random.Random, choices: int, top: int | None = None) -> Body:
    pool = things_to(top)
    floating = rng.choice([t for t in pool if t[2]])
    sinking = rng.sample([t for t in pool if not t[2]], max(1, min(choices, 4) - 1))
    shown = [floating, *sinking]
    rng.shuffle(shown)
    ask = "Which one floats?"
    return Body(
        prompt=ask,
        say=ask,
        options=[
            Option(
                id=p,
                picture=p,
                word=name,
                correct=f,
                feedback=f"Yes! The {name} floats." if f else f"No, the {name} sinks.",
                distractor="" if f else dx.FLOAT_SINK_SWAPPED,
                reveal=f"The {floating[1]} floats." if f else "",
            )
            for p, name, f in shown
        ],
        answer=floating[0],
        read_aloud=True,
    )
