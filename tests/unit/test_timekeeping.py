"""Telling the time in full (0.34.0, kinds/timekeeping.py): setting a clock's hands, digital and analogue, to the minute,
later and earlier, how long, time facts, the parts of the day, the 24-hour clock and Roman numerals."""

import pytest

from flashtap import distractors as dx
from flashtap import mistakes, rounds
from flashtap.mechanics import CHOOSE, Mechanic, Mode
from flashtap.templates.domains import timekeeping as tk
from flashtap.templates.domains.clocks import past_to, words

SETS = (Mode.SET_HOURS, Mode.SET_QUARTERS, Mode.SET_FIVES)
STATIONS = (Mode.STATION_HOURS, Mode.STATION_QUARTERS, Mode.STATION_FIVES)


def test_digits_are_written_as_a_digital_clock_writes_them():
    assert tk.digits(3, 45) == "3:45"
    assert tk.digits(15, 45) == "3:45"
    assert tk.digits(15, 45, hour12=False) == "15:45"
    assert tk.digits(9, 5, hour12=False) == "09:05"
    assert tk.digits(0, 0, period=True) == "12:00 am"
    assert tk.digits(12, 30, period=True) == "12:30 pm"


def test_a_time_of_day_says_its_part_of_the_day():
    assert [tk.day_part(h) for h in (6, 12, 17, 18, 22, 3)] == [
        "morning",
        "afternoon",
        "afternoon",
        "evening",
        "night",
        "night",
    ]
    assert tk.words_of_day(15, 30) == "half past three in the afternoon"
    assert tk.words_of_day(12, 0) == "twelve o’clock midday"
    assert tk.words_of_day(0, 0) == "twelve o’clock midnight"
    assert tk.words_of_day(23, 0) == "eleven o’clock at night"


def test_any_minute_is_said_past_or_to_the_hour():
    assert words(3, 7) == "seven minutes past three"
    assert words(3, 1) == "one minute past three"
    assert words(3, 58) == "two minutes to four"
    assert words(12, 33) == "twenty-seven minutes to one"


@pytest.mark.parametrize(
    ("mode", "step"), [*zip(SETS, (30, 15, 5), strict=True), *zip(STATIONS, (30, 15, 5), strict=True)]
)
def test_a_set_clock_round_offers_every_time_on_the_hands_grid(mode, step):
    """The clock is set, not picked: every time the minute hand can stop at is an option, judged like a tile, so the
    traps and misconceptions of reading a clock carry over to setting one."""
    for seed in range(50):
        r = rounds.generate(mode, 2, seed)
        assert r.mechanic is Mechanic.SET_CLOCK
        assert r.mechanic in CHOOSE
        assert r.clock is not None
        assert r.clock.step == step
        assert r.clock.face == ("railway" if mode in STATIONS else "teaching")
        assert {o.picture for o in r.options} == {f"{h}:{m:02d}" for h in range(1, 13) for m in range(0, 60, step)}
        right = next(o for o in r.options if o.correct)
        assert r.prompt == f"Set the clock to {right.word}."
        assert (r.clock.hours, r.clock.minutes) != tuple(map(int, right.picture.split(":")))  # never right at once
        named = {o.distractor for o in r.options if not o.correct}
        assert dx.NEAR_HOUR in named


def test_setting_a_clock_names_the_swapped_hands_and_past_for_to():
    r = next(r for s in range(200) if (r := rounds.generate(Mode.SET_QUARTERS, 2, s)).answer == "t_0315")
    by = {o.id: o.distractor for o in r.options}
    assert by["t_0315"] == ""
    flipped = past_to((3, 15))
    assert flipped is not None
    assert by[tk.time_id(flipped)] == dx.PAST_TO
    assert by["t_0415"] == by["t_0215"] == dx.NEAR_HOUR


def test_set_clock_steps_take_the_cues_away_one_by_one():
    """First the digits under the clock and every number, then every number, then the quarters, then none."""
    t = rounds.TEMPLATES[Mode.SET_FIVES]
    clocks = [rounds.at_level(Mode.SET_FIVES, level, 3).clock for level in range(len(t.levels))]
    assert all(c is not None for c in clocks)
    assert [(c.digits, c.numbers, c.minute_numbers) for c in clocks if c] == [
        (True, "all", True),
        (True, "all", True),
        (False, "all", False),
        (False, "quarters", False),
        (False, "none", False),
    ]


def test_clock_digits_shows_digits_and_offers_analogue_clocks_and_back():
    r = rounds.generate(Mode.CLOCK_DIGITS, 4, 1)
    assert r.clock is not None
    assert r.clock.face == "segments"
    assert all(o.clock is not None and o.clock.face == "teaching" for o in r.options)
    assert "o’clock" not in r.prompt
    assert ":" not in r.prompt  # the time is not said: reading it is the skill
    r = rounds.generate(Mode.DIGITS_FOR_CLOCK, 4, 1)
    assert r.clock is not None
    assert r.clock.face == "teaching"
    assert all(o.clock is not None and o.clock.face == "segments" for o in r.options)


def test_to_the_minute_asks_times_off_the_fives_and_offers_a_minute_out():
    for seed in range(100):
        r = rounds.generate(Mode.CLOCK_MINUTES, 4, seed)
        right = next(o for o in r.options if o.correct)
        assert right.clock is not None
        assert right.clock.minutes % 5
        assert any(o.distractor == dx.NEAR_MINUTES for o in r.options)


def test_later_and_earlier_add_and_take_away_on_a_12_hour_clock():
    assert tk.add((11, 30), 60) == (12, 30)
    assert tk.add((12, 45), 30) == (1, 15)
    assert tk.add((1, 15), -30) == (12, 45)
    for mode in (Mode.LATER, Mode.EARLIER):
        for seed in range(100):
            r = rounds.generate(mode, 4, seed)
            right = next(o for o in r.options if o.correct)
            assert r.clock is not None
            assert right.clock is not None
            later = (r.clock.hours % 12) * 60 + r.clock.minutes
            answer = (right.clock.hours % 12) * 60 + right.clock.minutes
            gap = (answer - later) % 720 if mode is Mode.LATER else (later - answer) % 720
            assert any(s.minutes == gap for spans in tk.SPANS for s in spans), (seed, r.prompt)


def test_how_long_shows_two_clocks_and_traps_reading_the_end_as_the_length():
    for seed in range(200):
        r = rounds.generate(Mode.HOW_LONG, 4, seed)
        assert r.clock is not None
        assert r.until is not None
        gap = ((r.until.hours % 12) * 60 + r.until.minutes - (r.clock.hours % 12) * 60 - r.clock.minutes) % 720
        assert r.answer == f"d_{gap}"
    traps = {o.distractor for s in range(200) for o in rounds.generate(Mode.HOW_LONG, 4, s).options}
    assert dx.END_TIME in traps
    r = rounds.generate(Mode.HOW_LONG_DIGITS, 4, 1)
    assert r.clock is not None
    assert r.until is not None
    assert r.clock.face == r.until.face == "segments"


def test_time_facts_offer_the_hundred_a_learner_counts_in_tens():
    r = next(r for s in range(200) if (r := rounds.generate(Mode.TIME_FACTS, 4, s)).prompt.endswith("in an hour?"))
    assert r.answer == "n_60"
    assert next(o for o in r.options if o.id == "n_100").distractor == dx.DECIMAL
    assert mistakes.shows(r, next(o for o in r.options if o.id == "n_100")) == mistakes.DECIMAL_TIME


def test_the_parts_of_the_day_and_its_events_have_one_answer():
    for seed in range(100):
        r = rounds.generate(Mode.DAY_PARTS, 4, seed)
        assert len(r.options) == 4
        r = rounds.generate(Mode.DAY_FIRST, 4, seed)
        firsts = sorted(int(o.id.split("_")[1]) for o in r.options)
        assert r.answer == f"e_{firsts[0]}"
    r = rounds.generate(Mode.DAY_ORDER, 4, 1)
    assert r.mechanic is Mechanic.SEQUENCE


def test_when_do_you_asks_only_about_what_happens_at_one_time_of_day():
    """The owner, 2026-12-01: '"when do you have a bath" Q is bad. you can have a bath anytime'. So nothing whose time
    varies by home is asked about (a bath, dinner, a bedtime story), and the evening is never the answer."""
    asked = {
        (r.say, r.answer)
        for m in (Mode.DAY_PARTS, Mode.DAY_DOING)
        for n in (2, 3, 4)
        for s in range(200)
        for r in [rounds.generate(m, n, s)]
    }
    said = " ".join(say for say, _ in asked)
    for loose in ("bath", "dinner", "bedtime", "evening"):
        assert loose not in said
    assert all(answer != "p_evening" for _, answer in asked)
    assert "have a bath" not in {e.doing for e in tk.EVENTS}


def test_the_24_hour_clock_traps_keeping_the_12_hour_time():
    traps = [
        o for s in range(200) for o in rounds.generate(Mode.TWENTY_FOUR, 4, s).options if o.distractor == dx.KEPT_TWELVE
    ]
    assert traps
    r = next(
        r
        for s in range(200)
        for r in [rounds.generate(Mode.TWENTY_FOUR, 4, s)]
        if any(o.distractor == dx.KEPT_TWELVE for o in r.options)
    )
    trap = next(o for o in r.options if o.distractor == dx.KEPT_TWELVE)
    assert mistakes.shows(r, trap) == mistakes.AM_PM


def test_roman_numerals_write_four_as_a_clock_does_and_trap_the_mirror():
    assert [tk.roman(n) for n in (4, 9, 12)] == ["IIII", "IX", "XII"]
    r = rounds.generate(Mode.ROMAN_CLOCK, 4, 1)
    assert all(o.clock is not None and o.clock.face == "classic" for o in r.options)
    mirrors = [
        (r, o)
        for s in range(300)
        for r in [rounds.generate(Mode.ROMAN_NUMBER, 4, s)]
        for o in r.options
        if o.distractor == dx.ROMAN_MIRROR
    ]
    assert mirrors
    assert all(mistakes.shows(r, o) == mistakes.ROMAN_ORDER for r, o in mirrors)


def test_every_new_time_kind_is_a_seeded_round_that_rebuilds():
    for mode in (*SETS, *STATIONS, Mode.CLOCK_DIGITS, Mode.LATER, Mode.HOW_LONG, Mode.TWENTY_FOUR, Mode.ROMAN_CLOCK):
        r = rounds.generate(mode, 3, 11)
        assert rounds.generate(mode, 3, 11) == r


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.CLOCK_DIGITS,
                Mode.CLOCK_MINUTES,
                Mode.DAY_DOING,
                Mode.DAY_FIRST,
                Mode.DAY_ORDER,
                Mode.DAY_PARTS,
                Mode.DIGITS_FOR_CLOCK,
                Mode.EARLIER,
                Mode.HOW_LONG,
                Mode.HOW_LONG_DIGITS,
                Mode.LATER,
                Mode.ROMAN_CLOCK,
                Mode.ROMAN_NUMBER,
                Mode.SET_FIVES,
                Mode.SET_HOURS,
                Mode.SET_QUARTERS,
                Mode.STATION_FIVES,
                Mode.STATION_HOURS,
                Mode.STATION_QUARTERS,
                Mode.TIME_FACTS,
                Mode.TWENTY_FOUR,
            ]
        )
    ):
        yield


@pytest.fixture
def _specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            (Mode.DAY_AFTER, Mode.MONTH_AFTER, Mode.TODAY, Mode.TOMORROW, Mode.DAYS, Mode.ROMAN_CLOCK)
        )
    ):
        yield


@pytest.mark.usefixtures("_specs")
def test_the_name_a_date_question_gives_is_never_a_tile():
    for mode in (Mode.DAY_AFTER, Mode.MONTH_AFTER, Mode.TODAY, Mode.TOMORROW):
        for seed in range(300):
            r = rounds.generate(mode, 3, seed)
            assert not any(o.word in r.prompt for o in r.options), (mode, seed, r.prompt)


@pytest.mark.usefixtures("_specs")
def test_days_that_run_over_sunday_carry_no_numbers():
    wrapped = 0
    for seed in range(100):
        r = rounds.at_level(Mode.DAYS, 4, seed)
        words = {p.word for p in r.pieces}
        if {"Sunday", "Monday"} <= words and len(words) < 7:
            wrapped += 1
            assert not any(p.caption for p in r.pieces)
    assert wrapped


@pytest.mark.usefixtures("_specs")
def test_a_clock_step_asks_the_minutes_it_adds():
    for level, new in ((2, {15, 45}), (4, set(range(5, 60, 5)) - {15, 30, 45})):
        for seed in range(50):
            r = rounds.at_level(Mode.ROMAN_CLOCK, level, seed)
            right = next(o for o in r.options if o.correct)
            assert int(right.id[-2:]) in new, r.prompt
