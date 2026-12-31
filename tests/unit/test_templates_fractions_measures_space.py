"""Unit tests for native Fractions, Measures, Everyday, Position & Sizes templates."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import EmptyModel, GeneratorRegistry, Step, Wording, verify_template
from strata_python.templates.verify import strip_answer

from flashtap import distractors as dx
from flashtap.mechanics import Mode
from flashtap.templates.families.fractions_measures_space import (
    GENERATORS,
    FairShareGenerator,
    FairShareParams,
    FractionGiveGenerator,
    FractionGiveParams,
    FractionShapeGenerator,
    FractionShapeParams,
    MeasurePickGenerator,
    MeasurePickParams,
    MoneyPickGenerator,
    MoneyPickParams,
    PatternNextGenerator,
    PatternNextParams,
    RowPositionGenerator,
    RowPositionParams,
    SizeArrangeGenerator,
    SizeArrangeParams,
    SolidPickGenerator,
    SolidPickParams,
    TurnPickGenerator,
    TurnPickParams,
)
from flashtap.templates.runtime import build_template_round, built_round_to_api
from flashtap.templates.seed import build_verification_context
from tests import _synthetic as syn

ALL_MODES: tuple[Mode, ...] = (
    Mode.HALVES,
    Mode.QUARTERS,
    Mode.HALF_OF,
    Mode.QUARTER_OF,
    Mode.FAIR_SHARE,
    Mode.LONGER,
    Mode.HEAVIER,
    Mode.FULLER,
    Mode.FIND_COIN,
    Mode.WORTH_MORE,
    Mode.SHAPES_3D,
    Mode.TURNS,
    Mode.WHAT_NEXT,
    Mode.PAY_EXACTLY,
    Mode.NEXT_TO,
    Mode.LEFT_RIGHT,
    Mode.HOP,
    Mode.ORDER_SIZES,
    Mode.SORT_IN_TWO,
)
_SECRET_FIELDS = frozenset({"answer", "key", "done_feedback", "trap"})


def _fms_builder(mode: Mode):
    if mode is Mode.HALVES:
        return syn.synthetic_mode_template(mode, "flashtap.fraction_shape", params={"parts": 2, "variant": "find"})
    if mode is Mode.QUARTERS:
        return syn.synthetic_mode_template(mode, "flashtap.fraction_shape", params={"parts": 4, "variant": "find"})
    if mode is Mode.HALF_OF:
        return syn.synthetic_mode_template(mode, "flashtap.fraction_give", params={"parts": 2})
    if mode is Mode.QUARTER_OF:
        return syn.synthetic_mode_template(mode, "flashtap.fraction_give", params={"parts": 4})
    if mode is Mode.FAIR_SHARE:
        return syn.synthetic_mode_template(mode, "flashtap.fair_share", params={"kind": "fair_share"})
    if mode in {Mode.LONGER, Mode.HEAVIER, Mode.FULLER}:
        return syn.synthetic_mode_template(mode, "flashtap.measure_pick", params={"kind": mode.value})
    if mode in {Mode.FIND_COIN, Mode.WORTH_MORE, Mode.PAY_EXACTLY}:
        return syn.synthetic_mode_template(mode, "flashtap.money_pick", params={"kind": mode.value})
    if mode is Mode.SHAPES_3D:
        return syn.synthetic_mode_template(mode, "flashtap.solid_pick", params={"variant": "shapes_3d"})
    if mode is Mode.TURNS:
        return syn.synthetic_mode_template(mode, "flashtap.turn_pick", params={"variant": "turns"})
    if mode is Mode.WHAT_NEXT:
        return syn.synthetic_mode_template(mode, "flashtap.pattern_next", params={"variant": "what_next"})
    if mode in {Mode.NEXT_TO, Mode.LEFT_RIGHT, Mode.HOP}:
        return syn.synthetic_mode_template(mode, "flashtap.row_position", params={"kind": mode.value})
    return syn.synthetic_mode_template(mode, "flashtap.size_arrange", params={"kind": mode.value})


BUILDERS = dict.fromkeys(ALL_MODES, _fms_builder)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_nineteen_modes() -> None:
    assert tuple(f"{g.ref}@{g.version}" for g in GENERATORS) == (
        "flashtap.fraction_shape@1",
        "flashtap.fraction_give@1",
        "flashtap.fraction_give@2",
        "flashtap.fair_share@1",
        "flashtap.measure_pick@1",
        "flashtap.money_pick@1",
        "flashtap.solid_pick@1",
        "flashtap.turn_pick@1",
        "flashtap.pattern_next@1",
        "flashtap.row_position@1",
        "flashtap.size_arrange@1",
    )
    assert set(BUILDERS) == set(ALL_MODES)


def test_all_generators_metadata_contract() -> None:
    sample_params = (
        FractionShapeParams(parts=2),
        FractionGiveParams(parts=2),
        FractionGiveParams(parts=2),
        FairShareParams(),
        MeasurePickParams(kind="longer"),
        MoneyPickParams(kind="find_coin"),
        SolidPickParams(),
        TurnPickParams(),
        PatternNextParams(),
        RowPositionParams(kind="next_to"),
        SizeArrangeParams(kind="order_sizes"),
    )
    for gen, params in zip(GENERATORS, sample_params, strict=True):
        assert gen.DataModel is EmptyModel
        assert gen.ExtensionsModel is EmptyModel
        assert gen.allowed_mechanics
        assert gen.allowed_scoring
        assert gen.placeholders(params, EmptyModel()) == frozenset()


@pytest.mark.parametrize("mode", ALL_MODES)
def test_verify_template_draft_200_seeds(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, report.issues
    assert not [i for i in report.issues if i.severity == "error"]


def test_fair_share_emits_no_single_option_picture_or_raw_prefix() -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[Mode.FAIR_SHARE](Mode.FAIR_SHARE)
    gen = reg.get(tpl.generator.ref, tpl.generator.version)
    params = gen.ParamsModel.model_validate({**tpl.generator.params, **tpl.steps[1].params})
    sample = gen.generate(ctx, params, EmptyModel(), tpl.wording, tpl.steps[1], random.Random(0))
    assert all(opt.picture is None for opt in sample.options)
    assert "noto:" not in str(sample.stimulus).lower()


@pytest.mark.parametrize("mode", ALL_MODES)
def test_no_answer_leak_and_no_raw_icon_prefix_leaks(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    gen = reg.get(tpl.generator.ref, tpl.generator.version)
    assert "noto:" not in tpl.icon.picture.lower()
    assert "lucide:" not in tpl.icon.picture.lower()
    for step in tpl.steps:
        merged = {**tpl.generator.params, **step.params}
        params = gen.ParamsModel.model_validate(merged)
        for seed in range(5):
            built = gen.generate(ctx, params, EmptyModel(), tpl.wording, step, random.Random(seed))
            blind = strip_answer(built)
            assert not (_SECRET_FIELDS & set(blind))
            assert "noto:" not in built.prompt.lower()
            assert "lucide:" not in built.prompt.lower()
            for pic in built.pictures:
                assert not pic.lower().startswith(("noto:", "lucide:"))
            for opt in built.options:
                assert opt.picture is None or not opt.picture.lower().startswith(("noto:", "lucide:"))
            for pc in built.pieces:
                assert pc.picture is None or not pc.picture.lower().startswith(("noto:", "lucide:"))
            for plc in built.places:
                assert plc.picture is None or not plc.picture.lower().startswith(("noto:", "lucide:"))
            if mode is not Mode.HEAVIER:
                # `heavier` preserves `BalanceDrawing.left/right` as `noto:<name>` to match `legacy_stimulus`.
                assert "noto:" not in str(built.stimulus).lower()
                assert "lucide:" not in str(built.stimulus).lower()


def test_expected_cardinality_and_default_top_branches() -> None:
    ctx = build_verification_context()
    step2 = Step(label="s2", scaffolding="supported", choices=2)
    step3 = Step(label="s3", scaffolding="independent", choices=3)

    fs_gen = FractionShapeGenerator()
    assert fs_gen.expected_cardinality(FractionShapeParams(parts=2, top=0), EmptyModel(), step2) == 2
    assert fs_gen.expected_cardinality(FractionShapeParams(parts=4, top=1), EmptyModel(), step3) is None
    built_fs = fs_gen.generate(
        ctx, FractionShapeParams(parts=2, top=None), EmptyModel(), Wording(), step3, random.Random(0)
    )
    assert fs_gen.check(built_fs.key, {"option": built_fs.answer}).correct is True
    assert fs_gen.check(built_fs.key, {"option_id": "__missing__"}).reason is None
    wrong_fs = next(o for o in built_fs.options if not o.correct)
    assert fs_gen.check(built_fs.key, {"option_id": wrong_fs.id}).reason == wrong_fs.distractor

    share_gen = FairShareGenerator()
    assert share_gen.expected_cardinality(FairShareParams(top=6), EmptyModel(), step2) == 2
    assert share_gen.expected_cardinality(FairShareParams(top=10), EmptyModel(), step3) is None
    assert share_gen.expected_cardinality(FairShareParams(top=12), EmptyModel(), step2) is None
    assert share_gen.expected_cardinality(FairShareParams(top=None), EmptyModel(), step2) == 2
    built_share = share_gen.generate(ctx, FairShareParams(top=None), EmptyModel(), Wording(), step2, random.Random(1))
    assert share_gen.check(built_share.key, {"option": built_share.answer}).correct is True
    built_share_3 = share_gen.generate(ctx, FairShareParams(top=12), EmptyModel(), Wording(), step3, random.Random(2))
    wrong_share = next(o for o in built_share_3.options if not o.correct)
    assert share_gen.check(built_share_3.key, {"option_id": wrong_share.id}).reason == wrong_share.distractor
    # Trigger a remainder (`cannot=True`) round across both 2-plate and 3-plate levels.
    saw_2_cannot = any(
        share_gen.generate(ctx, FairShareParams(top=10), EmptyModel(), Wording(), step3, random.Random(s)).answer
        == "none"
        for s in range(30)
    )
    saw_3_cannot = any(
        share_gen.generate(
            ctx,
            FairShareParams(top=15),
            EmptyModel(),
            Wording(),
            Step(label="s4", scaffolding="stretch", choices=4),
            random.Random(s),
        ).answer
        == "none"
        for s in range(30)
    )
    assert saw_2_cannot
    assert saw_3_cannot

    meas_gen = MeasurePickGenerator()
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="fuller", top=0), EmptyModel(), step2) == 2
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="fuller", top=1), EmptyModel(), step3) == 2
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="fuller", top=2), EmptyModel(), step3) == 1
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="fuller", top=3), EmptyModel(), step3) is None
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="longer", top=0), EmptyModel(), step2) is None
    for kind in ("longer", "heavier", "fuller"):
        built_m = meas_gen.generate(
            ctx, MeasurePickParams(kind=kind, top=None), EmptyModel(), Wording(), step3, random.Random(3)
        )
        assert meas_gen.check(built_m.key, {"option": built_m.answer}).correct is True

    money_gen = MoneyPickGenerator()
    for kind in ("find_coin", "worth_more", "pay_exactly"):
        built_mon = money_gen.generate(
            ctx, MoneyPickParams(kind=kind, top=None), EmptyModel(), Wording(), step3, random.Random(4)
        )
        assert money_gen.check(built_mon.key, {"option": built_mon.answer}).correct is True
    # Confirm single-coin option text (e.g. "2p") renders without "and".
    saw_single_coin = any(
        any(
            o.word == "2p"
            for o in money_gen.generate(
                ctx, MoneyPickParams(kind="pay_exactly", top=0), EmptyModel(), Wording(), step2, random.Random(s)
            ).options
        )
        for s in range(40)
    )
    assert saw_single_coin

    solid_gen = SolidPickGenerator()
    built_solid = solid_gen.generate(
        ctx,
        SolidPickParams(top=None),
        EmptyModel(),
        Wording(),
        Step(label="s4", scaffolding="stretch", choices=4),
        random.Random(5),
    )
    assert "option_fractions" in built_solid.stimulus
    assert solid_gen.check(built_solid.key, {"option": built_solid.answer}).correct is True

    turn_gen = TurnPickGenerator()
    built_turn = turn_gen.generate(ctx, TurnPickParams(top=None), EmptyModel(), Wording(), step3, random.Random(6))
    assert turn_gen.check(built_turn.key, {"option": built_turn.answer}).correct is True
    # Confirm whole-turn branch (top=1, quarters==4) emits clean answer and distractors.
    saw_whole = False
    for s in range(30):
        bt = turn_gen.generate(ctx, TurnPickParams(top=1), EmptyModel(), Wording(), step3, random.Random(s))
        if "whole turn" in bt.prompt:
            saw_whole = True
            assert turn_gen.check(bt.key, {"option_id": bt.answer}).correct is True
            break
    assert saw_whole

    pat_gen = PatternNextGenerator()
    built_pat = pat_gen.generate(ctx, PatternNextParams(top=None), EmptyModel(), Wording(), step3, random.Random(7))
    assert pat_gen.check(built_pat.key, {"option": built_pat.answer}).correct is True

    pos_gen = RowPositionGenerator()
    for kind in ("next_to", "left_right", "hop"):
        built_pos = pos_gen.generate(
            ctx, RowPositionParams(kind=kind, top=None), EmptyModel(), Wording(), step3, random.Random(8)
        )
        assert pos_gen.check(built_pos.key, {"option": built_pos.answer}).correct is True


def test_fraction_give_check_and_samples() -> None:
    gen = FractionGiveGenerator()
    ctx = build_verification_context()
    step = Step(label="s", scaffolding="supported")
    built = gen.generate(ctx, FractionGiveParams(parts=2, top=8), EmptyModel(), Wording(), step, random.Random(0))
    samples = gen.sample_responses(built, built.key)
    for ok_resp in samples.valid:
        assert gen.check(built.key, ok_resp).correct is True
    for bad_resp in samples.invalid:
        assert gen.check(built.key, bad_resp).correct is False
    for trap in samples.traps:
        v = gen.check(built.key, trap.response)
        assert v.correct is False
        assert v.reason == trap.misconception

    assert gen.check(built.key, {}).reason == "missing_placement"
    assert gen.check(built.key, {"placement": {"unknown": "plate"}}).reason == "unknown_piece_or_place"
    piece_ids = list(built.key["piece_ids"])
    assert gen.check(built.key, {"placement": {piece_ids[0]: "bowl"}}).reason == "unknown_piece_or_place"
    assert gen.check(built.key, {"placement": dict.fromkeys(piece_ids, "plate")}).reason == dx.WHOLE_AMOUNT

    # Trigger `wrong_count` (neither whole_amount nor off by 1) on a larger whole.
    big = gen.generate(ctx, FractionGiveParams(parts=4, top=16), EmptyModel(), Wording(), step, random.Random(2))
    big_ids = list(big.key["piece_ids"])
    holds = int(big.key["holds"])
    far = max(0, holds - 2) if holds >= 2 else min(len(big_ids) - 1, holds + 2)
    assert gen.check(big.key, {"placement": dict.fromkeys(big_ids[:far], "plate")}).reason == "wrong_count"

    # Default `top=None` branch for both halves and quarters.
    default_half = gen.generate(
        ctx, FractionGiveParams(parts=2, top=None), EmptyModel(), Wording(), step, random.Random(1)
    )
    assert default_half.places[0].holds == len(default_half.pieces) // 2
    default_q = gen.generate(
        ctx, FractionGiveParams(parts=4, top=None), EmptyModel(), Wording(), step, random.Random(1)
    )
    assert default_q.places[0].holds == len(default_q.pieces) // 4


def test_size_arrange_order_and_sort_contracts() -> None:
    gen = SizeArrangeGenerator()
    ctx = build_verification_context()

    # Order sizes (`check_order`)
    order_built = gen.generate(
        ctx,
        SizeArrangeParams(kind="order_sizes", top=None, count=None),
        EmptyModel(),
        Wording(),
        Step(label="s", scaffolding="supported"),
        random.Random(0),
    )
    order_samples = gen.sample_responses(order_built, order_built.key)
    for ok_resp in order_samples.valid:
        assert gen.check(order_built.key, ok_resp).correct is True
    for bad_resp in order_samples.invalid:
        assert gen.check(order_built.key, bad_resp).correct is False
    for trap in order_samples.traps:
        v = gen.check(order_built.key, trap.response)
        assert v.correct is False
        assert v.reason == trap.misconception

    expected = list(order_built.key["expected_order"])
    place_ids = list(order_built.key["place_ids"])
    assert gen.check(order_built.key, {}).reason == "missing_placement"
    assert gen.check(order_built.key, {"placement": {"unknown": place_ids[0]}}).reason == "unknown_piece_or_place"
    assert gen.check(order_built.key, {"placement": {expected[0]: "unknown"}}).reason == "unknown_piece_or_place"
    assert gen.check(order_built.key, {"placement": {expected[0]: place_ids[0]}}).reason == "missing"
    overcrowded = dict.fromkeys(expected, place_ids[0])
    assert gen.check(order_built.key, {"placement": overcrowded}).reason == "wrong_place"
    rev_placement = dict(zip(reversed(expected), place_ids, strict=True))
    assert gen.check(order_built.key, {"placement": rev_placement}).reason == "reversed"

    # Sort in two (`check_labels`)
    sort_built = gen.generate(
        ctx,
        SizeArrangeParams(kind="sort_in_two", top=None, count=None),
        EmptyModel(),
        Wording(),
        Step(label="s", scaffolding="supported"),
        random.Random(1),
    )
    sort_samples = gen.sample_responses(sort_built, sort_built.key)
    for ok_resp in sort_samples.valid:
        assert gen.check(sort_built.key, ok_resp).correct is True
    for bad_resp in sort_samples.invalid:
        assert gen.check(sort_built.key, bad_resp).correct is False
    for trap in sort_samples.traps:
        v = gen.check(sort_built.key, trap.response)
        assert v.correct is False
        assert v.reason == trap.misconception

    expected_labels = dict(sort_built.key["expected_labels"])
    sort_places = sorted(set(expected_labels.values()))
    sort_pieces = list(expected_labels)
    assert gen.check(sort_built.key, {}).reason == "missing_placement"
    assert gen.check(sort_built.key, {"placement": {"unknown": sort_places[0]}}).reason == "unknown_piece_or_place"
    assert gen.check(sort_built.key, {"placement": {sort_pieces[0]: "unknown"}}).reason == "unknown_piece_or_place"
    assert gen.check(sort_built.key, {"placement": {sort_pieces[0]: sort_places[0]}}).reason == "missing"
    all_one = dict.fromkeys(sort_pieces, sort_places[0])
    wrong_counts = gen.check(sort_built.key, {"placement": all_one})
    assert wrong_counts.correct is False
    assert wrong_counts.reason is None


def test_fair_share_and_measure_pick_expected_cardinality() -> None:
    from flashtap.templates.domains import fractions, measures
    from flashtap.templates.families.fractions_measures_space import (
        FairShareGenerator,
        FairShareParams,
        MeasurePickGenerator,
        MeasurePickParams,
    )

    step2 = Step(label="s2", scaffolding="supported", choices=2)
    step3 = Step(label="s3", scaffolding="supported", choices=3)
    fs = FairShareGenerator()
    assert fs.expected_cardinality(FairShareParams(kind="half_count"), EmptyModel(), step2) == 4
    assert fs.expected_cardinality(FairShareParams(kind="quarter_count"), EmptyModel(), step2) == 3
    assert fs.expected_cardinality(FairShareParams(kind="share_count"), EmptyModel(), step2) == 3
    assert fs.expected_cardinality(
        FairShareParams(kind="fair_share", top=fractions.SHARE_TWO), EmptyModel(), step2
    ) == len(range(4, fractions.SHARE_TWO + 1, 2))
    assert (
        fs.expected_cardinality(FairShareParams(kind="fair_share", top=fractions.SHARE_TWO), EmptyModel(), step3)
        is None
    )

    mp = MeasurePickGenerator()
    assert mp.expected_cardinality(MeasurePickParams(kind="which_balance"), EmptyModel(), step2) == 1
    assert mp.expected_cardinality(MeasurePickParams(kind="long_or_short"), EmptyModel(), step2) == 2
    assert mp.expected_cardinality(MeasurePickParams(kind="how_full"), EmptyModel(), step2) == 5
    assert mp.expected_cardinality(MeasurePickParams(kind="next_longer"), EmptyModel(), step2) == 5
    assert mp.expected_cardinality(MeasurePickParams(kind="fuller", top=measures.FULL_EMPTY), EmptyModel(), step2) == 2
    assert mp.expected_cardinality(MeasurePickParams(kind="fuller", top=measures.HALF_FULL), EmptyModel(), step2) == 1
    assert mp.expected_cardinality(MeasurePickParams(kind="fuller"), EmptyModel(), step2) is None


@pytest.mark.parametrize(("count", "drawn"), [(12, {12}), (6, {4, 8}), (None, {4, 8})])
def test_fraction_give_count_sets_the_pieces_when_it_can_be_shared(count: int | None, drawn: set[int]) -> None:
    tpl = syn.synthetic_mode_template(Mode.QUARTER_OF, "flashtap.fraction_give", params={"parts": 4, "count": count})
    tpl = tpl.model_copy(update={"generator": tpl.generator.model_copy(update={"version": 2})})
    seen = {
        len(built_round_to_api(build_template_round(None, tpl.id, level=0, seed=seed, spec_override=tpl)).pieces)
        for seed in range(20)
    }
    assert seen == drawn
