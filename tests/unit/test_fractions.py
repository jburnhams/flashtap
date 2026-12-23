"""Halves and quarters (kinds/fractions.py, 0.35.0): what each kind asks, what its steps widen, and the wrong answers
each slip would give."""

import random

import pytest

from flashtap import distractors as dx
from flashtap import mistakes, rounds
from flashtap.mechanics import Mechanic, Mode
from flashtap.templates.domains import fractions

SEEDS = range(300)


def right(r: rounds.Round) -> rounds.Option:
    return next(o for o in r.options if o.correct)


@pytest.mark.parametrize(("mode", "parts"), [(Mode.HALVES, 2), (Mode.QUARTERS, 4)])
def test_find_the_half_or_quarter_shows_one_equal_part_shaded_among_unequal_ones_and_other_fractions(mode, parts):
    for seed in SEEDS:
        r = rounds.at_level(mode, 4, seed)
        f = right(r).fraction
        assert f is not None
        assert (f.parts, len(f.shaded), f.cut != "unequal") == (parts, 1, True)
        for o in r.options:
            assert o.fraction is not None
            if o.correct:
                continue
            wrong = o.fraction
            assert (wrong.parts, len(wrong.shaded)) != (parts, 1) or wrong.cut == "unequal", seed
        # the trap a learner who counts parts and not their size falls into is always there
        assert any(o.distractor == dx.UNEQUAL_PARTS for o in r.options)
        assert mistakes.UNEQUAL_PARTS in mistakes.traps(r)


def test_the_first_steps_draw_circles_and_rectangles_in_strips_and_the_last_mixes_shapes():
    first = [rounds.at_level(Mode.HALVES, 0, s) for s in SEEDS]
    assert {o.fraction.shape for r in first for o in r.options if o.fraction} <= {"circle", "rectangle"}
    assert {right(r).fraction.cut for r in first if right(r).fraction} == {"strips"}
    middle = [rounds.at_level(Mode.HALVES, 2, s) for s in SEEDS]
    assert all(len({o.fraction.shape for o in r.options if o.fraction}) == 1 for r in middle)  # one shape a round
    assert {right(r).fraction.cut for r in middle if right(r).fraction} >= {"strips", "rows", "diagonal"}
    last = [rounds.at_level(Mode.HALVES, 4, s) for s in SEEDS]
    assert any(len({o.fraction.shape for o in r.options if o.fraction}) > 1 for r in last)


@pytest.mark.parametrize(("mode", "parts"), [(Mode.HALF_OF, 2), (Mode.QUARTER_OF, 4)])
def test_half_of_puts_any_half_of_the_whole_pile_on_the_plate(mode, parts):
    t = rounds.TEMPLATES[mode]
    for level, step in enumerate(t.levels):
        wholes = set()
        for seed in SEEDS:
            r = rounds.at_level(mode, level, seed)
            assert r.mechanic is Mechanic.GIVE_N
            plate = r.places[0]
            whole = len(r.pieces)
            wholes.add(whole)
            assert whole % parts == 0
            assert whole <= (step.top or whole)
            assert plate.holds == whole // parts
            assert set(plate.takes) == {p.id for p in r.pieces}  # any of them: which ones is not the skill
        assert max(wholes) == step.top


def test_a_fair_share_is_the_same_on_each_plate_among_unfair_ones_and_shares_that_leave_some_over():
    for seed in SEEDS:
        r = rounds.at_level(Mode.FAIR_SHARE, 3, seed)
        plates = r.prompt.split(" between ")[1].split()[0]
        assert plates == "3"
        shares = {o.id: tuple(int(x) for x in o.id[1:].split("_")) for o in r.options if o.id != "none"}
        whole = r.show.count(" ") + 1
        if r.answer == "none":  # an amount that cannot be shared fairly: every share tile is wrong
            assert whole % 3
            assert not any(o.correct for o in r.options if o.id != "none")
            continue
        good = shares[r.answer]
        assert len(set(good)) == 1
        assert sum(good) == whole
        for o in r.options:
            if o.id == "none":
                continue
            if o.distractor == dx.UNEQUAL_SHARE:
                assert len(set(shares[o.id])) > 1
                assert sum(shares[o.id]) == sum(good)
            if o.distractor == dx.LEFT_OVER:
                assert sum(shares[o.id]) < sum(good)
    assert {rounds.at_level(Mode.FAIR_SHARE, 0, s).prompt.split(" between ")[1][0] for s in SEEDS} == {"2"}


@pytest.mark.parametrize(("mode", "words"), [(Mode.NAME_HALF, "one half"), (Mode.NAME_QUARTER, "one quarter")])
def test_what_part_names_the_shape_or_says_unequal_parts_and_never_says_not_halves(mode, words):
    answers = set()
    for seed in SEEDS:
        r = rounds.generate(mode, 4, seed)
        assert r.fraction is not None
        assert r.read_aloud
        answers.add(right(r).word)
        for o in r.options:
            assert o.picture == o.word
            assert "not" not in o.word  # the owner (2026-12-10): no "not halves" tile
            assert "not two parts" not in o.feedback
        if r.fraction.cut == "unequal":
            assert right(r).word == "unequal parts"
            # the half beside an uneven shape is the trap, the other fractions are not
            assert all(
                o.distractor == (dx.UNEQUAL_PARTS if o.word == words else dx.OTHER_FRACTION)
                for o in r.options
                if not o.correct
            )
        else:
            assert right(r).word == words
            # an equal cut is never "unequal parts", and that tile is offered beside it as a wrong one
            assert all(o.word != "unequal parts" or o.distractor == dx.UNEQUAL_PARTS for o in r.options)
    assert answers == {words, "unequal parts"}


def test_how_many_kinds_offer_the_whole_and_for_a_quarter_the_half():
    for seed in SEEDS:
        r = rounds.generate(Mode.QUARTER_COUNT, 4, seed)
        whole = r.show.count(" ") + 1
        assert int(right(r).word) * 4 == whole
        why = {int(o.word): o.distractor for o in r.options}
        assert why.get(whole) == dx.WHOLE_AMOUNT
        assert why.get(whole // 2) == dx.OTHER_FRACTION
        h = rounds.generate(Mode.HALF_COUNT, 3, seed)
        assert int(right(h).word) * 2 == h.show.count(" ") + 1
        s = rounds.generate(Mode.SHARE_COUNT, 3, seed)
        plates = int(s.prompt.split(" between ")[1].split()[0])
        assert int(right(s).word) * plates == s.show.count(" ") + 1


def test_fraction_words_say_a_fraction_as_strata_react_does():
    assert fractions.fraction_words(1, 2) == "one half"
    assert fractions.fraction_words(2, 2) == "two halves"
    assert fractions.fraction_words(3, 4) == "three quarters"
    assert fractions.fraction_words(1, 1) == "one whole"
    assert fractions.fraction_words(0, 4) == "none"


def test_every_cut_drawn_is_one_strata_react_draws_as_equal_for_its_shape():
    rng = random.Random(1)
    for shape in fractions.OUTLINES:
        for parts in (2, 3, 4):
            for top in (fractions.FIRST_SHAPES, fractions.EVERY_CUT, None):
                cut = fractions._cut_for(rng, shape, parts, top)  # pyright: ignore[reportPrivateUsage]
                assert cut != "unequal"
                if cut == "grid":
                    assert parts == 4
                if cut == "diagonal":
                    assert parts in (2, 4)
                    assert shape in ("square", "rectangle")


def test_a_kind_lays_out_four_tiles_at_most():
    for mode in (Mode.HALVES, Mode.FAIR_SHARE, Mode.NAME_HALF, Mode.HALF_COUNT, Mode.SHARE_COUNT):
        assert len(rounds.generate(mode, rounds.MAX_CHOICES, 3).options) == fractions.MOST
        assert rounds.TEMPLATES[mode].most == fractions.MOST


def test_a_fair_share_miss_counts_what_is_left_over_or_says_the_plates_differ() -> None:
    for seed in SEEDS:
        r = rounds.at_level(Mode.FAIR_SHARE, 3, seed)
        whole = int(r.prompt.split("shares the ")[1].split(" ")[0])
        for o in r.options:
            if o.correct or o.id == "none":
                continue
            shared = sum(int(x) for x in o.id[1:].split("_"))
            uneven = len(set(o.id[1:].split("_"))) > 1
            if uneven:
                assert o.feedback.startswith("No, that’s not the same on each plate.")
                assert ("leaves" in o.feedback) == (shared < whole)
            elif shared < whole:
                assert o.feedback.startswith(f"No, that leaves {whole - shared} over. ")
            else:
                assert "not the same on each plate" in o.feedback


def test_from_the_second_step_a_tile_says_it_cannot_be_shared_equally_and_is_right_only_when_it_cannot():
    cannot = can = 0
    for seed in SEEDS:
        assert all(o.id != "none" for o in rounds.at_level(Mode.FAIR_SHARE, 0, seed).options)  # the first step has none
        for lvl in (1, 2, 3):
            r = rounds.at_level(Mode.FAIR_SHARE, lvl, seed)
            whole = r.show.count(" ") + 1
            plates = int(r.prompt.split(" between ")[1].split()[0])
            none = next(o for o in r.options if o.id == "none")
            assert none.correct == (whole % plates != 0) == (r.answer == "none")
            assert sum(o.correct for o in r.options) == 1
            if none.correct:
                cannot += 1
                assert "left over" in none.feedback
                assert all(sum(int(x) for x in o.id[1:].split("_")) <= whole for o in r.options if o.id != "none")
            else:
                can += 1
                assert none.distractor == dx.CANT_SHARE
                assert "can be shared" in none.feedback
    assert cannot > 0
    assert can > cannot


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.FAIR_SHARE,
                Mode.HALF_COUNT,
                Mode.HALF_OF,
                Mode.HALVES,
                Mode.NAME_HALF,
                Mode.NAME_QUARTER,
                Mode.QUARTERS,
                Mode.QUARTER_COUNT,
                Mode.QUARTER_OF,
                Mode.SHARE_COUNT,
            ]
        )
    ):
        yield
