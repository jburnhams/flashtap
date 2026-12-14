"""Keeping a beat (0.102.0, docs/music.md): a pulse to tap along to, over strata-react's `BeatTap`. The research graph's
`music.listening.keep_pulse` ("clap, tap or step a steady pulse along with a song or recording").

- **Tap the beat** (`tap_beat`, `music.pulse.keep`): the beats light in turn and click, the learner taps with each, and
  the board times the taps against the pulse (`scoreTaps`). Three options, whatever the step: "steady" (right), "early"
  (the taps ran ahead) and "late" (they dragged), and the board sends the one the taps make, so the round is judged like
  any pick and a miss says which way the taps went. Pulse and beats are the step: a slow pulse, a slower one with more
  beats, then a quicker one.
- **Which is steady** (`which_steady`, held out): the same knowledge in words, no tapping: four taps are written with
  their gaps, and the learner picks the steady one, so a learner who tapped by following the lights is told from one
  who knows what steady means.

Said lines are the same few for every round (the pattern is printed, never said).
"""

import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import BeatPicture, Option

# `top` for Tap the beat: a slow pulse of four, a slow pulse of six, then a quicker pulse of eight.
SLOW_4, SLOW_6, QUICK_8 = 0, 1, 2
STEPS = {SLOW_4: (1000, 4, 350), SLOW_6: (900, 6, 330), QUICK_8: (700, 8, 280)}  # (pulse ms, beats, tolerance ms)
VERDICTS = ("steady", "early", "late")


def tap_beat(rng: random.Random, choices: int, top: int | None = None) -> Body:
    pulse, beats, tolerance = STEPS[rng.choice(list(STEPS)) if top is None else top]
    ask = "Tap along with the beat. Press Start, then tap each time a beat lights up."
    said = {
        "steady": ("Yes! Your taps kept the beat.", ""),
        "early": ("Not yet. Your taps came a little early. Wait for the light.", dx.TAPPED_EARLY),
        "late": ("Not yet. Your taps came a little late. Tap as the light comes on.", dx.TAPPED_LATE),
    }
    return Body(
        prompt=ask,
        say=ask,
        options=[
            Option(
                id=v,
                picture=v,
                word=v,
                correct=v == "steady",
                feedback=said[v][0],
                distractor=said[v][1],
                reveal="Keep your taps with the lights." if v == "steady" else "",
            )
            for v in VERDICTS
        ],
        answer="steady",
        beat=BeatPicture(title="Tap with the beat", pulse=pulse, beats=beats, tolerance=tolerance),
    )


def _written(gaps: list[int]) -> str:
    """Taps written with their gaps: a tap, then a dash for each beat of silence."""
    return " ".join("tap" + " -" * g for g in gaps)


def which_steady(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Four taps written out: the steady one has the same gap between each; the others bunch or stretch."""
    gap = rng.choice((0, 1))
    steady = [gap] * 4
    off = [
        ([0, 0, 1 + gap, gap], dx.RANDOM),
        ([gap + 1, 0, gap + 1, 0], dx.RANDOM),
        ([0, gap + 2, 0, gap], dx.RANDOM),
        ([gap, gap + 1, gap, gap + 1], dx.RANDOM),
    ]
    rng.shuffle(off)
    shown = [(steady, ""), *off[: max(1, min(choices, 4) - 1)]]
    rng.shuffle(shown)
    ask = "A drum is tapped four times. Which one is a steady beat?"
    return Body(
        prompt=ask,
        say=ask,
        options=[
            Option(
                id=_written(g),
                picture=_written(g),
                word=_written(g),
                correct=g == steady,
                feedback="Yes! A steady beat has the same gap between every tap."
                if g == steady
                else "No, a steady beat has the same gap between every tap.",
                distractor=why,
                reveal="The gaps are all the same." if g == steady else "",
            )
            for g, why in shown
        ],
        answer=_written(steady),
    )
