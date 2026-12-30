"""Rounds that gave the answer away: a tile over the step's range, a number printed or said, one tile unlike the rest."""

import random
import re
from collections.abc import Callable

import pytest

from flashtap.kinds import Body
from flashtap.templates.domains import (
    calculation,
    choose,
    counting,
    early,
    equations,
    fractions,
    quantity,
    structured,
    timekeeping,
)

SEEDS = range(200)


def _tiles(body: Body) -> list[int]:
    return [int(o.id.lstrip("n")) for o in body.options]


@pytest.mark.parametrize(("top", "most"), [(0, 5), (1, 10), (2, 10), (3, 20)])
@pytest.mark.parametrize("fn", [calculation.add_missing, calculation.take_missing])
def test_missing_number_tiles_stay_in_range(fn: Callable[[random.Random, int, int], Body], top: int, most: int) -> None:
    for seed in SEEDS:
        assert all(k <= most for k in _tiles(fn(random.Random(seed), 4, top)))


def test_add_has_no_zero_addend() -> None:
    for seed in SEEDS:
        assert "0" not in calculation.add(random.Random(seed), 4).prompt.replace(" = ?", "").split(" + ")


def test_make_balance_answer_is_not_printed() -> None:
    for seed in SEEDS:
        body = equations.make_balance(random.Random(seed), 4)
        printed = re.findall(r"\d+", body.prompt)
        assert len(printed) == 3
        assert body.answer.lstrip("n") not in printed


def test_gap_filled_has_one_question_mark_meaning() -> None:
    body = equations.gap_filled(random.Random(1), 3)
    assert "?" not in body.prompt
    assert all("□" in o.picture for o in body.options)


def test_two_tile_sum_gap_answer_is_not_always_smaller() -> None:
    bodies = [equations.sum_gap(random.Random(s), 2, equations.GAP_LAST) for s in SEEDS]
    smaller = sum(int(b.answer.lstrip("n")) == min(_tiles(b)) for b in bodies)
    assert 0 < smaller < len(SEEDS)


def test_counting_steps_offer_no_number_from_the_board() -> None:
    for seed in SEEDS:
        body = counting.count_steps(random.Random(seed), 4)
        assert body.run is not None
        shown = set(body.run) - {"?"}
        assert not shown & {o.word for o in body.options if not o.correct}


@pytest.mark.parametrize("fn", [choose.quick_dots, choose.which_group])
def test_no_tile_over_the_step(fn: Callable[[random.Random, int, int], Body]) -> None:
    for seed in SEEDS:
        assert max(_tiles(fn(random.Random(seed), 3, 4))) <= 4


def test_word_to_number_and_blocks_keep_to_top() -> None:
    for seed in SEEDS:
        assert max(_tiles(counting.word_to_number(random.Random(seed), 4, 20))) <= 20
        assert max(_tiles(structured.blocks_for_number(random.Random(seed), 4, 40))) <= 40


def test_match_number_does_not_say_the_number() -> None:
    assert not re.search(r"\d", quantity.match_number(random.Random(3), 3).say)


def test_two_tile_share_offers_no_whole() -> None:
    for seed in SEEDS:
        body = fractions.share_count(random.Random(seed), 2)
        assert len(body.show.split(" ")) not in _tiles(body)


def test_two_tile_same_number_is_not_told_by_the_spread() -> None:
    for seed in SEEDS:
        body = early.same_number(random.Random(seed), 2)
        assert [o.group.spread for o in body.options if o.group] == [True, True]
    counts = [
        (len(right.group.items), len(other.group.items))
        for body in (early.same_number(random.Random(s), 2) for s in SEEDS)
        for right, other in [sorted(body.options, key=lambda o: not o.correct)]
        if right.group and other.group
    ]
    assert {r > o for r, o in counts} == {True, False}


def test_low_ceilings_still_fill_the_tiles() -> None:
    for seed in SEEDS:
        assert len(structured.blocks_for_number(random.Random(seed), 4, 12).options) == 4
        assert len(timekeeping.how_long_digits(random.Random(seed), 8, 0).options) == 8


def test_two_tile_take_away_gap_answer_is_not_told_by_size() -> None:
    bodies = [equations.sum_gap(random.Random(s), 2, equations.TAKE_AWAY_GAP) for s in range(600)]
    for first_gap in (True, False):  # each gap position, or its place tells which tile to take
        asked = [b for b in bodies if b.prompt.startswith("?") is first_gap]
        smaller = sum(int(b.answer.lstrip("n")) == min(_tiles(b)) for b in asked)
        assert 0 < smaller < len(asked)
