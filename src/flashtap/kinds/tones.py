"""Hearing high and low, loud and quiet (0.102.0, docs/music.md): sounds to compare over strata-react's `PitchLadder`.
The research graph's `music.listening.pitch_high_low` ("tell high from low notes") and `music.listening.loud_quiet_fast_slow`
("tell loud from quiet").

- **Which sound is higher** (`hear_higher`, `music.pitch.high_low`) and **Which sound is louder** (`hear_louder`,
  `music.dynamics.loud_quiet`): two or three sounds, each a button to hear and a bar to see (height for pitch, width for
  loudness); the one picked is an option whose id is the sound's number, so it is judged like any pick. The step is how
  many sounds and how far apart: an octave, then a third, then three sounds close together. Only one thing differs
  between the sounds, the pitch or the loudness, so the round asks one question.
- **Which is higher / louder, in words** (`which_higher`, `which_louder`, held out): "a mouse's squeak or a lion's
  roar?", the same knowledge with no sound played.

Said lines are the same few for every round (the sounds are heard from their buttons, never said); the held-out words are
read in turn.
"""

import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import LadderPicture, LadderTone, Option

# `top` for the sounds: how many, and how far apart (an octave, a third, then three close together).
TWO_FAR, TWO_NEAR, THREE_NEAR = 0, 1, 2
HOW_MANY = {TWO_FAR: 2, TWO_NEAR: 2, THREE_NEAR: 3}
# Frequency ratios between neighbouring sounds, and volumes between them, by step.
PITCH_STEP = {TWO_FAR: 2.0, TWO_NEAR: 1.26, THREE_NEAR: 1.19}
# Volume ratios close up with the steps (a lot different, a little, then close together), so every gap between neighbours shrinks.
VOLUME_STEP = {TWO_FAR: 0.3, TWO_NEAR: 0.6, THREE_NEAR: 0.8}
BASES = (220.0, 262.0, 330.0)
HIGH, LOUD = "high", "loud"


def _sounds(rng: random.Random, choices: int, top: int | None, kind: str) -> tuple[list[LadderTone], str]:
    step = TWO_NEAR if top is None else top  # by hand, as many sounds as choices, close together
    n = min(choices, 3) if top is None else HOW_MANY[step]
    base = rng.choice(BASES)
    if kind == HIGH:
        values = [round(base * PITCH_STEP[step] ** i, 1) for i in range(n)]
        tones = [LadderTone(key="", frequency=v, volume=0.3, ms=700) for v in values]
    else:
        values = [round(0.15 * (1 / VOLUME_STEP[step]) ** (n - 1 - i), 2) for i in range(n)]
        top_volume = max(values)
        values = [round(v / top_volume * 0.8, 2) for v in values]  # the loudest at 0.8, the rest below it
        tones = [LadderTone(key="", frequency=base, volume=max(v, 0.05), ms=700) for v in values]
    order = list(range(n))
    rng.shuffle(order)
    shown = [tones[i].model_copy(update={"key": str(k + 1)}) for k, i in enumerate(order)]
    best = max(range(n), key=lambda k: shown[k].frequency if kind == HIGH else shown[k].volume)
    return shown, str(best + 1)


def _hear(rng: random.Random, choices: int, top: int | None, kind: str) -> Body:
    tones, answer = _sounds(rng, choices, top, kind)
    word, wrong = ("higher", dx.LOWER_SOUND) if kind == HIGH else ("louder", dx.QUIETER_SOUND)
    ask = f"Listen to the sounds. Which one is {word}?"
    return Body(
        prompt=ask,
        say=ask,
        options=[
            Option(
                id=t.key,
                picture=f"sound {t.key}",
                word=f"sound {t.key}",
                correct=t.key == answer,
                feedback=f"Yes! That sound is {word}." if t.key == answer else f"No, listen again for the {word} one.",
                distractor="" if t.key == answer else wrong,
                reveal=f"Sound {answer} is {word}." if t.key == answer else "",
            )
            for t in tones
        ],
        answer=answer,
        ladder=LadderPicture(title=f"Which sound is {word}?", tones=tones),
    )


def hear_higher(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _hear(rng, choices, top, HIGH)


def hear_louder(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _hear(rng, choices, top, LOUD)


# (the higher, the lower) things, and (the louder, the quieter) things, by how plain the difference is.
HIGHER = (
    ("a mouse's squeak", "a lion's roar"),
    ("a bird's tweet", "a bear's growl"),
    ("a whistle", "a drum"),
    ("a flute", "a tuba"),
    ("a kitten's mew", "a big dog's bark"),
    ("a small bell", "a foghorn"),
)
LOUDER = (
    ("a thunderclap", "a whisper"),
    ("a fire engine's siren", "a cat's purr"),
    ("a loud drum", "a feather landing"),
    ("a shout", "a sigh"),
    ("a jet plane", "a rustling leaf"),
    ("a car horn", "a ticking watch"),
)


def _words(rng: random.Random, choices: int, pairs: tuple[tuple[str, str], ...], word: str, wrong: str) -> Body:
    right, _ = rng.choice(pairs)
    others = [low for high, low in pairs if high != right]
    rng.shuffle(others)
    shown = [right, *others[: max(1, min(choices, 4) - 1)]]
    rng.shuffle(shown)
    ask = f"Which one makes the {word} sound?"
    return Body(
        prompt=ask,
        say=ask,
        options=[
            Option(
                id=t,
                picture=t,
                word=t,
                correct=t == right,
                feedback=f"Yes! {t.capitalize()} is the {word} sound."
                if t == right
                else f"No, that one is not the {word} sound.",
                distractor="" if t == right else wrong,
                reveal="" if t != right else f"{right.capitalize()} makes the {word} sound.",
            )
            for t in shown
        ],
        answer=right,
        read_aloud=True,
    )


def which_higher(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _words(rng, choices, HIGHER, "higher", dx.LOWER_SOUND)


def which_louder(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _words(rng, choices, LOUDER, "louder", dx.QUIETER_SOUND)
