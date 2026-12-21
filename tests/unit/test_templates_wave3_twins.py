"""Unit, verification, and seed-parity tests for `flashtap.templates.families.wave3_twins` (67 modes)."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import EmptyModel, GeneratorRegistry, Step, Wording, verify_template
from strata_python.templates.verify import strip_answer

from flashtap import rounds
from flashtap.learners.store import arranged_right
from flashtap.mechanics import Mode
from flashtap.templates.families.charts_dates_timekeeping import (
    DatesGenerator,
    DatesParams,
    TimekeepingGenerator,
    TimekeepingParams,
)
from flashtap.templates.families.fractions_measures_space import (
    FairShareGenerator,
    FairShareParams,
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
    SolidPickGenerator,
    SolidPickParams,
    TurnPickGenerator,
    TurnPickParams,
)
from flashtap.templates.families.maths_early_place import (
    ArrangementMathsGenerator,
    ArrangementMathsParams,
    CalculationGenerator,
    CalculationParams,
    CountingSequenceGenerator,
    CountingSequenceParams,
    EarlyQuantityGenerator,
    EarlyQuantityParams,
    EquationsGenerator,
    EquationsParams,
    canonical_solution,
)
from flashtap.templates.families.wave3_twins import BUILDERS, GENERATORS
from flashtap.templates.parity import PARITY_SEEDS, check_parity
from flashtap.templates.registry import default_registry
from flashtap.templates.seed import build_verification_context

ALL_MODES: tuple[Mode, ...] = (
    # calculation (7)
    Mode.MORE_OR_SAME,
    Mode.PAIRS_5,
    Mode.PAIRS_10,
    Mode.DOUBLE_WHAT,
    Mode.FIND_EVEN,
    Mode.ADD_MISSING,
    Mode.TAKE_MISSING,
    # counting (3)
    Mode.NEXT_NUMBER,
    Mode.COUNT_GROUPS,
    Mode.WORD_TO_NUMBER,
    # dates (5)
    Mode.FIRST_DAY,
    Mode.DAY_AFTER,
    Mode.TODAY,
    Mode.FIRST_MONTH,
    Mode.MONTH_AFTER,
    # early (4)
    Mode.EMPTY_FRAME,
    Mode.WHICH_BOND,
    Mode.FIVE_FRAME,
    Mode.SAME_OR_MORE,
    # equations (4)
    Mode.SIGN_WORDS,
    Mode.MAKE_BALANCE,
    Mode.GAP_FILLED,
    Mode.TEN_APART,
    # everyday (2)
    Mode.MISSING_IN_PATTERN,
    Mode.COINS_TOTAL,
    # fractions (5)
    Mode.NAME_HALF,
    Mode.NAME_QUARTER,
    Mode.HALF_COUNT,
    Mode.QUARTER_COUNT,
    Mode.SHARE_COUNT,
    # measures (7)
    Mode.HOW_MANY_CUBES,
    Mode.WHICH_BALANCE,
    Mode.HOW_FULL,
    Mode.NAME_COIN,
    Mode.MORE_PENCE,
    Mode.NAME_SHAPE_3D,
    Mode.NAME_TURN,
    # place (6)
    Mode.CAPITALS,
    Mode.SORT_SOUNDS,
    Mode.COLOUR_BOX,
    Mode.SHAPE_BOX,
    Mode.LETTER_BOX,
    Mode.FIRST_SOUNDS,
    # position (3)
    Mode.NAME_PLACE,
    Mode.TRUE_SENTENCE,
    Mode.HOP_BACK,
    # quantity (2)
    Mode.FRAME_FOR_NUMBER,
    Mode.FRAME_NEEDS,
    # sizes (2)
    Mode.NEXT_LONGER,
    Mode.LONG_OR_SHORT,
    # starter (5)
    Mode.SAME_LETTER,
    Mode.PICTURE_TWINS,
    Mode.COLOUR_TWINS,
    Mode.SHAPE_TWINS,
    Mode.LETTER_TWINS,
    # timekeeping (12)
    Mode.CLOCK_MINUTES,
    Mode.DAY_PARTS,
    Mode.DAY_ORDER,
    Mode.DIGITS_FOR_CLOCK,
    Mode.READ_MINUTES,
    Mode.EARLIER,
    Mode.HOW_LONG_DIGITS,
    Mode.FACTS_BACK,
    Mode.DAY_DOING,
    Mode.DAY_FIRST,
    Mode.TWENTY_FOUR_WORDS,
    Mode.ROMAN_NUMBER,
)


def _registry() -> GeneratorRegistry:
    reg = default_registry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_67_modes() -> None:
    assert len(ALL_MODES) == 67
    assert GENERATORS == ()
    assert set(BUILDERS) == set(ALL_MODES)


@pytest.mark.parametrize("mode", ALL_MODES, ids=lambda m: m.value)
def test_verify_template_draft_200_seeds(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    if mode is Mode.SAME_OR_MORE:
        # Pre-existing legacy bias in `flashtap.kinds.early.same_or_more`: `rng.random() < 0.65` chooses "same"
        # in the unshuffled middle slot `("top", "same", "bottom")`. Do not mutate `early.py` in this slice;
        # assert no other errors or warnings occur.
        assert [(i.severity, i.code, i.path) for i in report.issues] == [("error", "DIST_SLOT_BIAS", "/steps/1")]
    else:
        assert report.ok, f"{mode.value} failed verify_template: {[i.model_dump() for i in report.issues]}"
        assert report.issues == [], f"{mode.value} emitted unexpected issues: {[i.model_dump() for i in report.issues]}"
    assert not tpl.icon.picture.lower().startswith(("noto:", "lucide:"))


@pytest.mark.parametrize("mode", ALL_MODES, ids=lambda m: m.value)
def test_parity_matches_legacy(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = check_parity(tpl, mode, registry=reg, ctx=ctx, seeds=PARITY_SEEDS, check_reasons=True)
    assert report.ok, f"{mode.value} parity mismatch: {[m.model_dump() for m in report.mismatches]}"
    assert report.verdicts_checked > 0


@pytest.mark.parametrize("mode", ALL_MODES, ids=lambda m: m.value)
def test_blind_strip_answer_and_no_icon_prefix_leaks(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    gen = reg.get(tpl.generator.ref, tpl.generator.version)
    data = gen.DataModel.model_validate(tpl.generator.data)
    for step in tpl.steps:
        params = gen.ParamsModel.model_validate({**tpl.generator.params, **step.params})
        built = gen.generate(ctx, params, data, tpl.wording, step, random.Random(17))
        blind = strip_answer(built)
        assert "answer" not in blind
        assert "key" not in blind
        assert "done_feedback" not in blind
        assert "round" not in blind["stimulus"]
        for opt in blind["options"]:
            assert "correct" not in opt
            assert "distractor" not in opt
            assert "feedback" not in opt
            if opt["picture"] is not None:
                assert not opt["picture"].lower().startswith(("noto:", "lucide:"))
        for plc in blind["places"]:
            assert "takes" not in plc
            assert "holds" not in plc
        assert "noto:" not in built.prompt.lower()
        assert "lucide:" not in built.prompt.lower()
        assert "noto:" not in built.say.lower()
        assert "lucide:" not in built.say.lower()
        if "show_display" in built.stimulus:
            assert "noto:" not in built.stimulus["show_display"].lower()
            assert "lucide:" not in built.stimulus["show_display"].lower()
        if mode not in (Mode.MORE_OR_SAME, Mode.SAME_OR_MORE, Mode.COUNT_GROUPS, Mode.WHICH_BALANCE):
            assert "noto:" not in repr(built.stimulus).lower()
            assert "lucide:" not in repr(built.stimulus).lower()


def test_extended_dates_and_timekeeping_branches() -> None:
    ctx = build_verification_context()
    dates_gen = DatesGenerator()
    step3 = Step(label="s3", scaffolding="independent", choices=3)
    for dm in ("first_day", "day_after", "today", "first_month", "month_after"):
        built = dates_gen.generate(ctx, DatesParams(mode=dm), EmptyModel(), Wording(), step3, random.Random(2))
        assert dates_gen.check(built.key, {"option_id": built.answer}).correct is True
        assert "captions" not in built.stimulus

    tk_gen = TimekeepingGenerator()
    assert tk_gen.expected_cardinality(TimekeepingParams(mode="day_parts"), EmptyModel(), step3) == 2
    assert (
        tk_gen.expected_cardinality(
            TimekeepingParams(mode="day_parts"), EmptyModel(), Step(label="s4", scaffolding="stretch", choices=4)
        )
        == 3
    )
    assert tk_gen.expected_cardinality(TimekeepingParams(mode="roman_number"), EmptyModel(), step3) is None

    # Exercise `day_order` sequence checking, captions, and sample_responses.
    day_tpl = BUILDERS[Mode.DAY_ORDER](Mode.DAY_ORDER)
    for step_idx, step in enumerate(day_tpl.steps):
        legacy = rounds.at_level(Mode.DAY_ORDER, step_idx, 5)
        built = tk_gen.generate(
            ctx, TimekeepingParams(mode="day_order"), EmptyModel(), Wording(), step, random.Random(5)
        )
        assert "captions" in built.stimulus
        piece_pics = built.stimulus.get("piece_pictures", {})
        for lp in legacy.pieces:
            bp = next(pc for pc in built.pieces if pc.id == lp.id)
            if lp.picture.startswith(("noto:", "lucide:")):
                assert bp.picture == lp.picture.split(":", 1)[1]
                assert lp.id not in piece_pics
            elif lp.picture:
                assert bp.picture is None
                assert piece_pics[lp.id] == lp.picture
        canonical = {plc.takes[0]: plc.id for plc in built.places}
        assert arranged_right(legacy, canonical) is True
        assert tk_gen.check(built.key, {"placement": canonical}).correct is True
        samples = tk_gen.sample_responses(built, built.key)
        for ok_resp in samples.valid:
            assert tk_gen.check(built.key, ok_resp).correct is True
        for bad_resp in samples.invalid:
            assert tk_gen.check(built.key, bad_resp).correct is False
        for trap in samples.traps:
            assert tk_gen.check(built.key, trap.response).reason == trap.misconception


def test_extended_fractions_measures_space_branches() -> None:
    ctx = build_verification_context()
    step2 = Step(label="s2", scaffolding="supported", choices=2)
    step3 = Step(label="s3", scaffolding="independent", choices=3)

    fs_gen = FractionShapeGenerator()
    assert fs_gen.expected_cardinality(FractionShapeParams(parts=2, variant="name_half"), EmptyModel(), step2) == 2
    assert fs_gen.expected_cardinality(FractionShapeParams(parts=4, variant="name_quarter"), EmptyModel(), step3) == 2
    b_nh = fs_gen.generate(
        ctx, FractionShapeParams(parts=2, variant="name_half"), EmptyModel(), Wording(), step3, random.Random(1)
    )
    assert "fraction" in b_nh.stimulus
    assert fs_gen.check(b_nh.key, {"option": b_nh.answer}).correct is True

    share_gen = FairShareGenerator()
    assert share_gen.expected_cardinality(FairShareParams(kind="half_count"), EmptyModel(), step2) == 4
    assert share_gen.expected_cardinality(FairShareParams(kind="quarter_count"), EmptyModel(), step2) == 3
    assert share_gen.expected_cardinality(FairShareParams(kind="share_count"), EmptyModel(), step2) == 3
    for kind in ("half_count", "quarter_count", "share_count"):
        b_fc = share_gen.generate(ctx, FairShareParams(kind=kind), EmptyModel(), Wording(), step3, random.Random(2))
        assert share_gen.check(b_fc.key, {"option_id": b_fc.answer}).correct is True

    meas_gen = MeasurePickGenerator()
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="which_balance"), EmptyModel(), step2) == 1
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="long_or_short"), EmptyModel(), step2) == 2
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="how_full"), EmptyModel(), step3) == 5
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="next_longer"), EmptyModel(), step3) == 5
    assert meas_gen.expected_cardinality(MeasurePickParams(kind="how_many_cubes"), EmptyModel(), step3) is None

    money_gen = MoneyPickGenerator()
    for kind in ("name_coin", "more_pence", "coins_total"):
        b_m = money_gen.generate(ctx, MoneyPickParams(kind=kind), EmptyModel(), Wording(), step3, random.Random(3))
        assert money_gen.check(b_m.key, {"option": b_m.answer}).correct is True

    solid_gen = SolidPickGenerator()
    b_s = solid_gen.generate(
        ctx, SolidPickParams(variant="name_shape_3d"), EmptyModel(), Wording(), step3, random.Random(4)
    )
    assert "drawing" in b_s.stimulus
    assert solid_gen.check(b_s.key, {"option": b_s.answer}).correct is True

    turn_gen = TurnPickGenerator()
    b_t = turn_gen.generate(ctx, TurnPickParams(variant="name_turn"), EmptyModel(), Wording(), step3, random.Random(5))
    assert "drawing" in b_t.stimulus
    assert turn_gen.check(b_t.key, {"option": b_t.answer}).correct is True

    pat_gen = PatternNextGenerator()
    b_p = pat_gen.generate(
        ctx, PatternNextParams(variant="missing_in_pattern"), EmptyModel(), Wording(), step3, random.Random(6)
    )
    assert all(o.label == "" and o.word for o in b_p.options)
    assert pat_gen.check(b_p.key, {"option": b_p.answer}).correct is True

    pos_gen = RowPositionGenerator()
    assert pos_gen.expected_cardinality(RowPositionParams(kind="name_place"), EmptyModel(), step2) == 2
    assert pos_gen.expected_cardinality(RowPositionParams(kind="name_place"), EmptyModel(), step3) == 3
    assert pos_gen.expected_cardinality(RowPositionParams(kind="true_sentence"), EmptyModel(), step3) is None


def test_extended_maths_early_place_branches() -> None:
    ctx = build_verification_context()
    step3 = Step(label="s3", scaffolding="independent", choices=3)

    calc_gen = CalculationGenerator()
    assert calc_gen.expected_cardinality(CalculationParams(variant="more_or_same"), EmptyModel(), step3) == 3
    eq_gen = EquationsGenerator()
    assert (
        eq_gen.check(
            eq_gen.generate(
                ctx, EquationsParams(variant="sign_words"), EmptyModel(), Wording(), step3, random.Random(1)
            ).key,
            {"option_id": "__missing__"},
        ).reason
        is None
    )
    cnt_gen = CountingSequenceGenerator()
    for variant in ("next_number", "count_groups", "word_to_number"):
        b_c = cnt_gen.generate(
            ctx, CountingSequenceParams(variant=variant), EmptyModel(), Wording(), step3, random.Random(2)
        )
        assert b_c.stimulus["mechanic"] == "select_one"
    early_gen = EarlyQuantityGenerator()
    assert early_gen.expected_cardinality(EarlyQuantityParams(variant="empty_frame"), EmptyModel(), step3) == 1
    assert early_gen.expected_cardinality(EarlyQuantityParams(variant="same_or_more"), EmptyModel(), step3) == 3
    assert early_gen.expected_cardinality(EarlyQuantityParams(variant="five_frame"), EmptyModel(), step3) == 5
    assert early_gen.expected_cardinality(EarlyQuantityParams(variant="which_bond"), EmptyModel(), step3) == 6

    # ArrangementMathsGenerator: 2-place `sort_sounds` (with cue captions & swapped trap) and 1-place `colour_box`.
    arr_gen = ArrangementMathsGenerator()
    ss_tpl = BUILDERS[Mode.SORT_SOUNDS](Mode.SORT_SOUNDS)
    ss_b = arr_gen.generate(
        ctx,
        ArrangementMathsParams(variant="sort_sounds", choices=4, cue=2),
        EmptyModel(),
        ss_tpl.wording,
        ss_tpl.steps[0],
        random.Random(3),
    )
    assert "captions" in ss_b.stimulus
    ss_samples = arr_gen.sample_responses(ss_b, ss_b.key)
    assert arr_gen.check(ss_b.key, ss_samples.valid[0]).correct is True
    assert arr_gen.check(ss_b.key, ss_samples.invalid[0]).correct is False
    assert arr_gen.check(ss_b.key, ss_samples.traps[0].response).reason == "swapped"

    ss_no_cap = arr_gen.generate(
        ctx,
        ArrangementMathsParams(variant="sort_sounds", choices=4, cue=0),
        EmptyModel(),
        ss_tpl.wording,
        ss_tpl.steps[3],
        random.Random(3),
    )
    assert "captions" not in ss_no_cap.stimulus

    cb_b = arr_gen.generate(
        ctx,
        ArrangementMathsParams(variant="colour_box", choices=4),
        EmptyModel(),
        Wording(),
        Step(label="box", scaffolding="supported", choices=None),
        random.Random(4),
    )
    cb_canon = canonical_solution(cb_b.key)
    assert arr_gen.check(cb_b.key, {"placement": cb_canon}).correct is True
    cb_samples = arr_gen.sample_responses(cb_b, cb_b.key)
    assert arr_gen.check(cb_b.key, cb_samples.valid[0]).correct is True
    assert arr_gen.check(cb_b.key, cb_samples.invalid[0]).reason == "too_few"
    assert arr_gen.check(cb_b.key, cb_samples.traps[0].response).reason == "wrong_place"
