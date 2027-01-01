"""`fair`, `only_ten` and `none_share`: number rounds no tile of which gives itself away (docs/template-controls.md)."""

from __future__ import annotations

import random
from typing import Any

import pytest
from pydantic import ValidationError
from strata_python.templates import BuiltRound, Step, VerificationContext, Wording

from flashtap.mechanics import Mode
from flashtap.templates.domains import counting
from flashtap.templates.families import maths_early_place as family
from flashtap.templates.families.fractions_measures_space import MoneyPickParams
from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import build_template_round, built_round_to_api
from tests import _synthetic as syn

SEEDS = range(300)


def _rounds(ref: str, choices: int = 3, **params: Any) -> list[BuiltRound]:
    gen = default_registry().get(ref, 1)
    step = Step(label="s", scaffolding="independent", choices=choices)
    p = gen.ParamsModel.model_validate(params)
    return [
        gen.generate(VerificationContext(), p, gen.DataModel(), Wording(), step, random.Random(seed)) for seed in SEEDS
    ]


def _numbers(text: str) -> list[int]:
    return [int(w) for w in "".join(c if c.isdigit() else " " for c in text).split()]


def _tiles(r: BuiltRound) -> set[int]:
    return {_numbers(o.id)[0] for o in r.options}


@pytest.mark.parametrize("choices", [2, 3, 4])
def test_a_fair_bond_offers_neither_the_part_shown_nor_the_whole(choices: int) -> None:
    for r in _rounds("flashtap.calculation", choices, variant="bonds_10", fair=True):
        part, whole = _numbers(r.prompt)
        right = whole - part
        assert len(r.options) == choices
        assert whole not in _tiles(r)
        assert part == right or part not in _tiles(r)
        assert max(_tiles(r)) < whole
    assert any(_numbers(r.prompt)[0] in _tiles(r) for r in _rounds("flashtap.calculation", variant="bonds_10"))


@pytest.mark.parametrize("choices", [2, 3, 4])
def test_a_small_fair_bond_still_fills_its_tiles(choices: int) -> None:
    for r in _rounds("flashtap.calculation", choices, variant="bonds_5", fair=True):
        part, whole = _numbers(r.prompt)
        assert len(_tiles(r)) == len(r.options) == choices
        assert whole not in _tiles(r)
        assert part == whole - part or part not in _tiles(r)
    for top in range(2, 11):
        for r in _rounds("flashtap.structured_maths", choices, variant="number_bond", top=top, fair=True):
            assert len(_tiles(r)) == len(r.options) == choices
            assert top not in _tiles(r)


def test_a_fair_bond_asked_for_more_tiles_than_a_board_holds_borrows_none_it_need_not() -> None:
    for r in _rounds("flashtap.structured_maths", 6, variant="number_bond", top=7, fair=True):
        assert len(r.options) == 4
        assert max(_tiles(r)) < 7


def test_a_fair_bond_refuses_a_whole_with_no_two_parts() -> None:
    with pytest.raises(ValidationError, match="top of 2 or more"):
        family.StructuredMathsParams(variant="number_bond", top=1, fair=True)


def test_only_ten_makes_ten_every_time() -> None:
    assert {_numbers(r.prompt)[-1] for r in _rounds("flashtap.calculation", variant="bonds_10", only_ten=True)} == {10}
    assert {_numbers(r.prompt)[-1] for r in _rounds("flashtap.calculation", variant="pairs_10", only_ten=True)} == {10}
    assert len({r.prompt for r in _rounds("flashtap.calculation", variant="pairs_10")}) > 1


@pytest.mark.parametrize("variant", ["pairs_5", "pairs_10"])
def test_fair_pairs_are_never_one_pair_turned_round(variant: str) -> None:
    def turned(r: BuiltRound) -> bool:
        wrong = [tuple(_numbers(o.label)) for o in r.options if not o.correct]
        return any(p[::-1] in wrong and p[0] != p[1] for p in wrong)

    rounds = _rounds("flashtap.calculation", 4, variant=variant, fair=True)
    assert all(len(r.options) == 4 and not turned(r) for r in rounds)
    assert any(turned(r) for r in _rounds("flashtap.calculation", 4, variant=variant))


@pytest.mark.parametrize(("code", "step"), [(counting.TWOS, 2), (counting.FIVES, 5), (counting.TENS, 10)])
def test_fair_steps_offer_only_numbers_in_the_count(code: int, step: int) -> None:
    for r in _rounds("flashtap.counting_sequence", 4, variant="count_steps", top=code, fair=True):
        assert len(r.options) == 4
        assert all(n % step == 0 for n in _tiles(r))
        shown = {n for cell in r.stimulus["run"] for n in _numbers(str(cell))}
        assert not shown & _tiles(r)


def test_a_fair_number_bond_has_two_real_parts() -> None:
    for r in _rounds("flashtap.structured_maths", 3, variant="number_bond", top=10, fair=True):
        known = next(p for p in r.stimulus["drawing"]["parts"] if p is not None)
        assert 0 < known < 10
        assert len(r.options) == 3
        assert not ({10, known} - {10 - known}) & _tiles(r)


def test_add_coins_pays_with_two_coins_or_more() -> None:
    def fewest(**kw: Any) -> int:
        rounds = _rounds("flashtap.money_pick", kind="pay_exactly", top=1, **kw)
        return min(len(d["pence"]) for r in rounds for d in r.stimulus["option_drawings"].values())

    assert fewest(add_coins=True) == 2
    assert fewest() == 1


@pytest.mark.parametrize("variant", ["what_next", "missing_in_pattern"])
def test_units_keeps_a_pattern_to_the_units_named(variant: str) -> None:
    for r in _rounds("flashtap.pattern_next", variant=variant, units=["ABC"]):
        row = r.stimulus["show"].split()
        assert len({p for p in row if p != "?"}) == 3
        assert row[0] != row[1]


def test_a_new_templates_row_of_pictures_is_drawn_not_printed() -> None:
    def shown(tid: str) -> str:
        spec = syn.synthetic_templates_for_modes([Mode.BONDS_10])["bonds_10"].model_copy(update={"id": tid})
        built = build_template_round(None, tid, level=0, seed=3, spec_override=spec)
        return built_round_to_api(built).stimulus["show"]

    assert shown("bonds_to_twenty") == shown("bonds_10")
    assert "noto:" in shown("bonds_to_twenty")


def test_none_share_sets_how_often_the_frame_is_empty() -> None:
    def empty(**kw: Any) -> float:
        rounds = _rounds("flashtap.early_quantity", variant="count_none", top=5, **kw)
        return sum(r.answer == "0" for r in rounds) / len(rounds)

    assert empty(none_share=0.8) > 0.7
    assert 0.4 < empty() < 0.6


@pytest.mark.parametrize(
    ("model", "params"),
    [
        (family.CalculationParams, {"variant": "odd_even", "fair": True}),
        (family.CalculationParams, {"variant": "bonds_5", "only_ten": True}),
        (family.CountingSequenceParams, {"variant": "number_words", "fair": True}),
        (family.StructuredMathsParams, {"variant": "rekenrek", "fair": True}),
        (MoneyPickParams, {"kind": "find_coin", "add_coins": True}),
        (family.EarlyQuantityParams, {"variant": "two_parts", "none_share": 0.5}),
    ],
)
def test_a_variant_refuses_a_param_it_would_drop(model: Any, params: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="it is for"):
        model.model_validate(params)


@pytest.mark.parametrize("top", [1, 2, 3, None])
@pytest.mark.parametrize("choices", [2, 3, 4])
@pytest.mark.parametrize("variant", ["add", "take_away"])
def test_a_fair_sum_is_not_won_by_the_biggest_or_the_smallest_tile(variant: str, choices: int, top: int | None) -> None:
    def rank(r: BuiltRound) -> int:
        return sorted(_tiles(r)).index(next(_numbers(o.id)[0] for o in r.options if o.correct))

    rounds = _rounds("flashtap.calculation", choices, variant=variant, top=top, fair=True)
    assert all(len(_tiles(r)) == len(r.options) == choices for r in rounds)
    won = [sum(rank(r) == k for r in rounds) / len(rounds) for k in (0, choices - 1)]
    assert all(0.05 < w < 0.75 for w in won), won
