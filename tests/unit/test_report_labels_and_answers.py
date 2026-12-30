"""Wrong-tap lines, labels, distractors and given-away answers reported by the authoring and review agents."""

import random

from flashtap.mechanics import BondDrawing
from flashtap.templates.domains import early, equations, everyday, place, starter, timekeeping

SEEDS = range(80)


def test_box_and_first_sound_rounds_have_a_wrong_line() -> None:
    for seed in SEEDS:
        assert "listen" in place.first_sounds(random.Random(seed), 3).miss
        assert place.letter_box(random.Random(seed), 3).miss.startswith("Say each picture.")


def test_a_middle_gap_is_not_said_to_carry_the_pattern_on() -> None:
    body = everyday.missing_in_pattern(random.Random(1), 3)
    assert next(o.reveal for o in body.options if o.correct) == "That one fills the gap."


def test_equation_wrong_lines_say_what_to_check() -> None:
    for seed in SEEDS:
        for make in (equations.sign, equations.true_sentence, equations.sign_words, equations.gap_filled):
            body = make(random.Random(seed), 3)
            assert all(o.feedback != "No, look again." for o in body.options)


def test_equal_numbers_are_not_said_to_have_a_bigger_one() -> None:
    equal = 0
    for seed in SEEDS:
        body = equations.sign(random.Random(seed), 3)
        right = next(o for o in body.options if o.correct)
        if right.id == "seq":
            equal += 1
            assert all("which number is bigger" not in o.feedback for o in body.options)
    assert equal


def test_which_bond_tiles_print_no_whole() -> None:
    for seed in SEEDS:
        body = early.which_bond(random.Random(seed), 3)
        drawings = [o.drawing for o in body.options]
        assert all(isinstance(d, BondDrawing) and d.whole is None for d in drawings)
        assert len({o.word for o in body.options}) == len(body.options)


def test_two_shape_pairs_are_never_identical_pictures() -> None:
    # Three pairs need the diamond, which has one colour: only circle and square have two.
    for seed in SEEDS:
        body = starter.shape_twins(random.Random(seed), 2)
        places = {p.takes[0]: p.picture for p in body.places}
        assert all(places[piece.id] != piece.picture for piece in body.pieces)


def test_sleep_is_never_a_wrong_answer_for_the_morning() -> None:
    morning = 0
    for seed in SEEDS:
        body = timekeeping.day_doing(random.Random(seed), 5)
        if body.prompt.startswith("It is the morning"):
            morning += 1
            assert "sleep" not in {o.word for o in body.options}
            assert len(body.options) == 5
    assert morning
