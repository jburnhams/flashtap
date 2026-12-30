"""The early number kinds (kinds/early.py): zero, two parts, five and some more, the same number laid out two ways."""

import re

import pytest

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.mechanics import BondDrawing, Mode, TenFrameDrawing
from flashtap.templates.domains import early

EARLY = [Mode.COUNT_NONE, Mode.TWO_PARTS, Mode.FIVE_AND, Mode.SAME_NUMBER_GROUP]
HELD_OUT = [Mode.EMPTY_FRAME, Mode.WHICH_BOND, Mode.FIVE_FRAME, Mode.SAME_OR_MORE]


def _levels(mode):
    return [(lvl, seed) for lvl in range(len(rounds.TEMPLATES[mode].levels)) for seed in range(150)]


def test_zero_is_met_often_and_every_step_can_show_none():
    for lvl in range(len(rounds.TEMPLATES[Mode.COUNT_NONE].levels)):
        rs = [rounds.at_level(Mode.COUNT_NONE, lvl, s) for s in range(200)]
        none = [r for r in rs if isinstance(r.drawing, TenFrameDrawing) and r.drawing.count == 0]
        assert 40 < len(none) < 130, lvl
        assert all(r.answer == str(r.drawing.count) for r in rs if isinstance(r.drawing, TenFrameDrawing))


def test_two_parts_right_pair_makes_the_whole_and_wrong_pairs_do_not():
    for lvl, seed in _levels(Mode.TWO_PARTS):
        r = rounds.at_level(Mode.TWO_PARTS, lvl, seed)
        n = int(re.search(r"make (\d+)\?", r.prompt).group(1))
        assert isinstance(r.drawing, TenFrameDrawing)
        assert r.drawing.count == n
        for o in r.options:
            x, y = (int(v) for v in re.findall(r"\d+", o.word))
            assert (x + y == n) == o.correct
            assert min(x, y) >= 1


def test_which_bond_is_the_one_for_the_frame_and_every_bond_adds_up():
    for seed in range(300):
        for choices in (2, 3):
            r = rounds.generate(Mode.WHICH_BOND, choices, seed)
            assert isinstance(r.drawing, TenFrameDrawing)
            assert len(r.options) == choices
            for o in r.options:
                assert isinstance(o.drawing, BondDrawing)
                assert o.drawing.whole is None  # a printed whole was matched to the count
                assert sum(p or 0 for p in o.drawing.parts) == int(o.id[1:])
                assert (sum(p or 0 for p in o.drawing.parts) == r.drawing.count) == o.correct


def test_five_and_asks_for_the_count_past_five():
    for lvl, seed in _levels(Mode.FIVE_AND):
        r = rounds.at_level(Mode.FIVE_AND, lvl, seed)
        assert isinstance(r.drawing, TenFrameDrawing)
        assert 6 <= r.drawing.count <= 10
        assert int(r.answer) == r.drawing.count - 5


def test_five_frame_has_one_frame_of_five_and_more():
    for seed in range(300):
        r = rounds.generate(Mode.FIVE_FRAME, 4, seed)
        right = next(o for o in r.options if o.correct)
        assert isinstance(right.drawing, TenFrameDrawing)
        assert 6 <= right.drawing.count <= 10
        assert len({o.drawing.count for o in r.options if isinstance(o.drawing, TenFrameDrawing)}) == len(r.options)


def test_empty_frame_answer_has_no_counters():
    for seed in range(100):
        r = rounds.generate(Mode.EMPTY_FRAME, 3, seed)
        right = next(o for o in r.options if o.correct)
        assert isinstance(right.drawing, TenFrameDrawing)
        assert right.drawing.count == 0


def test_same_number_right_group_is_spread_and_the_trap_is_bunched_like_the_shown_one():
    for lvl, seed in _levels(Mode.SAME_NUMBER_GROUP):
        r = rounds.at_level(Mode.SAME_NUMBER_GROUP, lvl, seed)
        shown = len(r.show.split(" ")) if " " in r.show else None
        right = next(o for o in r.options if o.correct)
        assert early.WIDE in right.picture  # the right one looks different from the shown group
        for o in r.options:
            if o.distractor == "looks_the_same":
                assert early.WIDE not in o.picture
                assert not o.correct
        assert shown is None or int(right.word.split()[0]) == shown


def test_same_or_more_judges_two_rows():
    for seed in range(300):
        r = rounds.generate(Mode.SAME_OR_MORE, 3, seed)
        top, bottom = r.show.split(early.KINDS_GAP)
        a, b = len(top.split(" ")), len(bottom.split(" "))
        assert r.answer == ("same" if a == b else "top" if a > b else "bottom")


@pytest.mark.parametrize("mode", EARLY)
def test_each_early_kind_has_a_held_out_form_and_is_in_a_band(mode):
    shape = next(x for x in policy.POLICY.shapes if x.mode is mode)
    assert shape.primary in rounds.TRANSFER
    assert mode in {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    assert mode in policy.EQUATION_KINDS


def test_held_out_kinds_are_held_out():
    for m in HELD_OUT:
        assert rounds.TEMPLATES[m].held_out


def test_five_and_shows_the_whole_as_a_tile_for_the_slip_it_names():
    seen = {
        o.distractor for lvl, seed in _levels(Mode.FIVE_AND) for o in rounds.at_level(Mode.FIVE_AND, lvl, seed).options
    }
    assert "whole_for_part" in seen


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.COUNT_NONE,
                Mode.EMPTY_FRAME,
                Mode.FIVE_AND,
                Mode.FIVE_FRAME,
                Mode.SAME_NUMBER_GROUP,
                Mode.SAME_OR_MORE,
                Mode.TWO_PARTS,
                Mode.WHICH_BOND,
            ]
        )
    ):
        yield
