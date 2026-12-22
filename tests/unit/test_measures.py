"""Measures, money, 3-D shapes and turns (kinds/measures.py, 0.44.0): what each kind asks, what its steps change, the
pictures it draws, and the wrong answers each slip would give."""

import pytest

from flashtap import distractors as dx
from flashtap import mistakes, rounds
from flashtap.mechanics import (
    BalanceDrawing,
    FillDrawing,
    LengthDrawing,
    Mode,
    MoneyDrawing,
    Round,
    SolidDrawing,
    TurnDrawing,
)
from flashtap.templates.domains import measures as ms

SEEDS = range(300)


def right(r: Round):
    return next(o for o in r.options if o.correct)


def test_longer_finds_the_longest_on_one_frame_and_steps_to_towers_and_cubes_one_apart():
    for seed in SEEDS:
        far = rounds.at_level(Mode.LONGER, ms.LONG_FAR, seed)
        bars = [o.drawing for o in far.options]
        assert all(isinstance(b, LengthDrawing) and b.max == ms.FRAME and not b.upright for b in bars)
        lengths = sorted(b.length for b in bars if isinstance(b, LengthDrawing))
        assert lengths[1] - lengths[0] >= 3
        assert far.prompt == "Which is longer?"
        d = right(far).drawing
        assert isinstance(d, LengthDrawing)
        assert d.length == lengths[-1]
        tall = rounds.at_level(Mode.LONGER, ms.TALL, seed)
        assert all(isinstance(o.drawing, LengthDrawing) and o.drawing.upright for o in tall.options)
        close = rounds.at_level(Mode.LONGER, ms.CUBES_CLOSE, seed)
        assert all(isinstance(o.drawing, LengthDrawing) and o.drawing.look == "cubes" for o in close.options)
    asked = {rounds.at_level(Mode.LONGER, ms.LONG_SHORT, s).prompt for s in SEEDS}
    assert asked == {"Which is the longest?", "Which is the shortest?"}


def test_heavier_reads_the_balance_and_sets_the_big_light_thing_as_its_trap_from_its_third_step():
    for seed in SEEDS:
        r = rounds.at_level(Mode.HEAVIER, ms.HEAVY_PLAIN, seed)
        b = r.drawing
        assert isinstance(b, BalanceDrawing)
        assert b.down != "level"
        heavy = b.left if b.down == "left" else b.right
        assert right(r).picture == heavy
        assert mistakes.traps(r) == {}
        surprise = rounds.at_level(Mode.HEAVIER, ms.HEAVY_SURPRISE, seed)
        if surprise.prompt == "Which is heavier?":
            trap = [o for o in surprise.options if o.distractor == dx.BIGGER_LOOKS]
            assert len(trap) == 1
            assert mistakes.traps(surprise) == {mistakes.BIGGER_IS_HEAVIER: [trap[0].id]}
    level = [rounds.at_level(Mode.HEAVIER, ms.HEAVY_LEVEL, s) for s in SEEDS]
    assert all(any(o.id == "same" for o in r.options) for r in level)
    evens = [r for r in level if isinstance(r.drawing, BalanceDrawing) and r.drawing.down == "level"]
    assert evens
    assert all(right(r).id == "same" for r in evens)


def test_which_balance_finds_the_heavier_side_down_among_the_other_side_and_level():
    for seed in SEEDS:
        r = rounds.generate(Mode.WHICH_BALANCE, 3, seed)
        downs = {o.drawing.down for o in r.options if isinstance(o.drawing, BalanceDrawing)}
        assert downs == {"left", "right", "level"}
        d = right(r).drawing
        assert isinstance(d, BalanceDrawing)
        assert d.down == "left"


def test_fuller_steps_from_full_or_empty_to_half_full_to_the_most_water():
    for seed in SEEDS:
        first = rounds.at_level(Mode.FULLER, ms.FULL_EMPTY, seed)
        levels = {o.drawing.level for o in first.options if isinstance(o.drawing, FillDrawing)}
        assert levels == {0.0, 1.0}
        half = rounds.at_level(Mode.FULLER, ms.HALF_FULL, seed)
        assert half.prompt == "Which glass is half full?"
        d = right(half).drawing
        assert isinstance(d, FillDrawing)
        assert d.level == 0.5
        most = rounds.at_level(Mode.FULLER, ms.MOST_WATER, seed)
        drawn = [o.drawing.level for o in most.options if isinstance(o.drawing, FillDrawing)]
        best = max(drawn) if "most" in most.prompt else min(drawn)
        d = right(most).drawing
        assert isinstance(d, FillDrawing)
        assert d.level == best
    assert [ms.fill_words(x) for x in (0, 0.25, 0.5, 0.75, 1, 0.1, 0.9, 0.3, 0.6)] == [
        "empty",
        "a quarter full",
        "half full",
        "three quarters full",
        "full",
        "nearly empty",
        "nearly full",
        "less than half full",
        "more than half full",
    ]


def test_find_the_coin_draws_coins_to_scale_and_sets_look_alikes_then_pence_beside_pounds():
    for seed in SEEDS:
        first = rounds.at_level(Mode.FIND_COIN, ms.COIN_METALS, seed)
        coins = [o.drawing for o in first.options if isinstance(o.drawing, MoneyDrawing)]
        assert len(coins) == 2
        assert all(c.to_scale for c in coins)
        assert ms.METAL[coins[0].pence] != ms.METAL[coins[1].pence]
        alike = rounds.at_level(Mode.FIND_COIN, ms.COIN_ALIKE, seed)
        assert any(o.distractor == dx.LOOKS_ALIKE for o in alike.options)
        pounds = rounds.at_level(Mode.FIND_COIN, ms.COIN_POUNDS, seed)
        assert any(o.distractor == dx.PENCE_POUNDS for o in pounds.options)
        want = right(pounds).drawing
        assert isinstance(want, MoneyDrawing)
        expected = (
            f"the {ms.money_words(want.pence)}"
            if want.pence < 100
            else f"the {ms.money_words(want.pence)} {'coin' if want.pence <= 200 else 'note'}"
        )
        assert pounds.prompt == f"Find {expected}."
    assert [ms.money_words(p) for p in (1, 50, 100, 2000)] == ["1p", "50p", "£1", "£20"]


def test_worth_more_sets_the_bigger_coin_worth_less_as_its_trap_from_its_third_step():
    for seed in SEEDS:
        big = rounds.at_level(Mode.WORTH_MORE, ms.WORTH_BIG, seed)
        values = [o.drawing.pence for o in big.options if isinstance(o.drawing, MoneyDrawing)]
        best = max(values)
        d = right(big).drawing
        assert isinstance(d, MoneyDrawing)
        assert d.pence == best
        assert ms.SIZE_MM[best] == max(ms.SIZE_MM[v] for v in values)  # the first step: the bigger is worth more
        assert mistakes.traps(rounds.at_level(Mode.WORTH_MORE, ms.WORTH_ANY, seed)) == {}
        small = rounds.at_level(Mode.WORTH_MORE, ms.WORTH_SMALLER, seed)
        trap = [o.id for o in small.options if o.distractor == dx.BIGGER_COIN]
        assert len(trap) == 1
        assert mistakes.traps(small) == {mistakes.BIGGER_COIN_MORE: trap}


def test_more_pence_hears_every_value_and_names_the_most():
    for seed in SEEDS:
        r = rounds.generate(Mode.MORE_PENCE, 4, seed)
        assert all(o.word in r.prompt for o in r.options)
        assert right(r).id == max((o for o in r.options), key=lambda o: int(o.id[1:])).id
        assert r.read_aloud


def test_3d_shapes_step_to_look_alikes_then_the_flat_shape_of_a_face():
    for seed in SEEDS:
        first = rounds.at_level(Mode.SHAPES_3D, ms.SOLID_FIRST, seed)
        assert all(isinstance(o.drawing, SolidDrawing) and o.drawing.shape in ms.FIRST_SOLIDS for o in first.options)
        flat = rounds.at_level(Mode.SHAPES_3D, 3, seed)  # its last step, whose `top` is SOLID_FLAT
        face = [o for o in flat.options if o.distractor == dx.FLAT_FACE]
        assert len(face) == 1
        assert face[0].fraction is not None
        assert face[0].fraction.parts == 1
        assert isinstance(d := right(flat).drawing, SolidDrawing)
        assert face[0].fraction.shape == ms.FACE[d.shape]
        named = rounds.generate(Mode.NAME_SHAPE_3D, 4, seed)
        assert isinstance(named.drawing, SolidDrawing)
        assert right(named).word == ms.SOLID_WORDS[named.drawing.shape]


def test_turns_work_out_where_the_arrow_points_and_offer_the_other_way_round_from_quarter_turns():
    assert ms.turned("up", 1, True) == "right"
    assert ms.turned("up", 1, False) == "left"
    assert ms.turned("down", 3, True) == "right"
    assert ms.turned("left", 4, False) == "left"
    assert ms.turn_words(2, False) == "a half turn"
    assert ms.turn_words(3, False) == "a three-quarter turn anticlockwise"
    for seed in SEEDS:
        half = rounds.at_level(Mode.TURNS, ms.TURN_HALF, seed)
        t = half.drawing
        assert isinstance(t, TurnDrawing)
        assert t.quarters == 2
        assert right(half).id == ms.turned(t.facing, 2, True)
        assert mistakes.traps(half) == {}
        quarter = rounds.at_level(Mode.TURNS, ms.TURN_QUARTER, seed)
        q = quarter.drawing
        assert isinstance(q, TurnDrawing)
        assert (q.quarters, q.clockwise) == (1, True)
        other = [o.id for o in quarter.options if o.distractor == dx.OTHER_WAY_ROUND]
        assert other == [ms.turned(q.facing, 1, False)]
        assert mistakes.traps(quarter) == {mistakes.TURN_WRONG_WAY: other}
    whole = [rounds.at_level(Mode.TURNS, ms.TURN_WHOLE, s) for s in SEEDS]
    wholes = [r for r in whole if isinstance(r.drawing, TurnDrawing) and r.drawing.quarters == 4]
    assert wholes
    assert all(isinstance(r.drawing, TurnDrawing) and right(r).id == r.drawing.facing for r in wholes)


def test_the_transfer_kinds_name_what_is_drawn():
    for seed in SEEDS:
        cubes = rounds.generate(Mode.HOW_MANY_CUBES, 4, seed)
        c = cubes.drawing
        assert isinstance(c, LengthDrawing)
        assert right(cubes).word == str(c.length)
        full = rounds.generate(Mode.HOW_FULL, 4, seed)
        f = full.drawing
        assert isinstance(f, FillDrawing)
        assert right(full).word == ms.fill_words(f.level)
        coin = rounds.generate(Mode.NAME_COIN, 4, seed)
        m = coin.drawing
        assert isinstance(m, MoneyDrawing)
        assert right(coin).word == ms.money_words(m.pence)
        turn = rounds.generate(Mode.NAME_TURN, 4, seed)
        assert isinstance(t := turn.drawing, TurnDrawing)
        assert right(turn).word == ms.turn_words(t.quarters, t.clockwise)


def test_every_measures_kind_has_a_transfer_kind_and_lays_out_its_steps_choices():
    for m in (Mode.LONGER, Mode.HEAVIER, Mode.FULLER, Mode.FIND_COIN, Mode.WORTH_MORE, Mode.SHAPES_3D, Mode.TURNS):
        primary = rounds.TEMPLATES[m].skills[0][0]
        assert rounds.HELD_OUT.get(rounds.TRANSFER[primary]) == primary
        for level, step in enumerate(rounds.TEMPLATES[m].levels):
            assert all(len(rounds.at_level(m, level, s).options) == step.choices for s in range(50))


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.FIND_COIN,
                Mode.FULLER,
                Mode.HEAVIER,
                Mode.HOW_FULL,
                Mode.HOW_MANY_CUBES,
                Mode.LONGER,
                Mode.MORE_PENCE,
                Mode.NAME_COIN,
                Mode.NAME_SHAPE_3D,
                Mode.NAME_TURN,
                Mode.SHAPES_3D,
                Mode.TURNS,
                Mode.WHICH_BALANCE,
                Mode.WORTH_MORE,
            ]
        )
    ):
        yield
