"""Two-tile steps must not be won by a rule that skips the skill (always the smaller number, never the one shown)."""

import random

from flashtap.templates.domains import calculation, early, quantity


def _numbers(body):
    right = next(int(o.word.split()[0]) for o in body.options if o.correct)
    return right, [int(o.word.split()[0]) for o in body.options if not o.correct]


def _sides(build) -> set[bool]:
    sides = set()
    for seed in range(300):
        right, wrong = _numbers(build(random.Random(seed), 2))
        sides.add(wrong[0] > right)
    return sides


def test_two_tiles_put_the_wrong_number_on_both_sides():
    for build in (early.five_and, calculation.add_missing, calculation.take_missing):
        assert _sides(build) == {True, False}, build.__name__


def test_the_first_step_of_five_and_and_how_many_more_is_not_won_by_picking_smaller():
    for top, build in ((early.FIVE_TO_8, early.five_and), (quantity.MAKE_FIVE, quantity.how_many_more)):
        larger = []
        for seed in range(600):
            right, wrong = _numbers(build(random.Random(seed), 2, top))
            larger.append(wrong[0] > right)
        assert 0.3 < sum(larger) / len(larger) < 0.7, build.__name__


def test_frame_needs_does_not_always_offer_the_named_number():
    named = set()
    for seed in range(300):
        body = quantity.frame_needs(random.Random(seed), 2)
        right, wrong = _numbers(body)
        named.add(wrong[0] == 10 - right)
    assert named == {True, False}
