"""Unit tests for `flashtap.templates.families.wave3_choose_literacy` (20 migrated modes)."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import GeneratorRegistry, Step, Wording, verify_template
from strata_python.templates.verify import strip_answer

from flashtap import rounds
from flashtap.learners.store import arranged_right
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.families.wave3_choose_literacy import (
    GENERATORS,
    ChooseGenerator,
    ChooseParams,
    ErWordsGenerator,
    ErWordsParams,
    OppositesGenerator,
    OppositesParams,
    PrintConceptsGenerator,
    PrintConceptsParams,
    SpellingBuildGenerator,
    SpellingBuildParams,
    SpellingChoiceGenerator,
    _canonical_placement,
)
from flashtap.templates.seed import build_verification_context
from flashtap.templates.worded import PLACEHOLDERS
from tests import _synthetic as syn

ALL_MODES: tuple[Mode, ...] = (
    # choose (12)
    Mode.COUNTING,
    Mode.FIND_NUMBER,
    Mode.MISSING,
    Mode.QUICK_LOOK,
    Mode.LISTEN,
    Mode.SOUNDS,
    Mode.HEAR_NUMBER,
    Mode.WHICH_GROUP,
    Mode.QUICK_DOTS,
    Mode.ONE_MORE,
    Mode.BIGGEST,
    Mode.SMALL_LETTERS,
    # er_words (2)
    Mode.READ_ER,
    Mode.ER_WORD_FOR_PICTURE,
    # opposites (2)
    Mode.OPPOSITE_OF,
    Mode.OPPOSITE_HEARD,
    # print_concepts (2)
    Mode.BOOK_PARTS,
    Mode.ROBOT_BOOK,
    # spelling (2)
    Mode.SPELL_WORD,
    Mode.SPELLED_RIGHT,
)

_QUICK_PARAMS = [
    {"exposure_ms": 3000, "peeks": 2},
    {"exposure_ms": 3000, "peeks": 1},
    {"exposure_ms": 2000, "peeks": 2},
    {"exposure_ms": 2000, "peeks": 1},
    {"exposure_ms": 1000, "peeks": 1},
    {"exposure_ms": 1000, "peeks": 0},
]


def _w3cl_builder(mode: Mode):
    if mode in {Mode.READ_ER, Mode.ER_WORD_FOR_PICTURE}:
        return syn.synthetic_mode_template(mode, "flashtap.er_words", params={"variant": mode.value})
    if mode in {Mode.OPPOSITE_OF, Mode.OPPOSITE_HEARD}:
        tpl = syn.synthetic_mode_template(mode, "flashtap.opposites", params={"variant": mode.value})
        steps = tuple(
            s.model_copy(update={"aids": s.aids.model_copy(update={"read_aloud": False, "say_on_hover": i < 2})})
            for i, s in enumerate(tpl.steps)
        )
        return tpl.model_copy(update={"steps": steps})
    if mode in {Mode.BOOK_PARTS, Mode.ROBOT_BOOK}:
        tpl = syn.synthetic_mode_template(mode, "flashtap.print_concepts", params={"variant": mode.value})
        flag = mode is Mode.BOOK_PARTS
        steps = tuple(
            s.model_copy(update={"aids": s.aids.model_copy(update={"read_aloud": flag, "say_on_hover": flag})})
            for s in tpl.steps
        )
        return tpl.model_copy(update={"steps": steps})
    if mode is Mode.SPELL_WORD:
        tpl = syn.synthetic_mode_template(mode, "flashtap.spelling_build")
        steps = tuple(
            s.model_copy(update={"aids": s.aids.model_copy(update={"hide_cue": i >= 2})})
            for i, s in enumerate(tpl.steps)
        )
        return tpl.model_copy(update={"steps": steps})
    if mode is Mode.SPELLED_RIGHT:
        return syn.synthetic_mode_template(mode, "flashtap.spelling_choice")
    per_lv = (
        _QUICK_PARAMS
        if mode is Mode.QUICK_LOOK
        else (
            [
                {"exposure_ms": 2000, "peeks": 2},
                {"exposure_ms": 2000, "peeks": 1},
                {"exposure_ms": 1500, "peeks": 1},
                {"exposure_ms": 1000, "peeks": 1},
                {"exposure_ms": 1000, "peeks": 0},
            ]
            if mode is Mode.QUICK_DOTS
            else None
        )
    )
    tpl = syn.synthetic_mode_template(mode, "flashtap.choose", params={"variant": mode.value}, per_level_params=per_lv)
    if mode in {Mode.QUICK_LOOK, Mode.QUICK_DOTS}:
        tpl = tpl.model_copy(
            update={
                "mechanics": tpl.mechanics.model_copy(
                    update={"stimulus": tpl.mechanics.stimulus.model_copy(update={"stage": "brief_exposure"})}
                )
            }
        )
    if mode is Mode.FIND_NUMBER:
        steps = tuple(
            s.model_copy(update={"aids": s.aids.model_copy(update={"hide_cue": i >= 2})})
            for i, s in enumerate(tpl.steps)
        )
        tpl = tpl.model_copy(update={"steps": steps})
    return tpl


BUILDERS = dict.fromkeys(ALL_MODES, _w3cl_builder)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_20_modes() -> None:
    assert len(ALL_MODES) == 20
    assert set(BUILDERS) == set(ALL_MODES)
    assert {g.ref for g in GENERATORS} == {
        "flashtap.choose",
        "flashtap.er_words",
        "flashtap.opposites",
        "flashtap.print_concepts",
        "flashtap.spelling_build",
        "flashtap.spelling_choice",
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
        if "show" in built.stimulus:
            assert "noto:" not in str(built.stimulus["show"]).lower()
            assert "lucide:" not in str(built.stimulus["show"]).lower()
        if "option_pictures" in built.stimulus:
            for pic_str in built.stimulus["option_pictures"].values():
                assert "noto:" not in pic_str.lower()
                assert "lucide:" not in pic_str.lower()


def test_choose_generator_stimulus_aids_cardinality_and_checks() -> None:
    ctx = build_verification_context()
    gen = ChooseGenerator()
    step2 = Step(label="two", scaffolding="supported", choices=2)
    step3 = Step(label="three", scaffolding="independent", choices=3)
    assert gen.placeholders(ChooseParams(variant="counting"), gen.DataModel()) == frozenset()

    assert gen.expected_cardinality(ChooseParams(variant="counting"), gen.DataModel(), step2) == 5
    assert gen.expected_cardinality(ChooseParams(variant="counting", top=3), gen.DataModel(), step2) == 3
    assert gen.expected_cardinality(ChooseParams(variant="quick_look", top=5), gen.DataModel(), step2) == 5
    assert gen.expected_cardinality(ChooseParams(variant="quick_dots", top=3), gen.DataModel(), step2) == 3
    assert gen.expected_cardinality(ChooseParams(variant="which_group", top=4), gen.DataModel(), step2) == 4
    assert gen.expected_cardinality(ChooseParams(variant="find_number"), gen.DataModel(), step2) == 10
    assert gen.expected_cardinality(ChooseParams(variant="hear_number", top=5), gen.DataModel(), step2) == 5
    assert gen.expected_cardinality(ChooseParams(variant="missing"), gen.DataModel(), step2) == 11
    assert gen.expected_cardinality(ChooseParams(variant="one_more", top=20), gen.DataModel(), step2) == 21
    assert gen.expected_cardinality(ChooseParams(variant="biggest", top=10), gen.DataModel(), step2) is None
    assert gen.expected_cardinality(ChooseParams(variant="listen", top=1), gen.DataModel(), step2) is None
    assert gen.expected_cardinality(ChooseParams(variant="sounds", top=8), gen.DataModel(), step2) is None
    assert gen.expected_cardinality(ChooseParams(variant="small_letters"), gen.DataModel(), step2) is None

    # `quick_look` / `quick_dots` preserve `exposure_ms` and `peeks` (omitting `peeks` when 0).
    ql_tpl = BUILDERS[Mode.QUICK_LOOK](Mode.QUICK_LOOK)
    assert ql_tpl.mechanics.stimulus.stage == "brief_exposure"
    ql0 = gen.generate(
        ctx,
        ChooseParams.model_validate({**ql_tpl.generator.params, **ql_tpl.steps[0].params}),
        gen.DataModel(),
        ql_tpl.wording,
        ql_tpl.steps[0],
        random.Random(1),
    )
    assert ql0.stimulus["exposure_ms"] == 3000
    assert ql0.stimulus["peeks"] == 2
    ql5 = gen.generate(
        ctx,
        ChooseParams.model_validate({**ql_tpl.generator.params, **ql_tpl.steps[5].params}),
        gen.DataModel(),
        ql_tpl.wording,
        ql_tpl.steps[5],
        random.Random(1),
    )
    assert ql5.stimulus["exposure_ms"] == 1000
    assert "peeks" not in ql5.stimulus

    # `missing` preserves `run`.
    ms = gen.generate(ctx, ChooseParams(variant="missing", top=10), gen.DataModel(), Wording(), step3, random.Random(2))
    assert isinstance(ms.stimulus["run"], list)
    assert len(ms.stimulus["run"]) == 5
    assert "?" in ms.stimulus["run"]

    # `find_number` hides cue at heard steps.
    fn_tpl = BUILDERS[Mode.FIND_NUMBER](Mode.FIND_NUMBER)
    fn_heard = gen.generate(
        ctx,
        ChooseParams.model_validate({**fn_tpl.generator.params, **fn_tpl.steps[2].params}),
        gen.DataModel(),
        fn_tpl.wording,
        fn_tpl.steps[2],
        random.Random(3),
    )
    assert fn_heard.stimulus["show"] == "speaker-high-volume"
    assert fn_heard.pictures == ("speaker-high-volume",)
    assert fn_heard.prompt == "Listen, then tap the number."

    # `which_group` populates stripped `option_pictures`.
    wg = gen.generate(
        ctx, ChooseParams(variant="which_group", top=4), gen.DataModel(), Wording(), step3, random.Random(4)
    )
    assert set(wg.stimulus["option_pictures"]) == {o.id for o in wg.options}

    # `small_letters` wrapper works and checks exact distractor reasons and missing option payloads.
    sl = gen.generate(ctx, ChooseParams(variant="small_letters"), gen.DataModel(), Wording(), step3, random.Random(5))
    assert gen.check(sl.key, {"option_id": sl.answer}).correct is True
    assert gen.check(sl.key, {"option": sl.answer}).correct is True
    wrong_sl = next(o for o in sl.options if not o.correct)
    v_wrong = gen.check(sl.key, {"option": wrong_sl.id})
    assert v_wrong.correct is False
    assert v_wrong.reason == wrong_sl.distractor
    assert gen.check(sl.key, {}).correct is False

    # `sounds` preserves `hear` phoneme token.
    snd = gen.generate(ctx, ChooseParams(variant="sounds", top=8), gen.DataModel(), Wording(), step2, random.Random(6))
    assert snd.hear.startswith("/")
    assert snd.hear.endswith("/")
    assert snd.stimulus["show"] == "\U0001f50a"
    assert gen.check(snd.key, {"option_id": snd.answer}).correct is True
    assert gen.check(snd.key, {"option": "__wrong__"}).correct is False


def test_er_opposites_print_concepts_and_spelling_generators() -> None:
    ctx = build_verification_context()
    step2 = Step(label="two", scaffolding="supported", choices=2)
    step3 = Step(label="three", scaffolding="independent", choices=3)

    # er_words
    er_gen = ErWordsGenerator()
    assert er_gen.placeholders(ErWordsParams(variant="read_er"), er_gen.DataModel()) == frozenset()
    re_b = er_gen.generate(
        ctx, ErWordsParams(variant="read_er"), er_gen.DataModel(), Wording(), step3, random.Random(1)
    )
    assert re_b.pictures == ()
    assert all(o.picture is not None for o in re_b.options)
    assert er_gen.check(re_b.key, {"option_id": re_b.answer}).correct is True
    wrong_re = next(o for o in re_b.options if not o.correct)
    assert er_gen.check(re_b.key, {"option": wrong_re.id}).reason == wrong_re.distractor
    assert er_gen.check(re_b.key, {}).correct is False

    # opposites: `opposite_of` includes picture `show`, `opposite_heard` omits it; hover drops at L2.
    op_gen = OppositesGenerator()
    assert op_gen.placeholders(OppositesParams(variant="opposite_of"), op_gen.DataModel()) == frozenset()
    op_of = op_gen.generate(
        ctx, OppositesParams(variant="opposite_of"), op_gen.DataModel(), Wording(), step3, random.Random(1)
    )
    op_hd = op_gen.generate(
        ctx, OppositesParams(variant="opposite_heard"), op_gen.DataModel(), Wording(), step3, random.Random(1)
    )
    assert "show" in op_of.stimulus
    assert len(op_of.pictures) == 1
    assert "show" not in op_hd.stimulus
    assert op_hd.pictures == ()
    assert any(o.reveal for o in op_of.options if o.correct)
    assert op_gen.check(op_of.key, {"option": op_of.answer}).correct is True
    op_tpl = BUILDERS[Mode.OPPOSITE_OF](Mode.OPPOSITE_OF)
    assert [s.aids.say_on_hover for s in op_tpl.steps] == [True, True, False]
    assert all(not s.aids.read_aloud for s in op_tpl.steps)

    # print_concepts: `book_parts` preserves drawing & body read_aloud/say_on_hover; cardinality 3 vs 2.
    pc_gen = PrintConceptsGenerator()
    assert pc_gen.placeholders(PrintConceptsParams(variant="book_parts"), pc_gen.DataModel()) == frozenset()
    assert pc_gen.expected_cardinality(PrintConceptsParams(variant="book_parts", top=0), pc_gen.DataModel(), step2) == 3
    assert pc_gen.expected_cardinality(PrintConceptsParams(variant="book_parts", top=1), pc_gen.DataModel(), step3) == 3
    assert pc_gen.expected_cardinality(PrintConceptsParams(variant="book_parts", top=2), pc_gen.DataModel(), step2) == 1
    assert pc_gen.expected_cardinality(PrintConceptsParams(variant="robot_book"), pc_gen.DataModel(), step2) == 2
    bp_tpl = BUILDERS[Mode.BOOK_PARTS](Mode.BOOK_PARTS)
    assert all(s.aids.read_aloud and s.aids.say_on_hover for s in bp_tpl.steps)
    rb_tpl = BUILDERS[Mode.ROBOT_BOOK](Mode.ROBOT_BOOK)
    assert all(not s.aids.read_aloud and not s.aids.say_on_hover for s in rb_tpl.steps)
    bp = pc_gen.generate(
        ctx, PrintConceptsParams(variant="book_parts", top=1), pc_gen.DataModel(), Wording(), step3, random.Random(2)
    )
    assert bp.stimulus["drawing"]["kind"] == "book"
    assert pc_gen.check(bp.key, {"option_id": bp.answer}).correct is True
    wrong_bp = next(o for o in bp.options if not o.correct)
    assert pc_gen.check(bp.key, {"option": wrong_bp.id}).reason == wrong_bp.distractor

    # spelling_build: `sequence` / `arrangement_match` with `order` and `placement` checks + `hide_cue`.
    sb_gen = SpellingBuildGenerator()
    assert sb_gen.placeholders(SpellingBuildParams(top=3), sb_gen.DataModel()) == PLACEHOLDERS
    sb_tpl = BUILDERS[Mode.SPELL_WORD](Mode.SPELL_WORD)
    sb_heard = sb_gen.generate(
        ctx,
        SpellingBuildParams.model_validate({**sb_tpl.generator.params, **sb_tpl.steps[2].params}),
        sb_gen.DataModel(),
        sb_tpl.wording,
        sb_tpl.steps[2],
        random.Random(3),
    )
    with native_body.use_template_specs({Mode.SPELL_WORD.value: sb_tpl}):
        legacy_heard = rounds.at_level(Mode.SPELL_WORD, 2, 3)
    canon = _canonical_placement(sb_heard.key)
    expected = list(sb_heard.key["expected_order"])
    assert sb_heard.stimulus["show"] == "speaker-high-volume"
    assert sb_heard.pictures == ("speaker-high-volume",)
    assert sb_heard.prompt == "Listen, then tap the letters in order."
    assert sb_gen.check(sb_heard.key, {"placement": canon}).correct is True
    assert arranged_right(legacy_heard, canon) is True
    assert sb_gen.check(sb_heard.key, {"order": expected}).correct is True
    assert sb_gen.check(sb_heard.key, {"order": list(reversed(expected))}).reason == "reversed"
    swapped = [expected[1], expected[0], *expected[2:]]
    assert sb_gen.check(sb_heard.key, {"order": swapped}).reason == "adjacent_swap"
    assert sb_gen.check(sb_heard.key, {}).reason == "missing_placement"
    assert sb_gen.check(sb_heard.key, {"placement": {"ghost": "first"}}).reason == "unknown_piece_or_place"
    assert sb_gen.check(sb_heard.key, {"placement": {}}).reason == "missing"
    collision = dict.fromkeys(expected, sb_heard.places[0].id)
    assert sb_gen.check(sb_heard.key, {"placement": collision}).reason == "wrong_place"
    sb_samples = sb_gen.sample_responses(sb_heard, sb_heard.key)
    for ok_resp in sb_samples.valid:
        assert sb_gen.check(sb_heard.key, ok_resp).correct is True
    for bad_resp in sb_samples.invalid:
        assert sb_gen.check(sb_heard.key, bad_resp).correct is False
    assert sb_gen.check(sb_heard.key, sb_samples.traps[0].response).reason == "reversed"

    # spelling_choice: `spelled_right`
    sc_gen = SpellingChoiceGenerator()
    assert sc_gen.placeholders(sc_gen.ParamsModel(), sc_gen.DataModel()) == frozenset()
    sc = sc_gen.generate(ctx, sc_gen.ParamsModel(), sc_gen.DataModel(), Wording(), step3, random.Random(4))
    assert sc.hear
    assert sc_gen.check(sc.key, {"option_id": sc.answer}).correct is True
    wrong_sc = next(o for o in sc.options if not o.correct)
    assert sc_gen.check(sc.key, {"option": wrong_sc.id}).reason == wrong_sc.distractor
    assert sc_gen.check(sc.key, {}).correct is False
