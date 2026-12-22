"""Unit tests for `flashtap.templates.families.maths_early_place` (36 migrated modes)."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import GeneratorRegistry, Step, Wording, verify_template
from strata_python.templates.verify import strip_answer

from flashtap import distractors as dx
from flashtap import rounds
from flashtap.learners.store import arranged_right
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.families.maths_early_place import (
    GENERATORS,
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
    StructuredMathsGenerator,
    StructuredMathsParams,
    canonical_solution,
)
from flashtap.templates.seed import build_verification_context
from tests import _synthetic as syn

ALL_MODES: tuple[Mode, ...] = (
    # structured (10)
    Mode.TEN_FRAME,
    Mode.REKENREK,
    Mode.NUMBER_BOND,
    Mode.TENS_ONES,
    Mode.NUMBER_LINE,
    Mode.GROUPS_OF,
    Mode.BLOCKS_FOR_NUMBER,
    Mode.LINE_FOR_NUMBER,
    Mode.GROUPS_SUM,
    Mode.TALLY_FOR_NUMBER,
    # calculation (7)
    Mode.MORE_FEWER,
    Mode.BONDS_5,
    Mode.BONDS_10,
    Mode.DOUBLES,
    Mode.ODD_EVEN,
    Mode.ADD,
    Mode.TAKE_AWAY,
    # equations (4)
    Mode.SIGN,
    Mode.WHICH_TRUE,
    Mode.SUM_GAP,
    Mode.TEN_MORE,
    # counting (3)
    Mode.COUNT_ON,
    Mode.COUNT_STEPS,
    Mode.NUMBER_WORDS,
    # quantity (3)
    Mode.MATCH_NUMBER,
    Mode.FRAMES_AND_NUMBERS,
    Mode.HOW_MANY_MORE,
    # early (4)
    Mode.COUNT_NONE,
    Mode.TWO_PARTS,
    Mode.FIVE_AND,
    Mode.SAME_NUMBER_GROUP,
    # place (3)
    Mode.GIVE,
    Mode.ORDER,
    Mode.NUMBER_CARD,
    # starter (2)
    Mode.SAME_NUMBER,
    Mode.NUMBER_TWINS,
)

_STRUCTURED = {
    Mode.TEN_FRAME,
    Mode.REKENREK,
    Mode.NUMBER_BOND,
    Mode.TENS_ONES,
    Mode.NUMBER_LINE,
    Mode.GROUPS_OF,
    Mode.BLOCKS_FOR_NUMBER,
    Mode.LINE_FOR_NUMBER,
    Mode.GROUPS_SUM,
    Mode.TALLY_FOR_NUMBER,
}
_CALC = {Mode.MORE_FEWER, Mode.BONDS_5, Mode.BONDS_10, Mode.DOUBLES, Mode.ODD_EVEN, Mode.ADD, Mode.TAKE_AWAY}
_EQ = {Mode.SIGN, Mode.WHICH_TRUE, Mode.SUM_GAP, Mode.TEN_MORE}
_CNT = {Mode.COUNT_ON, Mode.COUNT_STEPS, Mode.NUMBER_WORDS}
_EARLY = {
    Mode.MATCH_NUMBER,
    Mode.HOW_MANY_MORE,
    Mode.COUNT_NONE,
    Mode.TWO_PARTS,
    Mode.FIVE_AND,
    Mode.SAME_NUMBER_GROUP,
    Mode.SAME_NUMBER,
}


def _mep_early_builder(mode: Mode):
    if mode in _STRUCTURED:
        return syn.synthetic_mode_template(mode, "flashtap.structured_maths", params={"variant": mode.value})
    if mode in _CALC:
        return syn.synthetic_mode_template(mode, "flashtap.calculation", params={"variant": mode.value})
    if mode in _EQ:
        return syn.synthetic_mode_template(mode, "flashtap.equations", params={"variant": mode.value})
    if mode in _CNT:
        return syn.synthetic_mode_template(mode, "flashtap.counting_sequence", params={"variant": mode.value})
    if mode in _EARLY:
        return syn.synthetic_mode_template(mode, "flashtap.early_quantity", params={"variant": mode.value})
    return syn.synthetic_mode_template(mode, "flashtap.arrangement_maths", params={"variant": mode.value, "choices": 3})


BUILDERS = dict.fromkeys(ALL_MODES, _mep_early_builder)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_36_modes() -> None:
    assert len(ALL_MODES) == 36
    assert set(BUILDERS) == set(ALL_MODES)
    assert {g.ref for g in GENERATORS} == {
        "flashtap.structured_maths",
        "flashtap.calculation",
        "flashtap.equations",
        "flashtap.counting_sequence",
        "flashtap.early_quantity",
        "flashtap.arrangement_maths",
    }


@pytest.mark.parametrize("mode", ALL_MODES, ids=lambda m: m.value)
def test_verify_template_draft_200_seeds(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, f"{mode.value} failed verify_template: {[i.model_dump() for i in report.issues]}"
    assert all(i.severity != "error" for i in report.issues)
    assert all(not link.skill.startswith("language.") for link in tpl.curriculum.skills)
    assert not tpl.icon.picture.lower().startswith(("noto:", "lucide:"))


@pytest.mark.parametrize("mode", ALL_MODES, ids=lambda m: m.value)
def test_blind_strip_answer_and_no_icon_prefix_leaks(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    gen = reg.get(tpl.generator.ref, tpl.generator.version)
    data = gen.DataModel.model_validate(tpl.generator.data)
    for step_idx, step in enumerate(tpl.steps):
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
        if "option_pictures" in built.stimulus:
            for pic_str in built.stimulus["option_pictures"].values():
                assert "noto:" not in pic_str.lower()
                assert "lucide:" not in pic_str.lower()
        # `take_away` keeps `stimulus["show"]` verbatim with `normalize_show()` for `parity.py:117` compatibility.
        if mode is not Mode.TAKE_AWAY and "show" in built.stimulus:
            assert "noto:" not in built.stimulus["show"].lower()
            assert "lucide:" not in built.stimulus["show"].lower()
        if step_idx == 0 and mode is Mode.SAME_NUMBER_GROUP:
            assert all(o.label == "" and o.word for o in built.options)


def test_option_match_generators_direct_check_placeholders_and_cardinality() -> None:
    ctx = build_verification_context()
    step2 = Step(label="two", scaffolding="supported", choices=2)
    step3 = Step(label="three", scaffolding="independent", choices=3)

    structured_gen = StructuredMathsGenerator()
    assert (
        structured_gen.placeholders(StructuredMathsParams(variant="ten_frame"), structured_gen.DataModel())
        == frozenset()
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="ten_frame"), structured_gen.DataModel(), step2
        )
        is None
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="ten_frame", top=10), structured_gen.DataModel(), step2
        )
        == 10
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="rekenrek", top=10), structured_gen.DataModel(), step2
        )
        == 11
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="number_bond", top=5), structured_gen.DataModel(), step2
        )
        == 6
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="groups_of", top=10), structured_gen.DataModel(), step2
        )
        is None
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="blocks_for_number", top=50), structured_gen.DataModel(), step2
        )
        == 2
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="line_for_number", top=10), structured_gen.DataModel(), step3
        )
        == 3
    )
    assert (
        structured_gen.expected_cardinality(
            StructuredMathsParams(variant="tally_for_number", top=20),
            structured_gen.DataModel(),
            Step(label="free", scaffolding="independent", choices=None),
        )
        == 2
    )
    sb = structured_gen.generate(
        ctx,
        StructuredMathsParams(variant="blocks_for_number", top=50),
        structured_gen.DataModel(),
        Wording(),
        step2,
        random.Random(3),
    )
    assert "option_drawings" in sb.stimulus
    assert structured_gen.check(sb.key, {"option": sb.answer}).correct is True
    assert structured_gen.check(sb.key, {"option_id": sb.answer}).correct is True
    wrong_s = next(o for o in sb.options if not o.correct)
    vs = structured_gen.check(sb.key, {"option": wrong_s.id})
    assert vs.correct is False
    assert vs.reason == wrong_s.distractor
    assert structured_gen.check(sb.key, {}).correct is False

    calc_gen = CalculationGenerator()
    assert calc_gen.placeholders(CalculationParams(variant="odd_even"), calc_gen.DataModel()) == frozenset()
    assert calc_gen.expected_cardinality(CalculationParams(variant="odd_even"), calc_gen.DataModel(), step2) == 2
    assert calc_gen.expected_cardinality(CalculationParams(variant="add", top=10), calc_gen.DataModel(), step2) is None
    cb = calc_gen.generate(
        ctx, CalculationParams(variant="take_away", top=0), calc_gen.DataModel(), Wording(), step3, random.Random(4)
    )
    assert "show_display" in cb.stimulus
    assert "❌" in cb.stimulus["show_display"]
    assert "noto:" not in cb.stimulus["show_display"]
    assert calc_gen.check(cb.key, {"option": cb.answer}).correct is True
    # Doubles at picture step preserves em-space layout in `show_display`.
    db = calc_gen.generate(
        ctx, CalculationParams(variant="doubles", top=0), calc_gen.DataModel(), Wording(), step3, random.Random(2)
    )
    assert "\u2003\u2003" in db.stimulus["show_display"]
    # `more_fewer` exposes stripped multi-token pictures in `option_pictures` and `picture=None` for k>=2.
    mb = calc_gen.generate(
        ctx, CalculationParams(variant="more_fewer", top=2), calc_gen.DataModel(), Wording(), step3, random.Random(5)
    )
    assert all(o.picture is None for o in mb.options)
    assert any("\u2003\u2003" in v for v in mb.stimulus["option_pictures"].values())

    eq_gen = EquationsGenerator()
    assert eq_gen.placeholders(EquationsParams(variant="sign"), eq_gen.DataModel()) == frozenset()
    assert eq_gen.expected_cardinality(EquationsParams(variant="sign", top=0), eq_gen.DataModel(), step2) == 2
    assert eq_gen.expected_cardinality(EquationsParams(variant="sign", top=1), eq_gen.DataModel(), step2) == 2
    assert eq_gen.expected_cardinality(EquationsParams(variant="sign", top=1), eq_gen.DataModel(), step3) == 3
    assert (
        eq_gen.expected_cardinality(
            EquationsParams(variant="sign", top=2),
            eq_gen.DataModel(),
            Step(label="free", scaffolding="independent", choices=None),
        )
        == 3
    )
    assert eq_gen.expected_cardinality(EquationsParams(variant="sum_gap", top=0), eq_gen.DataModel(), step2) is None
    eb = eq_gen.generate(
        ctx, EquationsParams(variant="sign", top=1), eq_gen.DataModel(), Wording(), step3, random.Random(1)
    )
    assert eq_gen.check(eb.key, {"option": eb.answer}).correct is True
    wrong_e = next(o for o in eb.options if not o.correct)
    assert eq_gen.check(eb.key, {"option_id": wrong_e.id}).reason == wrong_e.distractor

    cnt_gen = CountingSequenceGenerator()
    assert cnt_gen.placeholders(CountingSequenceParams(variant="count_on"), cnt_gen.DataModel()) == frozenset()
    rb = cnt_gen.generate(
        ctx, CountingSequenceParams(variant="count_on", top=0), cnt_gen.DataModel(), Wording(), step3, random.Random(0)
    )
    assert "run" in rb.stimulus
    assert cnt_gen.check(rb.key, {"option": rb.answer}).correct is True
    wb = cnt_gen.generate(
        ctx,
        CountingSequenceParams(variant="number_words", top=2),
        cnt_gen.DataModel(),
        Wording(),
        step3,
        random.Random(0),
    )
    assert "run" not in wb.stimulus
    assert cnt_gen.check(wb.key, {"option_id": wb.answer}).correct is True

    early_gen = EarlyQuantityGenerator()
    assert early_gen.placeholders(EarlyQuantityParams(variant="count_none"), early_gen.DataModel()) == frozenset()
    assert early_gen.expected_cardinality(EarlyQuantityParams(variant="count_none"), early_gen.DataModel(), step2) == 11
    assert (
        early_gen.expected_cardinality(EarlyQuantityParams(variant="count_none", top=1), early_gen.DataModel(), step2)
        == 2
    )
    assert early_gen.expected_cardinality(EarlyQuantityParams(variant="five_and"), early_gen.DataModel(), step2) == 5
    assert (
        early_gen.expected_cardinality(EarlyQuantityParams(variant="five_and", top=8), early_gen.DataModel(), step2)
        == 3
    )
    assert (
        early_gen.expected_cardinality(EarlyQuantityParams(variant="how_many_more"), early_gen.DataModel(), step2) == 9
    )
    assert (
        early_gen.expected_cardinality(
            EarlyQuantityParams(variant="how_many_more", top=5), early_gen.DataModel(), step2
        )
        == 4
    )
    assert (
        early_gen.expected_cardinality(EarlyQuantityParams(variant="same_number"), early_gen.DataModel(), step2) is None
    )
    assert (
        early_gen.expected_cardinality(EarlyQuantityParams(variant="same_number", top=3), early_gen.DataModel(), step2)
        == 3
    )
    assert (
        early_gen.expected_cardinality(EarlyQuantityParams(variant="two_parts", top=5), early_gen.DataModel(), step2)
        is None
    )
    # Verify `same_number_group` level 3 keeps duplicate `word` while clearing `label`.
    sg_tpl = BUILDERS[Mode.SAME_NUMBER_GROUP](Mode.SAME_NUMBER_GROUP)
    sg_b = None
    for seed in range(30):
        cand = early_gen.generate(
            ctx,
            EarlyQuantityParams(variant="same_number_group", top=8),
            early_gen.DataModel(),
            sg_tpl.wording,
            sg_tpl.steps[3],
            random.Random(seed),
        )
        if len({o.word for o in cand.options}) < len(cand.options):
            sg_b = cand
            assert all(o.label == "" for o in sg_b.options)
            break
    assert sg_b is not None
    assert early_gen.check(sg_b.key, {"option": sg_b.answer}).correct is True
    # Exercise `how_many_more` distractor reason preservation (`whole_for_part`).
    hm_b = early_gen.generate(
        ctx,
        EarlyQuantityParams(variant="how_many_more", top=10),
        early_gen.DataModel(),
        Wording(),
        Step(label="four", scaffolding="independent", choices=4),
        random.Random(1),
    )
    assert any(o.distractor == dx.WHOLE_FOR_PART for o in hm_b.options if not o.correct)


def test_arrangement_maths_direct_check_edges_and_legacy_parity() -> None:
    ctx = build_verification_context()
    gen = ArrangementMathsGenerator()
    step = Step(label="arr", scaffolding="supported", choices=None)
    assert gen.placeholders(ArrangementMathsParams(variant="give", choices=3), gen.DataModel()) == frozenset()

    # 1. `give_n`: canonical, too_few, too_many, wrong_place, unknown_piece_or_place, missing_placement.
    gb = gen.generate(
        ctx,
        ArrangementMathsParams(variant="give", choices=5, top=5),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(7),
    )
    with native_body.use_template_specs({Mode.GIVE.value: BUILDERS[Mode.GIVE](Mode.GIVE)}):
        g_legacy = rounds.at_level(Mode.GIVE, 1, 7)
    g_canon = canonical_solution(gb.key)
    assert gen.check(gb.key, {"placement": g_canon}).correct is True
    assert arranged_right(g_legacy, g_canon) is True
    assert gen.check(gb.key, {}).reason == "missing_placement"
    assert gen.check(gb.key, {"placement": {"ghost": "basket"}}).reason == "unknown_piece_or_place"
    assert gen.check(gb.key, {"placement": {}}).reason == "too_few"
    all_in = {pc.id: "basket" for pc in gb.pieces}
    assert gen.check(gb.key, {"placement": all_in}).reason == "too_many"
    # Inject a foreign piece ID into `places[0].takes` check to exercise `wrong_place`.
    mod_key = {
        **gb.key,
        "places": [{"id": "basket", "takes": [gb.pieces[0].id], "holds": 1}],
        "piece_ids": [pc.id for pc in gb.pieces],
    }
    assert gen.check(mod_key, {"placement": {gb.pieces[1].id: "basket"}}).reason == "wrong_place"
    g_samples = gen.sample_responses(gb, gb.key)
    assert gen.check(gb.key, g_samples.valid[0]).correct is True
    assert gen.check(gb.key, g_samples.traps[0].response).reason == "too_many"

    # 2. `number_card`: emoji basket picture is stripped to None while `show` holds the numeral.
    nb = gen.generate(
        ctx,
        ArrangementMathsParams(variant="number_card", choices=3, top=3),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(2),
    )
    assert nb.places[0].picture is None
    assert nb.stimulus["show"].isdigit()
    assert gen.check(nb.key, {"placement": canonical_solution(nb.key)}).correct is True

    # 3. `order` (`sequence`): `order` list, `placement` dict, reversed, missing, wrong_place (collision).
    ob = gen.generate(
        ctx,
        ArrangementMathsParams(variant="order", choices=4, top=10),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(3),
    )
    o_canon = canonical_solution(ob.key)
    expected_order = list(ob.key["expected_order"])
    assert gen.check(ob.key, {"order": expected_order}).correct is True
    assert gen.check(ob.key, {"order": list(reversed(expected_order))}).reason == "reversed"
    assert gen.check(ob.key, {"placement": o_canon}).correct is True
    assert gen.check(ob.key, {"placement": {}}).reason == "missing"
    collision = dict.fromkeys(expected_order, ob.places[0].id)
    assert gen.check(ob.key, {"placement": collision}).reason == "wrong_place"
    o_samples = gen.sample_responses(ob, ob.key)
    for ok_resp in o_samples.valid:
        assert gen.check(ob.key, ok_resp).correct is True
    assert gen.check(ob.key, o_samples.traps[0].response).reason == "reversed"

    # 4. `frames_and_numbers` & `number_twins` (`match_pairs`): `pairs`, `placement`, invalid_pair, crossed, missing.
    fb = gen.generate(
        ctx,
        ArrangementMathsParams(variant="frames_and_numbers", choices=3, top=5),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(4),
    )
    assert len(fb.stimulus["piece_drawings"]) == 3
    f_canon = canonical_solution(fb.key)
    assert gen.check(fb.key, {"placement": f_canon}).correct is True
    assert gen.check(fb.key, {"pairs": fb.key["expected_pairs"]}).correct is True
    assert gen.check(fb.key, {"pairs": [["only_one"]]}).reason == "invalid_pair"
    assert gen.check(fb.key, {"pairs": ["not_a_pair"]}).reason == "invalid_pair"
    assert gen.check(fb.key, {"placement": {}}).reason == "missing"
    f_samples = gen.sample_responses(fb, fb.key)
    for ok_resp in f_samples.valid:
        assert gen.check(fb.key, ok_resp).correct is True
    assert gen.check(fb.key, f_samples.traps[0].response).reason == "crossed"

    tb = gen.generate(
        ctx,
        ArrangementMathsParams(variant="number_twins", choices=3, top=5),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(5),
    )
    assert "piece_drawings" not in tb.stimulus
    assert gen.check(tb.key, {"placement": canonical_solution(tb.key)}).correct is True
    assert gen.check(tb.key, {"placement": {}}).reason == "missing"


def test_expected_cardinality_and_arrangement_branches() -> None:
    from flashtap.templates.families.maths_early_place import EarlyQuantityGenerator, EarlyQuantityParams

    ctx = build_verification_context()
    step = Step(label="s", scaffolding="supported", choices=3)
    eq = EarlyQuantityGenerator()
    for variant, expected in (
        ("empty_frame", 1),
        ("same_or_more", 3),
        ("five_frame", 5),
        ("which_bond", 6),
        ("five_and", 5),
        ("how_many_more", 9),
        ("same_number", None),
    ):
        assert eq.expected_cardinality(EarlyQuantityParams(variant=variant), eq.DataModel(), step) == expected
    assert eq.expected_cardinality(EarlyQuantityParams(variant="same_number", top=4), eq.DataModel(), step) == 4
    calc = CalculationGenerator()
    assert calc.expected_cardinality(CalculationParams(variant="more_or_same"), calc.DataModel(), step) == 3

    gen = ArrangementMathsGenerator()
    gb = gen.generate(
        ctx,
        ArrangementMathsParams(variant="give", choices=3, top=5),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(1),
    )
    plc_id = gb.places[0].id
    holds = gb.places[0].holds
    takes = list(gb.places[0].takes)
    assert gen.check(gb.key, {"placement": {}}).reason == "too_few"
    assert gen.check(gb.key, {"placement": dict.fromkeys(takes, plc_id)}).reason == "too_many"
    assert gen.check(gb.key, {"placement": dict.fromkeys(takes[:holds], plc_id)}).correct is True
    assert gen.check(gb.key, {"placement": {"not_a_piece": plc_id}}).reason == "unknown_piece_or_place"

    sb = gen.generate(
        ctx,
        ArrangementMathsParams(variant="sort_sounds", choices=4, top=2),
        gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=4),
        random.Random(2),
    )
    if "expected_labels" in sb.key:
        s_samples = gen.sample_responses(sb, sb.key)
        assert gen.check(sb.key, s_samples.valid[0]).correct is True
        assert gen.check(sb.key, s_samples.traps[0].response).correct is False
    # Exercise sort with `expected_labels` explicitly even if `sort_sounds` uses bucket checks.
    lbl_key = {
        "kind": "sort",
        "expected_labels": {"p1": "a", "p2": "b"},
        "places": [{"id": "a", "holds": 1, "takes": ["p1"]}, {"id": "b", "holds": 1, "takes": ["p2"]}],
        "piece_ids": ["p1", "p2"],
    }
    assert gen.check(lbl_key, {"placement": {"p1": "a", "p2": "b"}}).correct is True
    assert gen.check(lbl_key, {"placement": {"p1": "b", "p2": "a"}}).correct is False
    lbl_samples = gen.sample_responses(sb, lbl_key)
    assert gen.check(lbl_key, lbl_samples.valid[0]).correct is True
    assert gen.check(lbl_key, lbl_samples.traps[0].response).correct is False
