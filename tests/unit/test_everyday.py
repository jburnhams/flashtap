"""Repeating patterns and paying with coins (kinds/everyday.py)."""

import re

import pytest

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.mechanics import CoinsDrawing, Mode
from flashtap.templates.domains import everyday

PRACTICE = [Mode.WHAT_NEXT, Mode.PAY_EXACTLY]
HELD_OUT = [Mode.MISSING_IN_PATTERN, Mode.COINS_TOTAL]


def _all(mode):
    return [rounds.at_level(mode, lvl, s) for lvl in range(len(rounds.TEMPLATES[mode].levels)) for s in range(150)]


def _row(r):
    return r.show.split(" ")


def _is_pattern(tokens):
    """True when `tokens` is some unit repeated whole at least twice from the start, a partial last run allowed."""
    return any(len(tokens) >= 2 * n and all(tokens[i] == tokens[i % n] for i in range(len(tokens))) for n in (2, 3))


def test_what_next_continues_the_pattern_and_names_the_repeat_slip():
    for r in _all(Mode.WHAT_NEXT):
        row = _row(r)
        assert row[-1] == "?"
        shown = row[:-1]
        right = next(o for o in r.options if o.correct)
        assert _is_pattern([*shown, right.picture])
        assert len({o.picture for o in r.options}) == len(r.options)
        for o in r.options:
            if o.distractor == "repeated_last":
                assert o.picture == shown[-1]


def test_missing_in_pattern_fills_the_gap_so_the_row_repeats():
    for seed in range(300):
        r = rounds.generate(Mode.MISSING_IN_PATTERN, 4, seed)
        row = _row(r)
        right = next(o for o in r.options if o.correct)
        filled = [right.picture if t == "?" else t for t in row]
        assert _is_pattern(filled)
        assert row.count("?") == 1


def test_pay_exactly_right_coins_make_the_amount_and_wrong_ones_do_not():
    coin = {"1p": 1, "2p": 2, "5p": 5, "10p": 10}
    for r in _all(Mode.PAY_EXACTLY):
        total = int(re.search(r"Pay (\d+)p", r.prompt).group(1))
        for o in r.options:
            coins = [coin[c] for c in re.findall(r"\d+p", o.picture)]
            assert (sum(coins) == total) == o.correct
            assert 1 <= len(coins) <= 4


def test_pay_exactly_first_steps_stay_to_five_pence_and_three_coins():
    for lvl in (0, 1):
        for s in range(200):
            r = rounds.at_level(Mode.PAY_EXACTLY, lvl, s)
            assert int(re.search(r"Pay (\d+)p", r.prompt).group(1)) <= 5
            assert all(len(re.findall(r"\d+p", o.picture)) <= 3 for o in r.options)


def test_coins_total_adds_the_coins_shown_and_names_counting_them():
    for seed in range(300):
        r = rounds.generate(Mode.COINS_TOTAL, 3, seed)
        coins = [int(c.removesuffix("p")) for c in r.show.split(" ")]
        right = next(o for o in r.options if o.correct)
        assert right.word == f"{sum(coins)}p"
        for o in r.options:
            if o.distractor == "coins_counted":
                assert o.word == f"{len(coins)}p"


@pytest.mark.parametrize("mode", PRACTICE)
def test_each_kind_has_a_held_out_form_and_a_band(mode):
    shape = next(x for x in policy.POLICY.shapes if x.mode is mode)
    assert shape.primary in rounds.TRANSFER
    assert mode in {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    assert mode in policy.EQUATION_KINDS


def test_held_out_kinds_are_held_out_and_the_units_are_known():
    assert all(rounds.TEMPLATES[m].held_out for m in HELD_OUT)
    assert set(everyday.UNITS) == {"AB", "AAB", "ABB", "ABC"}


def test_pay_exactly_and_the_coin_total_draw_their_coins():
    for seed in range(100):
        r = rounds.generate(Mode.PAY_EXACTLY, 3, seed)
        for o in r.options:
            assert isinstance(o.drawing, CoinsDrawing)
            assert o.word.startswith(f"{o.drawing.pence[0]}p")  # the largest first, as the words say them
            assert sum(o.drawing.pence) == int(o.id.removeprefix("c"))
        t = rounds.generate(Mode.COINS_TOTAL, 3, seed)
        assert isinstance(t.drawing, CoinsDrawing)
        assert [f"{c}p" for c in t.drawing.pence] == t.show.split(" ")


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes([Mode.COINS_TOTAL, Mode.MISSING_IN_PATTERN, Mode.PAY_EXACTLY, Mode.WHAT_NEXT])
    ):
        yield
