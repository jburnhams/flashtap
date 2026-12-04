"""Telling the time on an analogue clock (packs/time.toml, 0.33.0): to the hour and half past, quarter past and to,
then five minutes, the order England's key stage 1 teaches them in (the curriculum bundle's key stage 1 objectives).

A clock is drawn by the web app with strata-react's `ClockFace` from a `Clock` (hours 1 to 12, minutes): on a tile in
place of its picture, or as the big picture. The hour hand moves between the numbers as the minutes pass, as on a real
clock, so quarter to four has it nearly on the 4. A time is said the way a learner says it (`words`, the same words as
strata-react's `clockWords`): "half past three", "quarter to four", "twenty-five past ten".

- **O'clock and half past**, **Quarter past and to**, **Five minutes** (`select_one`): "Find half past three." The
  tiles are clocks. Steps of difficulty widen the times (`top`: 0 the first set, 1 or None the whole set; below) and
  then take the numbers off the face (`cue`).

Transfer kinds (held out of practice, `rounds.Template.held_out`):

- **What time: hours**, **What time: quarters**, **What time: five minutes** (`select_one`): the other direction. A
  clock is shown and the tiles are times in words, read aloud once in turn and said on hover (`Round.read_aloud`), so
  the reading is of the clock, not of the words.

Wrong times, each named for the slip it would show (`flashtap.distractors`): the hands read the other way round
(`SWAPPED_HANDS`, `maths.time.misconception.clock_hands`), past read as to (`PAST_TO`), the hour next to the right one
(`NEAR_HOUR`) and other minutes on the same hour (`NEAR_MINUTES`); the hands swapped come first whenever they make
another time, so the misconception can be probed at every step.
"""

import random
from collections.abc import Sequence
from dataclasses import replace

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Clock, ClockNumbers, Option

HOURS = tuple(range(1, 13))
WORDS = ("twelve", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven")
_FIVES = {5: "five", 10: "ten", 20: "twenty", 25: "twenty-five"}

# The minutes each kind asks for: its first set (`top` 0), then its whole set (`top` 1, or None for a round by hand).
HOUR_MINUTES = ((0,), (0, 30))
QUARTER_MINUTES = ((15, 45), (0, 15, 30, 45))
FIVE_MINUTES = ((5, 10, 20, 25), tuple(range(0, 60, 5)))

Time = tuple[int, int]  # hours 1 to 12, minutes


def _hour(h: int) -> str:
    return WORDS[h % 12]


_ONES = ("", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty")  # fmt: skip


def number_word(n: int) -> str:
    """1 to 29 in words, as minutes are said: "seven", "twenty-three"."""
    return _ONES[n] if n <= 20 else f"twenty-{_ONES[n - 20]}"


def words(hours: int, minutes: int) -> str:
    """A time as it is said in UK English on a 12-hour clock, as strata-react's `clockWords` says it (the clock's own
    name on the web): "three o’clock", "half past three", "quarter to four", "twenty-five past ten"; a time not on a
    five (0.34.0, To the minute) in minutes: "seven minutes past three", "one minute to four"."""
    if minutes == 0:
        return f"{_hour(hours)} o’clock"
    if minutes == 30:
        return f"half past {_hour(hours)}"
    past = minutes < 30
    n = minutes if past else 60 - minutes
    amount = "quarter" if n == 15 else _FIVES.get(n) or f"{number_word(n)} minute{'' if n == 1 else 's'}"
    return f"{amount} past {_hour(hours)}" if past else f"{amount} to {_hour(hours + 1)}"


def _id(t: Time) -> str:
    return f"t_{t[0]:02d}{t[1]:02d}"


def _digits(t: Time) -> str:
    return f"{t[0]}:{t[1]:02d}"


def _wrap(h: int) -> int:
    return (h - 1) % 12 + 1


def swapped(t: Time) -> Time:
    """The time the clock would say with its hands read the other way round: the minute hand read as the hour (the
    number it points at, 12 at the top) and the hour hand as the minutes (where it points, to the nearest five)."""
    h, m = t
    hour_hand = (h % 12) * 5 + round(m / 12)  # where the hour hand points, in minute marks
    return (_wrap(m // 5) if m else 12, (hour_hand - hour_hand % 5) % 60)


def past_to(t: Time) -> Time | None:
    """The same words with past and to the other way: quarter past three (3:15) for quarter to three (2:45)."""
    h, m = t
    if m in (0, 30):
        return None
    return (_wrap(h - 1), 60 - m) if m < 30 else (_wrap(h + 1), 60 - m)


def wrong_times(rng: random.Random, answer: Time, choices: int, minutes: Sequence[int]) -> list[tuple[Time, str]]:
    """`choices - 1` wrong times: the hands swapped, past for to, the next or last hour, other minutes on the hour,
    then any; each named for its slip."""
    h, m = answer
    near_hours = [(_wrap(h + 1), m), (_wrap(h - 1), m)]
    rng.shuffle(near_hours)
    near_minutes = [(h, x) for x in minutes if x != m]
    rng.shuffle(near_minutes)
    flipped = past_to(answer)
    preferred: list[tuple[Time, str]] = [
        (swapped(answer), dx.SWAPPED_HANDS),
        *([(flipped, dx.PAST_TO)] if flipped else []),
        *((t, dx.NEAR_HOUR) for t in near_hours),
        *((t, dx.NEAR_MINUTES) for t in near_minutes),
    ]
    pool = [(hh, mm) for hh in HOURS for mm in minutes]
    return dx.fill(rng, choices - 1, preferred, pool, {answer})


def _answer(
    rng: random.Random, sets: tuple[Sequence[int], Sequence[int]], top: int | None
) -> tuple[Time, Sequence[int]]:
    minutes = sets[0] if top == 0 else sets[1]
    return (rng.choice(HOURS), rng.choice(minutes)), minutes


def _find(rng: random.Random, choices: int, top: int | None, sets: tuple[Sequence[int], Sequence[int]]) -> Body:
    answer, minutes = _answer(rng, sets, top)
    said = words(*answer)
    shown = [(answer, ""), *wrong_times(rng, answer, choices, minutes)]
    rng.shuffle(shown)
    return Body(
        prompt=f"Find {said}.",
        options=[
            Option(
                id=_id(t),
                picture=_digits(t),  # never drawn: the clock is; it keeps the tiles told apart
                word=words(*t),
                correct=t == answer,
                feedback=f"Yes! That’s {said}." if t == answer else f"No, that’s {words(*t)}.",
                distractor=why,
                reveal=f"The right one was {said}." if t == answer else "",
                clock=Clock(hours=t[0], minutes=t[1]),
            )
            for t, why in shown
        ],
        answer=_id(answer),
    )


def find_hours(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _find(rng, choices, top, HOUR_MINUTES)


def find_quarters(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _find(rng, choices, top, QUARTER_MINUTES)


def find_fives(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _find(rng, choices, top, FIVE_MINUTES)


# Transfer kinds


def _read(rng: random.Random, choices: int, sets: tuple[Sequence[int], Sequence[int]]) -> Body:
    answer, minutes = _answer(rng, sets, None)
    said = words(*answer)
    shown = [(answer, ""), *wrong_times(rng, answer, choices, minutes)]
    rng.shuffle(shown)
    return Body(
        prompt="What time does the clock say?",
        clock=Clock(hours=answer[0], minutes=answer[1]),
        options=[
            Option(
                id=_id(t),
                picture=words(*t),
                word=words(*t),
                correct=t == answer,
                feedback=f"Yes! It’s {said}." if t == answer else f"No, that’s {words(*t)}.",
                distractor=why,
                reveal=f"The right one was {said}." if t == answer else "",
            )
            for t, why in shown
        ],
        answer=_id(answer),
    )


def read_hours(rng: random.Random, choices: int) -> Body:
    return _read(rng, choices, HOUR_MINUTES)


def read_quarters(rng: random.Random, choices: int) -> Body:
    return _read(rng, choices, QUARTER_MINUTES)


def read_fives(rng: random.Random, choices: int) -> Body:
    return _read(rng, choices, FIVE_MINUTES)


# Cues (0.33.0): the numbers on the face. The practice kinds' last steps take them away, the quarters first, so the
# time is read from the hands and the hour marks alone; every clock of a round gets the same, so none points at the
# answer. The transfer kinds keep them all, as a skill that carries over is checked on an ordinary clock.
CUE_NO_NUMBERS, CUE_QUARTERS, CUE_ALL_NUMBERS = 0, 1, 2
_NUMBERS: dict[int, ClockNumbers] = {CUE_NO_NUMBERS: "none", CUE_QUARTERS: "quarters", CUE_ALL_NUMBERS: "all"}


def cue(body: Body, level: int | None) -> Body:
    """The round's clocks with the numbers its step draws (None, a round played by hand: all of them)."""
    numbers = _NUMBERS[CUE_ALL_NUMBERS if level is None else level]
    return replace(
        body,
        clock=body.clock.model_copy(update={"numbers": numbers}) if body.clock else None,
        options=[
            o.model_copy(update={"clock": o.clock.model_copy(update={"numbers": numbers})}) if o.clock else o
            for o in body.options
        ],
    )
