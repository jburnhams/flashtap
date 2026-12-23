"""Find the number (0.67.0): hear a number, find its numeral: the one kind that practises `maths.numerals.recognise`."""

import re

import pytest

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.kinds import SPEAKER
from flashtap.mechanics import Mode

SKILL = "maths.numerals.recognise"
STEPS = len(rounds.TEMPLATES[Mode.FIND_NUMBER].levels)


def _rounds(mode: Mode, level: int):
    return [rounds.at_level(mode, level, seed) for seed in range(60)]


def test_find_number_is_the_skills_practice_kind_and_hear_a_number_its_held_out_form() -> None:
    assert rounds.TEMPLATES[Mode.FIND_NUMBER].skills[0][0] == SKILL
    assert not rounds.TEMPLATES[Mode.FIND_NUMBER].held_out
    assert rounds.TRANSFER[SKILL] is Mode.HEAR_NUMBER


@pytest.mark.parametrize(
    ("mode", "level"),
    [(m, i) for m in (Mode.FIND_NUMBER, Mode.HEAR_NUMBER) for i in range(len(rounds.TEMPLATES[m].levels))],
)
def test_the_numeral_is_said_and_never_printed_or_matched(mode: Mode, level: int) -> None:
    """A numeral shown or printed in the prompt makes it matching; the number is only said, and hovering a tile says
    nothing, as hearing a numeral would be the answer."""
    for r in _rounds(mode, level):
        right = next(o for o in r.options if o.correct)
        assert right.word in re.findall(r"\d+", r.say)
        assert not re.search(r"\d", r.prompt)
        assert right.picture != r.show
        assert not r.say_on_hover
        assert not r.read_aloud


def test_the_first_steps_show_the_pictures_to_count_and_the_rest_only_say_the_number() -> None:
    levels = rounds.TEMPLATES[Mode.FIND_NUMBER].levels
    assert [lv.heard for lv in levels] == [False, False, True, True, True]
    for level, lv in enumerate(levels):
        for r in _rounds(Mode.FIND_NUMBER, level):
            n = int(next(o for o in r.options if o.correct).word)
            if lv.heard:
                assert r.show == "noto:speaker-high-volume"
                assert r.prompt == "Listen, then tap the number."
            else:
                assert len(r.show.split()) == n  # the group the number makes, to count against


def test_the_steps_widen_the_numbers_up_to_ten_and_no_further() -> None:
    tops = [max(int(o.word) for r in _rounds(Mode.FIND_NUMBER, i) for o in r.options) for i in range(STEPS)]
    assert tops == sorted(tops)
    assert tops[0] <= 3
    assert tops[-1] == 10  # the range `maths.numerals.recognise` is defined over
    assert all(int(o.word) >= 1 for r in _rounds(Mode.FIND_NUMBER, STEPS - 1) for o in r.options)


def test_six_and_nine_are_offered_for_each_other_from_the_third_step() -> None:
    """The kind's probe for `reversal_6_9` (mistakes.PROBES) needs a round that can offer the turned-over numeral."""
    flips = [
        o
        for r in _rounds(Mode.FIND_NUMBER, 3)
        if next(x for x in r.options if x.correct).word in {"6", "9"}
        for o in r.options
        if o.distractor == dx.REVERSAL
    ]
    assert flips


def test_hear_a_number_says_it_in_a_few_other_words_and_shows_nothing() -> None:
    said = {r.say.replace(next(o for o in r.options if o.correct).word, "N") for r in _rounds(Mode.HEAR_NUMBER, 1)}
    assert said == {"Which one is N?", "Point to N.", "Can you show me N?"}
    assert all(r.show == SPEAKER for r in _rounds(Mode.HEAR_NUMBER, 1))


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.FIND_NUMBER, Mode.HEAR_NUMBER])):
        yield
