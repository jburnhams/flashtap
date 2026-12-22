"""Numerals and quantities, and the ten frame that makes five or ten (kinds/quantity.py)."""

import pytest

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.mechanics import Mechanic, Mode, TenFrameDrawing

PRACTICE = [Mode.MATCH_NUMBER, Mode.FRAMES_AND_NUMBERS, Mode.HOW_MANY_MORE]
HELD_OUT = [Mode.FRAME_FOR_NUMBER, Mode.FRAME_NEEDS]


def _levels(mode):
    return [(lvl, seed) for lvl in range(len(rounds.TEMPLATES[mode].levels)) for seed in range(150)]


def test_match_number_shows_the_numeral_and_the_right_group_has_that_many():
    for lvl, seed in _levels(Mode.MATCH_NUMBER):
        r = rounds.at_level(Mode.MATCH_NUMBER, lvl, seed)
        top = rounds.TEMPLATES[Mode.MATCH_NUMBER].levels[lvl].top
        assert r.show.isdigit()
        assert 1 <= int(r.show) <= top
        right = next(o for o in r.options if o.correct)
        assert len(right.picture.split(" ")) == int(r.show)
        sizes = [len(o.picture.split(" ")) for o in r.options]
        assert len(set(sizes)) == len(sizes)  # no two groups the same size
        assert r.answer == right.id


def test_match_number_wrong_groups_are_near_the_numeral_first():
    near = 0
    for seed in range(300):
        r = rounds.at_level(Mode.MATCH_NUMBER, 2, seed)
        n = int(r.show)
        near += sum(1 for o in r.options if not o.correct and o.distractor == "near_number")
        assert any(abs(len(o.picture.split(" ")) - n) == 1 for o in r.options if not o.correct)
    assert near > 300


def test_frames_and_numbers_pair_each_frame_with_its_numeral():
    for lvl, seed in _levels(Mode.FRAMES_AND_NUMBERS):
        r = rounds.at_level(Mode.FRAMES_AND_NUMBERS, lvl, seed)
        assert r.mechanic is Mechanic.MATCH_PAIRS
        assert len(r.pieces) == len(r.places) == rounds.TEMPLATES[Mode.FRAMES_AND_NUMBERS].levels[lvl].choices
        for p in r.pieces:
            assert isinstance(p.drawing, TenFrameDrawing)
            place = next(x for x in r.places if p.id in x.takes)
            assert place.picture == str(p.drawing.count)
        assert len({p.drawing.count for p in r.pieces if isinstance(p.drawing, TenFrameDrawing)}) == len(r.pieces)


def test_how_many_more_asks_for_the_gap_and_offers_the_counters_there_as_a_slip():
    seen: set[str] = set()
    for lvl, seed in _levels(Mode.HOW_MANY_MORE):
        r = rounds.at_level(Mode.HOW_MANY_MORE, lvl, seed)
        whole = rounds.TEMPLATES[Mode.HOW_MANY_MORE].levels[lvl].top
        assert isinstance(r.drawing, TenFrameDrawing)
        assert int(r.answer) == whole - r.drawing.count
        assert 1 <= r.drawing.count < whole
        seen |= {o.distractor for o in r.options}
    assert "whole_for_part" in seen


def test_frame_for_number_and_frame_needs_have_one_right_frame():
    for seed in range(300):
        r = rounds.generate(Mode.FRAME_FOR_NUMBER, 4, seed)
        right = next(o for o in r.options if o.correct)
        assert isinstance(right.drawing, TenFrameDrawing)
        assert right.drawing.count == int(r.show)
        r = rounds.generate(Mode.FRAME_NEEDS, 4, seed)
        right = next(o for o in r.options if o.correct)
        assert isinstance(right.drawing, TenFrameDrawing)
        assert len({o.drawing.count for o in r.options if isinstance(o.drawing, TenFrameDrawing)}) == len(r.options)
        assert [o.correct for o in r.options].count(True) == 1


def test_the_top_step_of_match_number_reads_nothing_out():
    levels = rounds.TEMPLATES[Mode.MATCH_NUMBER].levels
    assert levels[-1].unaided
    assert not any(lv.unaided for lv in levels[:-1])
    for level, lv in enumerate(levels):
        assert rounds.at_level(Mode.MATCH_NUMBER, level, 3).say_on_hover == (not lv.unaided)


@pytest.mark.parametrize("mode", PRACTICE)
def test_each_kind_is_a_practice_kind_in_a_band_with_a_held_out_form(mode):
    shape = next(x for x in policy.POLICY.shapes if x.mode is mode)
    assert shape.primary in rounds.TRANSFER
    assert mode in {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    assert mode in policy.QUANTITY_KINDS
    assert mode not in {m for _, modes in pathway.bands_for(39) for m in modes}


def test_held_out_kinds_are_held_out_and_never_in_a_band():
    banded = {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    for m in HELD_OUT:
        assert rounds.TEMPLATES[m].held_out
        assert m not in banded
        assert m in policy.QUANTITY_KINDS


def test_the_two_skills_sit_where_the_research_puts_them():
    assert pathway.band_of_skill()["maths.numerals.quantity"] < pathway.band_of_skill()["maths.composition.ten_frames"]


@pytest.mark.parametrize("version", [30, 31, 32, 39])
def test_replayed_policies_decide_without_the_quantity_kinds(version):
    banded = {m for _, modes in pathway.bands_for(version) for m in modes}
    assert not banded & set(PRACTICE)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [Mode.FRAMES_AND_NUMBERS, Mode.FRAME_FOR_NUMBER, Mode.FRAME_NEEDS, Mode.HOW_MANY_MORE, Mode.MATCH_NUMBER]
        )
    ):
        yield
