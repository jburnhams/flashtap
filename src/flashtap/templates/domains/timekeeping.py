"""Telling the time in full (packs/time.toml version 3, 0.34.0): the owner, 2026-11-29, after the clock rounds: "do
drawing the hands, and showing digital times beside the clocks and anything else related - this should be extensive",
and the clock drawn in "a variety of face options". Every clock here is strata-react's `Clock`, in the face a round
names (`mechanics.Clock.face`).

Practice kinds, in the order key stage 1 and lower key stage 2 teach them (docs/content.md, "Telling the time"):

- **Set the clock: hours, quarters, five minutes** (`set_clock`): "Set the clock to quarter to four." The learner
  moves the hands of strata-react's `SetClock` (geared, as a real clock's are) and presses Check. Judged as a choose
  round whose options are every time the hands can show at the clock's `step`, so the time set is an option and a
  slip has its name: the hands the other way round, the hour next to the right one (the classic "quarter to four" set
  at 4:45), past for to, other minutes. Steps: the first set of times, then all of them, with the digits under the
  clock changing as the hands move, then without, then the numbers taken off.
- **Digital clock** (`select_one`): a digital clock shown, the analogue clock with the same time found.
- **To the minute**: "Find seven minutes past three." among clocks; the wrong ones a minute or two out, past for to.
- **Later**: "It is three o’clock. What time will it be in half an hour?", the clock shown, clocks to pick from.
- **How long**: two clocks, from and to; the time between picked among durations in words.
- **Time facts**: minutes in an hour, hours in a day, days in a week, months in a year, then seconds, half and
  quarter hours, weeks and days in a year.
- **Parts of the day**: an everyday event shown ("eat breakfast"), the part of the day it happens in picked.
- **The day in order** (`sequence`): a day's events put in the order they happen.
- **24-hour clock**: a 12-hour time with am or pm shown, the 24-hour clock that says it found.
- **Roman numerals**: a time found among classic clocks with Roman numerals.

Transfer kinds, one per skill (held out of practice): setting the hands on a station clock with no numbers; the digital
clock found for an analogue one; a clock read to the minute, its time picked in words; a time earlier ("half an hour
ago"); how long between two digital clocks; a time fact the other way ("60 of these make an hour"); what you might be
doing at a part of the day; which of a day's events comes first; a 24-hour time read in words with its part of the day;
a Roman numeral read as a number.

The days and months are not here: `kinds/dates.py`. The reading kinds of 0.33.0 are `kinds/clocks.py`, whose words,
slips and time sets these share.
"""

import random
from collections.abc import Sequence
from dataclasses import replace
from typing import NamedTuple

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Clock, ClockFace, Option, Piece, Place
from flashtap.templates.domains.clocks import (
    FIVE_MINUTES,
    HOUR_MINUTES,
    HOURS,
    QUARTER_MINUTES,
    Time,
    past_to,
    swapped,
    words,
    wrong_times,
)

# The skills these kinds assess (packs/time.toml version 3): the voice sweep reads them, as their lines are few.
SKILLS = frozenset(
    {
        "maths.time.set_hour_half",
        "maths.time.set_quarter",
        "maths.time.set_five_minutes",
        "maths.time.digital",
        "maths.time.minutes",
        "maths.time.later_earlier",
        "maths.time.durations",
        "maths.time.facts",
        "maths.time.day_parts",
        "maths.time.sequence_events",
        "maths.time.twenty_four",
        "maths.time.roman",
    }
)
ORDINALS = ("first", "second", "third", "fourth", "fifth")


def wrap(h: int) -> int:
    """An hour on a 12-hour clock, 1 to 12."""
    return (h - 1) % 12 + 1


def time_id(t: Time) -> str:
    return f"t_{t[0]:02d}{t[1]:02d}"


def digits(hours: int, minutes: int, hour12: bool = True, period: bool = False) -> str:
    """A time as a digital clock writes it, as strata-react's `digitalTime` does: "3:45", "15:45", "09:05", "3:45 pm"."""
    h = hours % 24
    shown = (h % 12 or 12) if hour12 else h
    time = f"{shown}:{minutes:02d}" if hour12 else f"{shown:02d}:{minutes:02d}"
    if hour12 and period:
        return f"{time} {'am' if h < 12 else 'pm'}"
    return time


def day_part(hours: int) -> str:
    """The part of the day a 24-hour hour falls in, as strata-react's `dayPart`: morning, afternoon, evening, night."""
    h = hours % 24
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 18:
        return "afternoon"
    if 18 <= h < 22:
        return "evening"
    return "night"


def words_of_day(hours: int, minutes: int) -> str:
    """A 24-hour time in words with its part of the day, as strata-react's `clockWords(h, m, { dayPart: true })`:
    "half past three in the afternoon", "twelve o’clock midday"."""
    said = words(wrap(hours), minutes)
    h = hours % 24
    if minutes == 0 and h == 12:
        return f"{said} midday"
    if minutes == 0 and h == 0:
        return f"{said} midnight"
    part = day_part(h)
    return f"{said} at night" if part == "night" else f"{said} in the {part}"


def _sets(top: int | None) -> Sequence[int]:
    """The minutes a step asks for by `top`: o'clock and half past, the quarters, then every five minutes."""
    if top == 0:
        return HOUR_MINUTES[1]
    if top == 1:
        return QUARTER_MINUTES[1]
    return FIVE_MINUTES[1]


def _clock_options(
    shown: Sequence[tuple[Time, str]],
    answer: Time,
    said: str,
    face: ClockFace = "teaching",
    hour12: bool = True,
) -> list[Option]:
    """Tiles drawn as clocks, one per time; the right one said in `said`."""
    return [
        Option(
            id=time_id(t),
            picture=digits(*t, hour12=hour12),  # a digital face draws these; on an analogue one only the ids differ
            word=digits(*t, hour12=hour12) if face in ("segments", "flip", "plain") else words(wrap(t[0]), t[1]),
            correct=t == answer,
            feedback=f"Yes! That’s {said}." if t == answer else f"No, that’s {words(wrap(t[0]), t[1])}.",
            distractor=why,
            reveal=f"The right one was {said}." if t == answer else "",
            clock=Clock(hours=t[0], minutes=t[1], face=face, hour12=hour12),
        )
        for t, why in shown
    ]


# Set the clock


# Cues of a Set the clock step (`Level.cue`): the digits under the clock as the hands move (with the minutes round the
# rim for five minutes), then every number, then the quarters, then none.
SET_DIGITS, SET_ALL, SET_QUARTERS, SET_BARE = 3, 2, 1, 0
STEPS = {"hours": 30, "quarters": 15, "fives": 5}


def _start(answer: Time) -> Time:
    """Where the hands start: twelve o'clock, or six o'clock when twelve is the answer, so Check is never right at once."""
    return (6, 0) if answer == (12, 0) else (12, 0)


def _set(
    rng: random.Random, sets: tuple[Sequence[int], Sequence[int]], top: int | None, step: int, face: ClockFace
) -> Body:
    minutes = sets[0] if top == 0 else sets[1]
    answer: Time = (rng.choice(HOURS), rng.choice(minutes))
    said = words(*answer)
    h, m = answer
    named: dict[Time, str] = {}
    for t, why in (
        (swapped(answer), dx.SWAPPED_HANDS),
        (past_to(answer), dx.PAST_TO),
        ((wrap(h + 1), m), dx.NEAR_HOUR),
        ((wrap(h - 1), m), dx.NEAR_HOUR),
    ):
        if t is not None and t != answer and t not in named:
            named[t] = why
    every = [(hh, mm) for hh in HOURS for mm in range(0, 60, step)]
    start = _start(answer)
    return Body(
        prompt=f"Set the clock to {said}.",
        clock=Clock(hours=start[0], minutes=start[1], face=face, step=step),
        options=[
            Option(
                id=time_id(t),
                picture=digits(*t),
                word=words(*t),
                correct=t == answer,
                feedback=f"Yes! That’s {said}." if t == answer else f"No, that’s {words(*t)}.",
                distractor="" if t == answer else named.get(t, dx.NEAR_MINUTES if t[0] == h else dx.RANDOM),
                reveal=f"This is {said}." if t == answer else "",
            )
            for t in every
        ],
        answer=time_id(answer),
    )


def set_hours(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _set(rng, HOUR_MINUTES, top, STEPS["hours"], "teaching")


def set_quarters(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _set(rng, QUARTER_MINUTES, top, STEPS["quarters"], "teaching")


def set_fives(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _set(rng, FIVE_MINUTES, top, STEPS["fives"], "teaching")


def set_cue(body: Body, level: int | None) -> Body:
    """The clock to set at a step's cue (None, by hand: the digits and every number)."""
    cue = SET_DIGITS if level is None else level
    if body.clock is None:
        return body
    numbers = "all" if cue >= SET_ALL else "quarters" if cue == SET_QUARTERS else "none"
    fives = body.clock.step == STEPS["fives"]
    return replace(
        body,
        clock=body.clock.model_copy(
            update={"digits": cue >= SET_DIGITS, "numbers": numbers, "minute_numbers": fives and cue >= SET_DIGITS}
        ),
    )


def station_hours(rng: random.Random, choices: int) -> Body:
    return _set(rng, HOUR_MINUTES, None, STEPS["hours"], "railway")


def station_quarters(rng: random.Random, choices: int) -> Body:
    return _set(rng, QUARTER_MINUTES, None, STEPS["quarters"], "railway")


def station_fives(rng: random.Random, choices: int) -> Body:
    return _set(rng, FIVE_MINUTES, None, STEPS["fives"], "railway")


# Digital and analogue


def clock_digits(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """A digital clock shown; the analogue clock with the same time found. Said without the time, which is the skill."""
    minutes = _sets(top)
    answer: Time = (rng.choice(HOURS), rng.choice(minutes))
    shown = [(answer, ""), *wrong_times(rng, answer, choices, minutes)]
    rng.shuffle(shown)
    return Body(
        prompt="Which clock shows the same time?",
        clock=Clock(hours=answer[0], minutes=answer[1], face="segments"),
        options=_clock_options(shown, answer, words(*answer)),
        answer=time_id(answer),
    )


def digits_for_clock(rng: random.Random, choices: int) -> Body:
    """The other way: an analogue clock shown, the digital clock found."""
    minutes = FIVE_MINUTES[1]
    answer: Time = (rng.choice(HOURS), rng.choice(minutes))
    shown = [(answer, ""), *wrong_times(rng, answer, choices, minutes)]
    rng.shuffle(shown)
    return Body(
        prompt="Which digital clock shows the same time?",
        clock=Clock(hours=answer[0], minutes=answer[1]),
        options=_clock_options(shown, answer, words(*answer), face="segments"),
        answer=time_id(answer),
    )


# To the minute


def _minute_wrong(rng: random.Random, answer: Time, choices: int) -> list[tuple[Time, str]]:
    """A minute or two out (a mark miscounted), past for to, the hands swapped, the hour next to it, then any."""
    h, m = answer
    near = [(h, (m + d) % 60) for d in (1, -1, 2, -2) if 0 <= m + d < 60]
    rng.shuffle(near)
    flipped = past_to(answer)
    preferred: list[tuple[Time, str]] = [
        *((t, dx.NEAR_MINUTES) for t in near[:2]),
        *([(flipped, dx.PAST_TO)] if flipped else []),
        (swapped(answer), dx.SWAPPED_HANDS),
        ((wrap(h + 1), m), dx.NEAR_HOUR),
    ]
    pool = [(hh, mm) for hh in HOURS for mm in range(60)]
    return dx.fill(rng, choices - 1, preferred, pool, {answer})


def _off_five(rng: random.Random) -> Time:
    """A time to the minute that is not on a five, so the minute marks have to be counted."""
    return (rng.choice(HOURS), rng.choice([m for m in range(60) if m % 5]))


def clock_minutes(rng: random.Random, choices: int) -> Body:
    answer = _off_five(rng)
    said = words(*answer)
    shown = [(answer, ""), *_minute_wrong(rng, answer, choices)]
    rng.shuffle(shown)
    return Body(prompt=f"Find {said}.", options=_clock_options(shown, answer, said), answer=time_id(answer))


def read_minutes(rng: random.Random, choices: int) -> Body:
    answer = _off_five(rng)
    said = words(*answer)
    shown = [(answer, ""), *_minute_wrong(rng, answer, choices)]
    rng.shuffle(shown)
    return Body(
        prompt="What time does the clock say?",
        clock=Clock(hours=answer[0], minutes=answer[1]),
        options=[
            Option(
                id=time_id(t),
                picture=words(*t),
                word=words(*t),
                correct=t == answer,
                feedback=f"Yes! It’s {said}." if t == answer else f"No, that’s {words(*t)}.",
                distractor=why,
                reveal=f"The right one was {said}." if t == answer else "",
            )
            for t, why in shown
        ],
        answer=time_id(answer),
        read_aloud=True,
    )


# Later and earlier


class Span(NamedTuple):
    minutes: int
    said: str  # "half an hour", "two hours"


SPANS: tuple[tuple[Span, ...], ...] = (
    (Span(60, "an hour"), Span(120, "two hours")),
    (Span(30, "half an hour"), Span(60, "an hour")),
    (Span(15, "a quarter of an hour"), Span(30, "half an hour"), Span(45, "three quarters of an hour")),
    (Span(5, "five minutes"), Span(10, "ten minutes"), Span(20, "twenty minutes"), Span(25, "twenty-five minutes"),
     Span(90, "an hour and a half")),
)  # fmt: skip
# The times a Later step starts from: o'clock for whole hours, the halves for half an hour, the quarters, then fives.
_STARTS = (HOUR_MINUTES[0], HOUR_MINUTES[1], QUARTER_MINUTES[1], FIVE_MINUTES[1])


def add(t: Time, minutes: int) -> Time:
    """A 12-hour time `minutes` later (earlier when negative)."""
    total = (t[0] % 12) * 60 + t[1] + minutes
    return ((total // 60) % 12 or 12, total % 60)


def _later(rng: random.Random, choices: int, top: int | None, sign: int) -> Body:
    level = len(SPANS) - 1 if top is None else top
    span = rng.choice(SPANS[level])
    start: Time = (rng.choice(HOURS), rng.choice(_STARTS[level]))
    answer = add(start, sign * span.minutes)
    other = add(start, -sign * span.minutes)
    h, m = answer
    preferred: list[tuple[Time, str]] = [
        (other, dx.OTHER_SIDE),  # earlier for later
        (start, dx.GIVEN),
        ((wrap(h + 1), m), dx.NEAR_HOUR),
        ((wrap(h - 1), m), dx.NEAR_HOUR),
        (add(answer, 5), dx.NEAR_MINUTES),
        (add(answer, -5), dx.NEAR_MINUTES),
    ]
    pool = [(hh, mm) for hh in HOURS for mm in FIVE_MINUTES[1]]
    shown = [(answer, ""), *dx.fill(rng, choices - 1, preferred, pool, {answer})]
    rng.shuffle(shown)
    now = words(*start)
    ask = f"What time will it be in {span.said}?" if sign > 0 else f"What time was it {span.said} ago?"
    return Body(
        prompt=f"It is {now}. {ask}",
        clock=Clock(hours=start[0], minutes=start[1]),
        options=_clock_options(shown, answer, words(*answer)),
        answer=time_id(answer),
    )


def later(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _later(rng, choices, top, 1)


def earlier(rng: random.Random, choices: int) -> Body:
    return _later(rng, choices, None, -1)


# How long


DURATIONS: dict[int, str] = {
    5: "five minutes",
    10: "ten minutes",
    15: "a quarter of an hour",
    20: "twenty minutes",
    25: "twenty-five minutes",
    30: "half an hour",
    35: "thirty-five minutes",
    40: "forty minutes",
    45: "three quarters of an hour",
    50: "fifty minutes",
    55: "fifty-five minutes",
    60: "an hour",
    90: "an hour and a half",
    120: "two hours",
    180: "three hours",
    240: "four hours",
}
# The intervals a How long step asks for: whole hours, then halves, quarters, then fives.
_LONG = ((60, 120, 180), (30, 60, 90), (15, 30, 45), (5, 10, 20, 25, 35, 40, 50, 55))


def duration_said(n: int) -> str:
    return DURATIONS[n]


def _how_long(rng: random.Random, choices: int, top: int | None, face: ClockFace) -> Body:
    level = len(_LONG) - 1 if top is None else top
    span = rng.choice(_LONG[level])
    start: Time = (rng.choice(HOURS), rng.choice(_STARTS[min(level, 2)] if level < 3 else (0, 15, 30, 45)))
    end = add(start, span)
    # The slips: the end clock's own minutes (or hour) read as the length, then lengths next to the right one.
    read_end = end[1] if end[1] else end[0] * 60
    ordered = sorted(DURATIONS)
    i = ordered.index(span)
    near = [ordered[j] for j in (i - 1, i + 1) if 0 <= j < len(ordered)]
    rng.shuffle(near)
    preferred: list[tuple[int, str]] = [
        *([(read_end, dx.END_TIME)] if read_end in DURATIONS and read_end != span else []),
        *((n, dx.NEAR_NUMBER) for n in near),
    ]
    shown = [(span, ""), *dx.fill(rng, choices - 1, preferred, ordered, {span})]
    rng.shuffle(shown)
    said = duration_said(span)
    return Body(
        prompt=f"How long is it from {words(*start)} to {words(*end)}?",
        clock=Clock(hours=start[0], minutes=start[1], face=face),
        until=Clock(hours=end[0], minutes=end[1], face=face),
        options=[
            Option(
                id=f"d_{n}",
                picture=duration_said(n),
                word=duration_said(n),
                correct=n == span,
                feedback=f"Yes! It’s {said}." if n == span else f"No, that’s {duration_said(n)}.",
                distractor=why,
                reveal=f"It was {said}." if n == span else "",
            )
            for n, why in shown
        ],
        answer=f"d_{span}",
        read_aloud=True,
    )


def how_long(rng: random.Random, choices: int, top: int | None = None) -> Body:
    return _how_long(rng, choices, top, "teaching")


def how_long_digits(rng: random.Random, choices: int) -> Body:
    return _how_long(rng, choices, None, "segments")


# Time facts


class Fact(NamedTuple):
    many: int
    of: str  # "minutes"
    whole: str  # "an hour"
    level: int  # the step that first asks it


FACTS: tuple[Fact, ...] = (
    Fact(7, "days", "a week", 0),
    Fact(12, "months", "a year", 0),
    Fact(60, "minutes", "an hour", 0),
    Fact(24, "hours", "a day", 1),
    Fact(60, "seconds", "a minute", 1),
    Fact(30, "minutes", "half an hour", 2),
    Fact(15, "minutes", "a quarter of an hour", 2),
    Fact(52, "weeks", "a year", 3),
    Fact(365, "days", "a year", 3),
)
# Wrong answers a learner gives on the hundred: an hour of 100 minutes, a minute of 100 seconds (counting time in tens,
# `maths.time.misconception.decimal_time`).
_DECIMAL = {"an hour": 100, "a minute": 100, "half an hour": 50, "a day": 10}


def time_facts(rng: random.Random, choices: int, top: int | None = None) -> Body:
    level = 3 if top is None else top
    fact = rng.choice([f for f in FACTS if f.level <= level])
    others = sorted({f.many for f in FACTS if f.many != fact.many})
    preferred: list[tuple[int, str]] = [
        *([(_DECIMAL[fact.whole], dx.DECIMAL)] if fact.whole in _DECIMAL else []),
        *((n, dx.SAME_CATEGORY) for n in rng.sample(others, len(others))),  # another fact's number
    ]
    pool = [n for n in range(2, 101) if n != fact.many]
    shown = [(fact.many, ""), *dx.fill(rng, choices - 1, preferred, pool, {fact.many})]
    rng.shuffle(shown)
    said = f"There are {fact.many} {fact.of} in {fact.whole}."
    return Body(
        prompt=f"How many {fact.of} are there in {fact.whole}?",
        options=[
            Option(
                id=f"n_{n}",
                picture=str(n),
                word=str(n),
                correct=n == fact.many,
                feedback=f"Yes! {said}" if n == fact.many else f"No, not {n}.",
                distractor=why,
                reveal=said if n == fact.many else "",
            )
            for n, why in shown
        ],
        answer=f"n_{fact.many}",
    )


def facts_back(rng: random.Random, choices: int) -> Body:
    """A fact the other way: "There are 60 of these in an hour. What are they?" among units of time."""
    fact = rng.choice([f for f in FACTS if f.of != "minutes" or f.whole == "an hour"])
    units = ["seconds", "minutes", "hours", "days", "weeks", "months"]
    # A unit is right only if it is the fact's; one the same number would also fit ("60 seconds in a minute" against
    # "60 minutes in an hour") is kept out by asking only facts whose number and whole fit one unit.
    others = [u for u in units if u != fact.of]
    shown = [(fact.of, ""), *dx.fill(rng, choices - 1, [], others, {fact.of})]
    rng.shuffle(shown)
    return Body(
        prompt=f"There are {fact.many} of these in {fact.whole}. What are they?",
        options=[
            Option(
                id=f"u_{u}",
                picture=u,
                word=u,
                correct=u == fact.of,
                feedback=f"Yes! {fact.many} {u}." if u == fact.of else f"No, not {u}.",
                distractor=why,
                reveal=f"There are {fact.many} {fact.of} in {fact.whole}." if u == fact.of else "",
            )
            for u, why in shown
        ],
        answer=f"u_{fact.of}",
        read_aloud=True,
    )


# Parts of the day and the day's events


PARTS = ("morning", "afternoon", "evening", "night")
PART_PICTURES = {
    "morning": "noto:sunrise",
    "afternoon": "noto:sun",
    "evening": "noto:sunset",
    "night": "noto:crescent-moon",
}


class Event(NamedTuple):
    picture: str
    doing: str  # "eat breakfast", after "When do you"
    part: str
    order: int  # where it comes in a day


# A day's events, in order. A bath was one (0.34.0) until the owner, 2026-12-01: "you can have a bath anytime"; an
# event here is one every child does at one point in the day, so its order is not a household's habit.
EVENTS: tuple[Event, ...] = (
    Event("noto:alarm-clock", "wake up", "morning", 0),
    Event("\U0001f963", "eat breakfast", "morning", 1),
    Event("\U0001f3eb", "go to school", "morning", 2),
    Event("\U0001f96a", "eat lunch", "afternoon", 3),
    Event("\U0001f3e1", "go home from school", "afternoon", 4),
    Event("\U0001f35d", "eat dinner", "evening", 5),
    Event("\U0001f4d6", "hear a bedtime story", "evening", 7),
    Event("\U0001f634", "sleep", "night", 8),
)
# What "When do you ...?" asks about: only what happens in one part of the day for everyone, so one answer is right.
# Lunch falls at the turn of morning and afternoon; dinner is lunch in many homes and schools; a bedtime story may be
# in the evening or at night; even the sun goes down in a winter afternoon. So nothing is asked about the evening,
# which stays a choice, and the owl and the stars belong to the night by nature.
_PART_EVENTS = (
    *(e for e in EVENTS if e.doing in {"wake up", "eat breakfast", "go to school", "go home from school", "sleep"}),
    Event("\U0001f989", "hear an owl hoot", "night", 9),
    Event("\U0001f30c", "see the stars", "night", 10),
)
# The parts a round with this many tiles offers, clearest first: morning and night, then evening, then afternoon.
_PARTS_BY_TILES = {2: ("morning", "night"), 3: ("morning", "evening", "night"), 4: PARTS}


def _when(part: str) -> str:
    return "at night" if part == "night" else f"in the {part}"


def day_parts(rng: random.Random, choices: int) -> Body:
    parts = _PARTS_BY_TILES[max(2, min(4, choices))]
    event = rng.choice([e for e in _PART_EVENTS if e.part in parts])
    i = PARTS.index(event.part)
    shown = [
        (p, "" if p == event.part else dx.NEAR_IN_ORDER if abs(PARTS.index(p) - i) == 1 else dx.RANDOM) for p in parts
    ]
    rng.shuffle(shown)
    return Body(
        prompt=f"When do you {event.doing}?",
        show=event.picture,
        options=[
            Option(
                id=f"p_{p}",
                picture=PART_PICTURES[p],
                word=_when(p),
                correct=p == event.part,
                feedback=f"Yes! {_when(p).capitalize()}." if p == event.part else f"Not {_when(p)}.",
                distractor=why,
                reveal=f"We {event.doing} {_when(p)}." if p == event.part else "",
                caption=p,
            )
            for p, why in shown
        ],
        answer=f"p_{event.part}",
        read_aloud=True,
    )


def day_doing(rng: random.Random, choices: int) -> Body:
    """The other way: told the part of the day, an event that happens then picked."""
    part = rng.choice(("morning", "night"))  # what the evening holds varies by home (`_PART_EVENTS`)
    right = [e for e in _PART_EVENTS if e.part == part]
    event = rng.choice(right)
    others = [e for e in _PART_EVENTS if e.part != part]
    shown = [
        (event, ""),
        *dx.fill(rng, max(1, min(choices, 5) - 1), [], others, set(right)),
    ]  # 5: the fewest a morning or a night leaves
    rng.shuffle(shown)
    when = _when(part)
    return Body(
        prompt=f"It is {'night' if part == 'night' else f'the {part}'}. What might you be doing?",
        show=PART_PICTURES[part],
        options=[
            Option(
                id=f"e_{e.order}",
                picture=e.picture,
                word=e.doing,
                correct=e == event,
                feedback=f"Yes! We {e.doing} {when}." if e == event else f"Not {when}.",
                distractor=why,
                reveal=f"We {event.doing} {when}." if e == event else "",
                caption=e.doing,
            )
            for e, why in shown
        ],
        answer=f"e_{event.order}",
        read_aloud=True,
    )


def day_order(rng: random.Random, choices: int) -> Body:
    k = max(3, min(len(ORDINALS), choices))
    picked = sorted(rng.sample(EVENTS, k), key=lambda e: e.order)
    pieces = [Piece(id=f"e_{e.order}", picture=e.picture, word=e.doing, caption=e.doing) for e in picked]
    rng.shuffle(pieces)
    listed = ", then ".join(e.doing for e in picked)
    return Body(
        prompt="Put these in the order they happen in a day.",
        pieces=pieces,
        places=[
            Place(id=w, picture="", word=w, takes=[f"e_{e.order}"], holds=1)
            for w, e in zip(ORDINALS, picked, strict=False)
        ],
        done_feedback=f"Yes! First {listed}.",
        read_aloud=True,
    )


def day_first(rng: random.Random, choices: int) -> Body:
    picked = rng.sample(EVENTS, max(2, min(4, choices)))
    first = min(picked, key=lambda e: e.order)
    shown = [(e, "" if e == first else dx.NEAR_IN_ORDER if e.order - first.order == 1 else dx.RANDOM) for e in picked]
    return Body(
        prompt="Which of these happens first in the day?",
        options=[
            Option(
                id=f"e_{e.order}",
                picture=e.picture,
                word=e.doing,
                correct=e == first,
                feedback=f"Yes! We {e.doing} first." if e == first else f"No, {first.doing} comes before that.",
                distractor=why,
                reveal=f"We {first.doing} first." if e == first else "",
                caption=e.doing,
            )
            for e, why in shown
        ],
        answer=f"e_{first.order}",
        read_aloud=True,
    )


# 24-hour clock


def _hour24(rng: random.Random, top: int | None) -> tuple[int, int]:
    """A 24-hour time a step asks for: afternoon o'clock, then afternoon to five minutes, then any time of day."""
    level = 2 if top is None else top
    if level == 0:
        return rng.randrange(13, 24), 0
    if level == 1:
        return rng.randrange(13, 24), rng.choice(FIVE_MINUTES[1])
    return rng.randrange(24), rng.choice(FIVE_MINUTES[1])


def _wrong24(rng: random.Random, answer: tuple[int, int], choices: int) -> list[tuple[tuple[int, int], str]]:
    """The 12-hour hour left as it is (3:45 pm written 03:45, or 9 am as 21:00), the hour next to it, then any."""
    h, m = answer
    preferred: list[tuple[tuple[int, int], str]] = [
        (((h + 12) % 24, m), dx.KEPT_TWELVE),
        (((h + 1) % 24, m), dx.NEAR_HOUR),
        (((h - 1) % 24, m), dx.NEAR_HOUR),
    ]
    pool = [(hh, mm) for hh in range(24) for mm in FIVE_MINUTES[1]]
    return dx.fill(rng, choices - 1, preferred, pool, {answer})


def twenty_four(rng: random.Random, choices: int, top: int | None = None) -> Body:
    answer = _hour24(rng, top)
    shown = [(answer, ""), *_wrong24(rng, answer, choices)]
    rng.shuffle(shown)
    twelve = digits(*answer, period=True)
    said = words_of_day(*answer)
    return Body(
        prompt=f"Which 24-hour clock shows {twelve}?",
        say=f"Which 24-hour clock shows {said}?",
        clock=Clock(hours=answer[0], minutes=answer[1], face="plain", period=True),
        options=[
            Option(
                id=f"h_{t[0]:02d}{t[1]:02d}",
                picture=digits(*t, hour12=False),
                word=digits(*t, hour12=False),
                correct=t == answer,
                feedback=f"Yes! {twelve} is {digits(*t, hour12=False)}."
                if t == answer
                else f"No, that’s {words_of_day(*t)}.",
                distractor=why,
                reveal=f"{twelve} is {digits(*answer, hour12=False)}." if t == answer else "",
                clock=Clock(hours=t[0], minutes=t[1], face="segments", hour12=False),
            )
            for t, why in shown
        ],
        answer=f"h_{answer[0]:02d}{answer[1]:02d}",
    )


def twenty_four_words(rng: random.Random, choices: int) -> Body:
    """The other way: a 24-hour clock read in words with its part of the day."""
    answer = _hour24(rng, None)
    shown = [(answer, ""), *_wrong24(rng, answer, choices)]
    rng.shuffle(shown)
    said = words_of_day(*answer)
    return Body(
        prompt="What time does the clock say?",
        clock=Clock(hours=answer[0], minutes=answer[1], face="segments", hour12=False),
        options=[
            Option(
                id=f"h_{t[0]:02d}{t[1]:02d}",
                picture=words_of_day(*t),
                word=words_of_day(*t),
                correct=t == answer,
                feedback=f"Yes! It’s {said}." if t == answer else f"No, that’s {words_of_day(*t)}.",
                distractor=why,
                reveal=f"The right one was {said}." if t == answer else "",
            )
            for t, why in shown
        ],
        answer=f"h_{answer[0]:02d}{answer[1]:02d}",
        read_aloud=True,
    )


# Roman numerals


ROMAN = ("XII", "I", "II", "III", "IIII", "V", "VI", "VII", "VIII", "IX", "X", "XI")
# Numerals read the wrong way round: IV and VI, IX and XI (a clock writes four IIII, so four is not one of them).
_MIRROR = {6: 4, 9: 11, 11: 9}


def roman(n: int) -> str:
    """An hour as a clock dial writes it in Roman numerals: IIII for four, as dials do."""
    return ROMAN[n % 12]


def roman_clock(rng: random.Random, choices: int, top: int | None = None) -> Body:
    minutes = _sets(top)
    answer: Time = (rng.choice(HOURS), rng.choice(minutes))
    h, m = answer
    preferred: list[tuple[Time, str]] = [
        *([((_MIRROR[h], m), dx.ROMAN_MIRROR)] if h in _MIRROR else []),
        *wrong_times(rng, answer, choices, minutes),
    ]
    pool = [(hh, mm) for hh in HOURS for mm in minutes]
    shown = [(answer, ""), *dx.fill(rng, choices - 1, preferred, pool, {answer})]
    rng.shuffle(shown)
    said = words(*answer)
    return Body(
        prompt=f"Find {said}.", options=_clock_options(shown, answer, said, face="classic"), answer=time_id(answer)
    )


def roman_number(rng: random.Random, choices: int) -> Body:
    n = rng.choice(HOURS)
    near = [k for k in (n - 1, n + 1) if 1 <= k <= 12]
    preferred: list[tuple[int, str]] = [
        *([(_MIRROR[n], dx.ROMAN_MIRROR)] if n in _MIRROR else []),
        *((k, dx.NEAR_NUMBER) for k in near),
    ]
    shown = [(n, ""), *dx.fill(rng, choices - 1, preferred, list(HOURS), {n})]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which number is {roman(n)} on a clock?",
        say="Which number is this on a clock?",
        show=roman(n),
        options=[
            Option(
                id=f"n_{k}",
                picture=str(k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! {roman(n)} is {k}." if k == n else f"No, {roman(k)} is {k}.",
                distractor=why,
                reveal=f"{roman(n)} is {n}." if k == n else "",
            )
            for k, why in shown
        ],
        answer=f"n_{n}",
    )
