"""Clock rounds (kinds/clocks.py, 0.33.0): the words a time is said in, the slips the wrong clocks show, and the
numbers a step leaves on the face."""

import random

import pytest

from flashtap import distractors as dx
from flashtap import mistakes, rounds
from flashtap.mechanics import Mode
from flashtap.templates.domains import clocks

FIND = (Mode.CLOCK_HOURS, Mode.CLOCK_QUARTERS, Mode.CLOCK_FIVES)
READ = (Mode.READ_HOURS, Mode.READ_QUARTERS, Mode.READ_FIVES)


def test_a_time_is_said_as_a_learner_says_it():
    # the same words as strata-react's clockWords (tests/unit/clock-face.test.tsx there), which names the clock
    assert clocks.words(3, 0) == "three o’clock"
    assert clocks.words(3, 30) == "half past three"
    assert clocks.words(3, 15) == "quarter past three"
    assert clocks.words(3, 45) == "quarter to four"
    assert clocks.words(10, 25) == "twenty-five past ten"
    assert clocks.words(11, 55) == "five to twelve"
    assert clocks.words(12, 40) == "twenty to one"
    assert clocks.words(12, 0) == "twelve o’clock"


def test_the_hands_read_the_other_way_round():
    assert clocks.swapped((3, 0)) == (12, 15)  # short hand on 3 read as 15 minutes, long hand on 12 as the hour
    assert clocks.swapped((6, 0)) == (12, 30)
    assert clocks.swapped((3, 30)) == (6, 15)  # the short hand half way past 3, to the five below
    assert clocks.swapped((10, 25)) == (5, 50)
    assert clocks.swapped((12, 0)) == (12, 0)  # both hands up: no other time, so no trap


@pytest.mark.parametrize("mode", FIND)
def test_find_the_clock_draws_clocks_and_offers_the_hands_swapped_first(mode):
    for seed in range(200):
        r = rounds.generate(mode, 2, seed)
        right = next(o for o in r.options if o.correct)
        assert r.prompt == f"Find {right.word}."
        assert right.clock is not None
        assert all(o.clock is not None and o.picture == f"{o.clock.hours}:{o.clock.minutes:02d}" for o in r.options)
        wrong = next(o for o in r.options if not o.correct)
        flipped = clocks.swapped((right.clock.hours, right.clock.minutes))
        if flipped != (right.clock.hours, right.clock.minutes):
            assert wrong.distractor == dx.SWAPPED_HANDS
            assert mistakes.traps(r) == {mistakes.CLOCK_HANDS: [wrong.id]}
        assert not r.read_aloud  # hearing a tile's time would give it away
        assert not r.say_on_hover


def test_past_and_to_are_offered_the_other_way_round():
    r = next(r for seed in range(100) if (r := rounds.generate(Mode.CLOCK_QUARTERS, 4, seed)).answer == "t_0315")
    assert {o.word: o.distractor for o in r.options}["quarter to three"] == dx.PAST_TO


@pytest.mark.parametrize("mode", READ)
def test_what_time_shows_a_clock_and_reads_the_times(mode):
    r = rounds.generate(mode, 3, 5)
    right = next(o for o in r.options if o.correct)
    assert r.clock is not None
    assert clocks.words(r.clock.hours, r.clock.minutes) == right.word
    assert all(o.clock is None and o.picture == o.word for o in r.options)
    assert r.read_aloud
    assert r.say_on_hover
    assert r.clock.numbers == "all"


def test_a_step_takes_the_numbers_off_every_clock_together():
    steps = rounds.TEMPLATES[Mode.CLOCK_QUARTERS].levels
    assert [s.cue for s in steps] == [2, 2, 2, 2, 1, 0]
    assert steps[-1].says == "every quarter, 4 to pick from, no numbers on the clock"
    for level, numbers in ((0, "all"), (4, "quarters"), (5, "none")):
        r = rounds.at_level(Mode.CLOCK_QUARTERS, level, 3)
        assert {o.clock.numbers for o in r.options if o.clock} == {numbers}
    assert {o.clock.numbers for o in rounds.generate(Mode.CLOCK_FIVES, 4, 3).options if o.clock} == {"all"}


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.CLOCK_FIVES,
                Mode.CLOCK_HOURS,
                Mode.CLOCK_QUARTERS,
                Mode.READ_FIVES,
                Mode.READ_HOURS,
                Mode.READ_QUARTERS,
            ]
        )
    ):
        yield


def test_wrong_times_may_keep_to_the_minutes_the_step_asks():
    for seed in range(50):
        wrong = clocks.wrong_times(random.Random(seed), (8, 0), 3, (0,), own_minutes=True)
        assert len(wrong) == 2
        assert {t[1] for t, _ in wrong} == {0}
