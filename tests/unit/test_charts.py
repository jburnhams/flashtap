"""Tallies, pictograms, tens and ones, number lines and equal groups (0.57.0, kinds/charts.py and kinds/structured.py):
the answer is what the drawing shows, the key is said when a picture is more than one, and a drawn tile is told apart
by its place and never by what it shows."""

import random

import pytest

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.engine import model, policy
from flashtap.mechanics import (
    BaseTenDrawing,
    GroupsDrawing,
    Mode,
    NumberLineDrawing,
    PictogramDrawing,
    TallyDrawing,
)
from flashtap.templates.domains import charts, structured
from flashtap.templates.domains.counting import word

SEEDS = range(300)


def _right(body: charts.Body) -> int:
    return int(next(o.word for o in body.options if o.correct))


@pytest.mark.parametrize("top", [charts.TALLY_TO_10, charts.TALLY_TO_20, charts.TALLY_TO_30])
@pytest.mark.parametrize("seed", SEEDS)
def test_a_tally_shows_the_answer_and_a_bundle_counted_as_one_is_a_named_slip(top: int, seed: int) -> None:
    b = charts.tally_count(random.Random(seed), 4, top)
    assert isinstance(b.drawing, TallyDrawing)
    assert b.drawing.count == _right(b) <= top
    gates = {o.word for o in b.options if o.distractor == dx.GATES_COUNTED}
    assert gates <= {str(b.drawing.count // 5 + b.drawing.count % 5)}


@pytest.mark.parametrize("top", [charts.ASK_MOST, charts.ASK_EITHER])
@pytest.mark.parametrize("seed", SEEDS)
def test_which_has_the_most_names_the_row_with_the_most_or_the_fewest(top: int, seed: int) -> None:
    b = charts.pictogram_most(random.Random(seed), 4, top)
    assert isinstance(b.drawing, PictogramDrawing)
    values = {r.label: r.value for r in b.drawing.rows}
    assert len(values) == len(b.drawing.rows) == len(b.options)  # a row for each tile, none named twice
    fewest = "fewest" in b.prompt
    assert fewest <= (top == charts.ASK_EITHER)  # "the fewest" only once the step asks for either
    want = (min if fewest else max)(values.values())
    right = next(o for o in b.options if o.correct)
    assert values[right.word] == want
    ends = [o for o in b.options if o.distractor == dx.OTHER_END]
    assert all(values[o.word] == (max if fewest else min)(values.values()) for o in ends)
    assert b.read_aloud  # the rows are words, so the tiles are read to a learner who cannot read them yet


@pytest.mark.parametrize("top", [charts.READ_TO_10, charts.READ_TO_20, charts.READ_TO_50, charts.READ_TO_100])
@pytest.mark.parametrize("seed", SEEDS)
def test_a_scaled_pictogram_says_its_key_and_the_pictures_counted_are_a_named_slip(top: int, seed: int) -> None:
    b = charts.pictogram_read(random.Random(seed), 4, top)
    assert isinstance(b.drawing, PictogramDrawing)
    each = top // charts.PICTURES_AT_MOST
    assert b.drawing.each == each
    assert all(r.value % each == 0 and r.value // each <= charts.PICTURES_AT_MOST for r in b.drawing.rows)
    assert ("stands for" in b.prompt) == (each > 1)  # the key is drawn on the graph and said in the question
    n = _right(b)
    assert n % each == 0
    assert n <= top
    assert n in {r.value for r in b.drawing.rows}
    slip = {int(o.word) for o in b.options if o.distractor == dx.PICTURES_COUNTED}
    assert all(
        int(o.word) % each == 0 for o in b.options if o.distractor != dx.PICTURES_COUNTED
    )  # on the graph's scale
    assert slip == ({n // each} if each > 1 else set())  # the pictures counted show as a tile at every scale


@pytest.mark.parametrize("seed", SEEDS)
def test_the_same_pictogram_asked_how_many_pictures_is_the_held_out_form(seed: int) -> None:
    b = charts.pictogram_count(random.Random(seed), 4)
    assert isinstance(b.drawing, PictogramDrawing)
    assert b.drawing.each == 1
    assert _right(b) in {r.value for r in b.drawing.rows}
    assert rounds.HELD_OUT[Mode.PICTOGRAM_COUNT] == "maths.data.pictogram_one"


def test_a_row_is_one_plain_word_and_no_two_rows_share_a_name() -> None:
    pool = charts._pool()  # pyright: ignore[reportPrivateUsage]
    assert len(pool) > 50
    assert all(p.title_plural.isalpha() and p.plural_checked for p in pool)
    assert len({p.title_plural for p in pool}) == len(pool)


@pytest.mark.parametrize("top", [structured.BLOCKS_TO_20, structured.BLOCKS_TO_50, structured.BLOCKS_TO_99])
@pytest.mark.parametrize("seed", SEEDS)
def test_blocks_show_the_answer_and_the_swapped_digits_are_a_named_slip(top: int, seed: int) -> None:
    b = structured.tens_ones(random.Random(seed), 4, top)
    assert isinstance(b.drawing, BaseTenDrawing)
    n = int(b.answer)
    assert (b.drawing.tens, b.drawing.ones) == divmod(n, 10)
    assert 11 <= n <= top
    for o in b.options:
        if o.distractor == dx.REVERSAL:
            assert int(o.word) == int(str(n)[::-1])
        if o.distractor == dx.ONES_DROPPED:
            assert int(o.word) == n // 10 * 10


@pytest.mark.parametrize(("top", "every"), [(10, 1), (20, 5), (100, 10)])
@pytest.mark.parametrize("seed", SEEDS)
def test_the_dot_is_on_the_answer_and_never_on_a_numbered_tick_once_ticks_are_skipped(
    top: int, every: int, seed: int
) -> None:
    b = structured.number_line(random.Random(seed), 4, top)
    assert isinstance(b.drawing, NumberLineDrawing)
    n = int(b.answer)
    assert (b.drawing.mark, b.drawing.high, b.drawing.label_every) == (n, top, every)
    assert every == 1 or n % every  # a dot that sits on a numbered tick would be read, not worked out
    near = {int(o.word) for o in b.options if o.distractor == dx.NEAREST_LABEL}
    assert all(k % every == 0 for k in near)  # the numbered ticks either side
    if top == structured.LINE_TO_100:
        assert n % 5 == 0
        assert all(int(o.word) % 5 == 0 for o in b.options)


@pytest.mark.parametrize("top", [structured.GROUPS_TO_10, structured.GROUPS_TO_25, structured.GROUPS_TO_50])
@pytest.mark.parametrize("seed", SEEDS)
def test_equal_groups_total_the_answer_and_the_groups_counted_are_a_named_slip(top: int, seed: int) -> None:
    b = structured.groups_of(random.Random(seed), 4, top)
    assert isinstance(b.drawing, GroupsDrawing)
    n = int(b.answer)
    assert n == b.drawing.groups * b.drawing.per_group <= top
    assert b.drawing.per_group == 2 or top >= structured.GROUPS_TO_25  # pairs first, then fives, then tens
    assert b.drawing.per_group != 10 or top >= structured.GROUPS_TO_50
    for o in b.options:
        if o.distractor == dx.GROUPS_COUNTED:
            assert int(o.word) == b.drawing.groups
        if o.distractor == dx.GROUP_SIZE:
            assert int(o.word) == b.drawing.per_group
    sum_ = structured.groups_sum(random.Random(seed), 4, top)
    assert eval(sum_.prompt.removeprefix("What is ").removesuffix("?")) == int(sum_.answer)  # noqa: S307 (digits and +)
    right = next(o for o in sum_.options if o.correct)
    added = [int(n) for n in sum_.prompt.removeprefix("What is ").removesuffix("?").split(" + ")]
    assert (
        right.feedback
        == f"Yes! {sum_.prompt.removeprefix('What is ').removesuffix('?')} makes {word(sum(added))}. {word(len(added)).capitalize()} times {word(added[0])} is {word(sum(added))}."
    )


@pytest.mark.parametrize("seed", SEEDS)
def test_a_drawn_tile_is_told_apart_by_its_place_and_holds_the_number_it_draws(seed: int) -> None:
    rng = random.Random(seed)
    for b in (
        structured.blocks_for_number(rng, 4),
        structured.tally_for_number(rng, 4),
        structured.line_for_number(rng, 4),
    ):
        assert [o.word for o in b.options] == list(structured.ORDINALS[: len(b.options)])
        assert len({o.id for o in b.options}) == len(b.options)
        asked = int(b.prompt.split()[-1].removesuffix("?"))
        assert b.answer == f"n{asked}"
        for o in b.options:
            d = o.drawing
            n = int(o.id.removeprefix("n"))
            if isinstance(d, BaseTenDrawing):
                assert 10 * d.tens + d.ones == n
            elif isinstance(d, TallyDrawing):
                assert d.count == n
            else:
                assert isinstance(d, NumberLineDrawing)
                assert d.mark == n


def test_the_chart_kinds_come_with_utility_28_and_older_versions_weigh_none_of_them() -> None:
    assert policy.POLICY.version >= 28
    assert {s.mode for s in policy.kept("utility@28").shapes} >= policy.CHART_KINDS
    assert not policy.CHART_KINDS & {s.mode for s in policy.kept("utility@27").shapes}
    # the numerals to five come first for every kind whose tiles are numerals; comparing groups for the rows
    assert policy.CHART_WAITS[Mode.TENS_ONES] == {"maths.numerals.same"}
    assert policy.CHART_WAITS[Mode.PICTOGRAM_MOST] == {"maths.comparison.more_fewer"}
    # and the wait survives `needs`, which keeps only skills a practice kind teaches (Same number's is that skill)
    shape = next(x for x in policy.POLICY.shapes if x.mode is Mode.TENS_ONES)
    assert "maths.numerals.same" in policy.needs(shape, model.graph(), policy.POLICY.version)
    assert Mode.TALLY_FOR_NUMBER not in policy.CHART_WAITS  # a held-out kind waits on nothing of its own
