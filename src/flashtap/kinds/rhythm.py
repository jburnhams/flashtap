"""Making a rhythm (0.102.0, docs/music.md): a row of beats to switch on, over strata-react's `StepSequencer`. The research
graph's `music.performing.play_instruments` ("play untuned percussion, keeping pulse and simple rhythms").

- **Copy the rhythm** (`copy_rhythm`, `music.rhythm.make`): "Switch on the beats to match: tap, rest, tap, tap." The grid
  has a step for each word and a sound when a step goes on, so the learner hears what they made. Judged as a stamp grid is:
  the options are every pattern the board can make (16, 64 or 64), an option's id the rows ("#.##", a beat `#`, a rest
  `.`, a row to each "/"), and Check sends the one on the screen. A wrong pattern is named for its slip: one beat in
  the wrong place, or anything else.
- **Which rhythm** (`which_rhythm`, held out): the same knowledge in words: "the beats switched on are 1 and 3 of 4;
  which rhythm is that?", picked from rhythms written "tap, rest, tap, rest".

The rhythm to copy is printed, never said, so said lines are the same few for every round.
"""

import random
from itertools import product

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Option, SequencerPicture, SequencerRow

# `top` for Copy the rhythm: four steps in a row, six steps in a row, then two rows of three.
FOUR, SIX, TWO_ROWS = 0, 1, 2
SHAPES = {FOUR: (1, 4), SIX: (1, 6), TWO_ROWS: (2, 3)}  # (rows, steps)
ROWS = (SequencerRow(label="Drum", frequency=130.0), SequencerRow(label="Bell", frequency=523.0))
# `top` for Which rhythm: how many steps the rhythm has.
STEPS = {FOUR: 4, SIX: 6, TWO_ROWS: 8}


def answer_set(top: int | None) -> int:
    """The patterns a Copy the rhythm round at a step's `top` offers: 16, 64 or 64. By hand (`top` None), the fewest."""
    rows, steps = SHAPES[FOUR if top is None else top]
    return 2 ** (rows * steps)


def _patterns(rows: int, steps: int) -> list[str]:
    return ["/".join(grid) for grid in product(map("".join, product("#.", repeat=steps)), repeat=rows)]


def _said(row: str) -> str:
    return ", ".join("tap" if c == "#" else "rest" for c in row)


def _differs_by_one_move(a: str, b: str) -> bool:
    """One beat in the wrong place: the same number of beats, two steps different (one off, one on)."""
    return a.count("#") == b.count("#") and sum(x != y for x, y in zip(a, b, strict=True)) == 2


def copy_rhythm(rng: random.Random, choices: int, top: int | None = None) -> Body:
    rows, steps = SHAPES[rng.choice(list(SHAPES)) if top is None else top]
    while True:  # a rhythm with no beat and one with every beat are no rhythm to copy
        target = ["".join(rng.choice("#.") for _ in range(steps)) for _ in range(rows)]
        beats = sum(r.count("#") for r in target)
        if 1 <= beats < rows * steps:
            break
    right = "/".join(target)
    told = "; ".join(f"{ROWS[i].label}: {_said(r)}" for i, r in enumerate(target)) if rows > 1 else _said(target[0])
    ask = f"Switch on the beats to make this rhythm: {told}."
    return Body(
        prompt=ask,
        say="Switch on the beats to make the rhythm.",
        options=[
            Option(
                id=i,
                picture=i,
                word=i,
                correct=i == right,
                feedback="Yes! That is the rhythm." if i == right else "Not yet. Listen and check each step.",
                distractor=""
                if i == right
                else dx.BEAT_MOVED
                if _differs_by_one_move(i.replace("/", ""), right.replace("/", ""))
                else dx.RANDOM,
                reveal="Here is the rhythm to make." if i == right else "",
            )
            for i in _patterns(rows, steps)
        ],
        answer=right,
        sequencer=SequencerPicture(title="Make a rhythm", rows=list(ROWS[:rows]), steps=steps, target=target),
    )


def which_rhythm(rng: random.Random, choices: int, top: int | None = None) -> Body:
    steps = STEPS[rng.choice((FOUR, SIX, TWO_ROWS)) if top is None else top]
    while True:
        right = "".join(rng.choice("#.") for _ in range(steps))
        if 1 < right.count("#") < steps:
            break
    on = [str(i + 1) for i, c in enumerate(right) if c == "#"]
    listed = on[0] if len(on) == 1 else ", ".join(on[:-1]) + f" and {on[-1]}"
    moved = [_move(right, i, j) for i, a in enumerate(right) for j, b in enumerate(right) if a == "#" and b == "."]
    others = list(dict.fromkeys(moved))  # one beat moved to a step with none: every other one has the same beat count
    rng.shuffle(others)
    named = [(m, dx.BEAT_MOVED) for m in others]
    pool = [r for r in ("".join(b) for b in product("#.", repeat=steps)) if r != right and r not in others]
    rng.shuffle(pool)
    named += [(m, dx.RANDOM) for m in pool]
    shown = [(right, ""), *named[: max(1, min(choices, 4) - 1)]]
    rng.shuffle(shown)
    ask = f"A rhythm has {steps} steps. The beats are switched on at {listed}. Which rhythm is that?"
    return Body(
        prompt=ask,
        say=f"A rhythm has {steps} steps. Which rhythm has its beats where it says?",
        options=[
            Option(
                id=r,
                picture=_said(r),
                word=_said(r),
                correct=r == right,
                feedback="Yes! The beats are on those steps." if r == right else "No, check which steps have a beat.",
                distractor=why,
                reveal=f"It is {_said(right)}." if r == right else "",
            )
            for r, why in shown
        ],
        answer=right,
    )


def _move(rhythm: str, i: int, j: int) -> str:
    cells = list(rhythm)
    cells[i], cells[j] = ".", "#"
    return "".join(cells)
