"""Unit tests for `flashtap.templates.families.wave3_phonics` (54 migrated modes)."""

from __future__ import annotations

import random

import pytest
from strata_python.templates import GeneratorRegistry, Step, Wording, verify_template
from strata_python.templates.verify import strip_answer

from flashtap import rounds
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.families.wave3_phonics import (
    GENERATORS,
    DigraphPairGenerator,
    DigraphPairParams,
    Phase4Generator,
    Phase4Params,
    PhonicsBlendGenerator,
    PhonicsBlendParams,
    PhonicsGroupGenerator,
    PhonicsGroupParams,
    PhonicsLettersGenerator,
    PhonicsLettersParams,
    PhonicsRobotGenerator,
    PhonicsRobotParams,
    PhonicsWordsGenerator,
    PhonicsWordsParams,
)
from flashtap.templates.seed import build_verification_context
from flashtap.templates.worded import PHONICS_PLACEHOLDERS
from tests import _synthetic as syn

ALL_MODES: tuple[Mode, ...] = (
    # phonics direct (17)
    Mode.BLEND_CONTINUOUS,
    Mode.ONSET_RIME,
    Mode.SOUND_TALK,
    Mode.WHICH_WORD,
    Mode.SOUND_POSITION,
    Mode.BEATS,
    Mode.CHANGE_SOUND,
    Mode.CAPITAL_SOUND,
    Mode.DOUBLE_LETTERS,
    Mode.LETTER_NAME,
    Mode.NEXT_LETTER,
    Mode.WORD_WITH_LETTERS,
    Mode.TWO_SOUNDS_LETTERS,
    Mode.RHYME,
    Mode.COUNT_SOUNDS,
    Mode.READ_WORD,
    Mode.TRICKY_WORDS,
    # phonics wrappers (17)
    Mode.ROBOT_CAPITAL,
    Mode.DOUBLE_COUNT,
    Mode.ROBOT_LETTER_NAME,
    Mode.ROBOT_ALPHABET,
    Mode.ROBOT_WORD_WITH,
    Mode.ROBOT_TWO_SOUNDS,
    Mode.ROBOT_TALK,
    Mode.ROBOT_BITS,
    Mode.SAME_DIFFERENT,
    Mode.ROBOT_BLEND,
    Mode.ROBOT_END,
    Mode.BEATS_PICTURE,
    Mode.ROBOT_CHANGE,
    Mode.ODD_RHYME,
    Mode.SOUNDS_PICTURE,
    Mode.WORD_FOR_PICTURE,
    Mode.MISSING_WORD,
    # digraph/vowel lambdas (10)
    Mode.DIGRAPH_SOUNDS,
    Mode.LONG_VOWEL_SOUNDS,
    Mode.R_VOWEL_SOUNDS,
    Mode.DIPHTHONG_SOUNDS,
    Mode.CENTRING_SOUNDS,
    Mode.ROBOT_DIGRAPH,
    Mode.ROBOT_VOWEL_LETTERS,
    Mode.ROBOT_R_LETTERS,
    Mode.ROBOT_DIPHTHONG,
    Mode.ROBOT_CENTRING,
    # phase4 (6)
    Mode.READ_CLUSTER,
    Mode.COUNT_CLUSTER_SOUNDS,
    Mode.READ_LONG_WORD,
    Mode.CLUSTER_WORD_FOR_PICTURE,
    Mode.CLUSTER_SOUNDS_PICTURE,
    Mode.LONG_WORD_FOR_PICTURE,
    # start_sounds (2)
    Mode.OO_SOUND,
    Mode.SAME_OO,
    # th_sounds (2)
    Mode.TH_SOUND,
    Mode.SAME_TH,
)

_BLEND = {
    Mode.BLEND_CONTINUOUS,
    Mode.ONSET_RIME,
    Mode.SOUND_TALK,
    Mode.WHICH_WORD,
    Mode.SOUND_POSITION,
    Mode.BEATS,
    Mode.CHANGE_SOUND,
    Mode.RHYME,
    Mode.COUNT_SOUNDS,
    Mode.BEATS_PICTURE,
    Mode.ODD_RHYME,
    Mode.SOUNDS_PICTURE,
}
_LETTERS = {
    Mode.CAPITAL_SOUND,
    Mode.DOUBLE_LETTERS,
    Mode.DOUBLE_COUNT,
    Mode.LETTER_NAME,
    Mode.NEXT_LETTER,
    Mode.WORD_WITH_LETTERS,
    Mode.TWO_SOUNDS_LETTERS,
}
_WORDS = {Mode.READ_WORD, Mode.WORD_FOR_PICTURE, Mode.TRICKY_WORDS, Mode.MISSING_WORD}
_GROUP = {
    Mode.DIGRAPH_SOUNDS: ("consonant", False),
    Mode.LONG_VOWEL_SOUNDS: ("long_vowel", False),
    Mode.R_VOWEL_SOUNDS: ("r_vowel", False),
    Mode.DIPHTHONG_SOUNDS: ("diphthong", False),
    Mode.CENTRING_SOUNDS: ("centring", False),
    Mode.ROBOT_DIGRAPH: ("consonant", True),
    Mode.ROBOT_VOWEL_LETTERS: ("long_vowel", True),
    Mode.ROBOT_R_LETTERS: ("r_vowel", True),
    Mode.ROBOT_DIPHTHONG: ("diphthong", True),
    Mode.ROBOT_CENTRING: ("centring", True),
}
_PHASE4 = {
    Mode.READ_CLUSTER,
    Mode.COUNT_CLUSTER_SOUNDS,
    Mode.READ_LONG_WORD,
    Mode.CLUSTER_WORD_FOR_PICTURE,
    Mode.CLUSTER_SOUNDS_PICTURE,
    Mode.LONG_WORD_FOR_PICTURE,
}
_DIGRAPH = {
    Mode.OO_SOUND: ("oo", False),
    Mode.SAME_OO: ("oo", True),
    Mode.TH_SOUND: ("th", False),
    Mode.SAME_TH: ("th", True),
}


def _w3p_builder(mode: Mode):
    if mode in _BLEND:
        tpl = syn.synthetic_mode_template(mode, "flashtap.phonics_blend", params={"variant": mode.value})
        if mode is Mode.RHYME:
            steps = tuple(
                s.model_copy(update={"aids": s.aids.model_copy(update={"read_aloud": True, "say_on_hover": True})})
                for s in tpl.steps
            )
            tpl = tpl.model_copy(update={"steps": steps})
        if mode is Mode.BEATS:
            scaffs = ("supported", "supported", "independent", "stretch")
            steps = tuple(
                s.model_copy(update={"scaffolding": scaffs[min(i, len(scaffs) - 1)]}) for i, s in enumerate(tpl.steps)
            )
            tpl = tpl.model_copy(update={"steps": steps})
        return tpl
    if mode in _LETTERS:
        return syn.synthetic_mode_template(mode, "flashtap.phonics_letters", params={"variant": mode.value})
    if mode in _WORDS:
        return syn.synthetic_mode_template(mode, "flashtap.phonics_words", params={"variant": mode.value})
    if mode in _GROUP:
        grp, rob = _GROUP[mode]
        return syn.synthetic_mode_template(mode, "flashtap.phonics_group", params={"group": grp, "robot": rob})
    if mode in _PHASE4:
        return syn.synthetic_mode_template(mode, "flashtap.phase4", params={"variant": mode.value})
    if mode in _DIGRAPH:
        dg, same = _DIGRAPH[mode]
        return syn.synthetic_mode_template(mode, "flashtap.digraph_pair", params={"digraph": dg, "same": same})
    return syn.synthetic_mode_template(mode, "flashtap.phonics_robot", params={"variant": mode.value})


BUILDERS = dict.fromkeys(ALL_MODES, _w3p_builder)


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def test_exports_cover_all_54_modes() -> None:
    assert len(ALL_MODES) == 54
    assert len(set(ALL_MODES)) == 54
    assert set(BUILDERS) == set(ALL_MODES)
    assert {f"{g.ref}@{g.version}" for g in GENERATORS} == {
        "flashtap.phonics_blend@1",
        "flashtap.phonics_letters@1",
        "flashtap.phonics_words@1",
        "flashtap.phonics_group@1",
        "flashtap.phonics_robot@1",
        "flashtap.phase4@1",
        "flashtap.digraph_pair@1",
    }


@pytest.mark.parametrize("mode", ALL_MODES, ids=lambda m: m.value)
def test_verify_template_draft_200_seeds(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, f"{mode.value} failed verify_template: {[i.model_dump() for i in report.issues]}"
    assert all(i.severity != "error" for i in report.issues)
    assert all(i.severity != "warning" for i in report.issues), (
        f"{mode.value} warnings: {[i.model_dump() for i in report.issues if i.severity == 'warning']}"
    )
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
        assert "noto:" not in built.prompt.lower()
        assert "lucide:" not in built.prompt.lower()
        assert "noto:" not in built.say.lower()
        assert "lucide:" not in built.say.lower()
        if "show" in built.stimulus:
            assert not built.stimulus["show"].lower().startswith(("noto:", "lucide:"))


def test_generators_check_samples_placeholders_and_cardinality() -> None:
    ctx = build_verification_context()
    step2 = Step(label="two", scaffolding="supported", choices=2)
    step3 = Step(label="three", scaffolding="independent", choices=3)
    step4 = Step(label="four", scaffolding="stretch", choices=4)

    blend_gen = PhonicsBlendGenerator()
    assert (
        blend_gen.placeholders(PhonicsBlendParams(variant="sound_talk"), blend_gen.DataModel()) == PHONICS_PLACEHOLDERS
    )
    assert blend_gen.expected_cardinality(PhonicsBlendParams(variant="beats"), blend_gen.DataModel(), step2) == 4
    assert blend_gen.expected_cardinality(PhonicsBlendParams(variant="beats", top=2), blend_gen.DataModel(), step2) == 2
    assert blend_gen.expected_cardinality(PhonicsBlendParams(variant="count_sounds"), blend_gen.DataModel(), step2) == 4
    assert (
        blend_gen.expected_cardinality(PhonicsBlendParams(variant="count_sounds", top=0), blend_gen.DataModel(), step2)
        == 2
    )
    assert (
        blend_gen.expected_cardinality(PhonicsBlendParams(variant="count_sounds", top=1), blend_gen.DataModel(), step2)
        == 2
    )
    assert (
        blend_gen.expected_cardinality(PhonicsBlendParams(variant="sound_talk"), blend_gen.DataModel(), step2) is None
    )
    bb = blend_gen.generate(
        ctx, PhonicsBlendParams(variant="rhyme", top=2), blend_gen.DataModel(), Wording(), step4, random.Random(3)
    )
    _assert_option_contract(blend_gen, bb)
    # `rhyme` enables `read_aloud` and `say_on_hover` via `Body`, not `rounds.TEMPLATES`.
    rhyme_tpl = BUILDERS[Mode.RHYME](Mode.RHYME)
    assert all(s.aids.read_aloud and s.aids.say_on_hover for s in rhyme_tpl.steps)
    # `beats` keeps both `(choices=3, top=3)` steps with distinct scaffolding (`supported` -> `independent`).
    beats_tpl = BUILDERS[Mode.BEATS](Mode.BEATS)
    assert [s.scaffolding for s in beats_tpl.steps] == ["supported", "supported", "independent", "stretch"]

    letters_gen = PhonicsLettersGenerator()
    assert (
        letters_gen.placeholders(PhonicsLettersParams(variant="capital_sound"), letters_gen.DataModel())
        == PHONICS_PLACEHOLDERS
    )
    assert (
        letters_gen.expected_cardinality(PhonicsLettersParams(variant="double_count"), letters_gen.DataModel(), step2)
        == 1
    )
    assert (
        letters_gen.expected_cardinality(
            PhonicsLettersParams(variant="two_sounds_letters"), letters_gen.DataModel(), step2
        )
        == 2
    )
    assert (
        letters_gen.expected_cardinality(PhonicsLettersParams(variant="double_letters"), letters_gen.DataModel(), step2)
        == 5
    )
    assert (
        letters_gen.expected_cardinality(PhonicsLettersParams(variant="letter_name"), letters_gen.DataModel(), step2)
        is None
    )
    lb = letters_gen.generate(
        ctx,
        PhonicsLettersParams(variant="double_count"),
        letters_gen.DataModel(),
        Wording(),
        step2,
        random.Random(1),
    )
    assert lb.answer == "n1"
    _assert_option_contract(letters_gen, lb)

    words_gen = PhonicsWordsGenerator()
    assert (
        words_gen.placeholders(PhonicsWordsParams(variant="read_word"), words_gen.DataModel()) == PHONICS_PLACEHOLDERS
    )
    wb = words_gen.generate(
        ctx,
        PhonicsWordsParams(variant="tricky_words", top=3),
        words_gen.DataModel(),
        Wording(),
        step4,
        random.Random(2),
    )
    _assert_option_contract(words_gen, wb)

    group_gen = PhonicsGroupGenerator()
    assert group_gen.placeholders(PhonicsGroupParams(group="consonant"), group_gen.DataModel()) == PHONICS_PLACEHOLDERS
    assert group_gen.expected_cardinality(PhonicsGroupParams(group="diphthong"), group_gen.DataModel(), step2) == 2
    assert group_gen.expected_cardinality(PhonicsGroupParams(group="r_vowel"), group_gen.DataModel(), step2) == 3
    assert group_gen.expected_cardinality(PhonicsGroupParams(group="consonant"), group_gen.DataModel(), step2) == 4
    assert group_gen.expected_cardinality(PhonicsGroupParams(group="long_vowel"), group_gen.DataModel(), step2) == 5
    assert (
        group_gen.expected_cardinality(PhonicsGroupParams(group="long_vowel", robot=True), group_gen.DataModel(), step2)
        == 2
    )
    gb = group_gen.generate(
        ctx,
        PhonicsGroupParams(group="centring", robot=False, top=1),
        group_gen.DataModel(),
        Wording(),
        step3,
        random.Random(5),
    )
    assert gb.stimulus["mode"] == Mode.CENTRING_SOUNDS.value
    _assert_option_contract(group_gen, gb)
    rgb = group_gen.generate(
        ctx,
        PhonicsGroupParams(group="consonant", robot=True),
        group_gen.DataModel(),
        Wording(),
        step2,
        random.Random(5),
    )
    assert rgb.stimulus["mode"] == Mode.ROBOT_DIGRAPH.value
    _assert_option_contract(group_gen, rgb)

    robot_gen = PhonicsRobotGenerator()
    assert (
        robot_gen.placeholders(PhonicsRobotParams(variant="robot_talk"), robot_gen.DataModel()) == PHONICS_PLACEHOLDERS
    )
    assert (
        robot_gen.expected_cardinality(PhonicsRobotParams(variant="same_different"), robot_gen.DataModel(), step2) == 2
    )
    rb = robot_gen.generate(
        ctx, PhonicsRobotParams(variant="robot_alphabet"), robot_gen.DataModel(), Wording(), step2, random.Random(6)
    )
    _assert_option_contract(robot_gen, rb)

    p4_gen = Phase4Generator()
    assert p4_gen.placeholders(Phase4Params(variant="read_cluster"), p4_gen.DataModel()) == PHONICS_PLACEHOLDERS
    assert (
        p4_gen.expected_cardinality(Phase4Params(variant="count_cluster_sounds", top=0), p4_gen.DataModel(), step2) == 2
    )
    assert (
        p4_gen.expected_cardinality(Phase4Params(variant="count_cluster_sounds", top=1), p4_gen.DataModel(), step2) == 3
    )
    assert p4_gen.expected_cardinality(Phase4Params(variant="read_long_word"), p4_gen.DataModel(), step2) is None
    pb = p4_gen.generate(
        ctx, Phase4Params(variant="read_long_word", top=0), p4_gen.DataModel(), Wording(), step3, random.Random(4)
    )
    assert "·" in pb.stimulus["show"]
    _assert_option_contract(p4_gen, pb)

    dp_gen = DigraphPairGenerator()
    assert dp_gen.placeholders(DigraphPairParams(digraph="oo"), dp_gen.DataModel()) == PHONICS_PLACEHOLDERS
    ob = dp_gen.generate(
        ctx, DigraphPairParams(digraph="oo", same=False, top=2), dp_gen.DataModel(), Wording(), step3, random.Random(2)
    )
    assert ob.stimulus["mode"] == Mode.OO_SOUND.value
    assert ob.stimulus["show"] == "speaker-high-volume"
    assert ob.pictures == ("speaker-high-volume",)
    _assert_option_contract(dp_gen, ob)
    tb = dp_gen.generate(
        ctx, DigraphPairParams(digraph="th", same=True), dp_gen.DataModel(), Wording(), step3, random.Random(2)
    )
    assert tb.stimulus["mode"] == Mode.SAME_TH.value
    assert tb.pictures == (tb.stimulus["show"],)
    _assert_option_contract(dp_gen, tb)


def test_phonics_group_and_digraph_params_reject_extra_fields() -> None:
    with pytest.raises(Exception, match="Extra inputs are not permitted"):
        PhonicsGroupParams.model_validate({"group": "consonant", "robot": False, "unknown": 1})
    with pytest.raises(Exception, match="Extra inputs are not permitted"):
        DigraphPairParams.model_validate({"digraph": "oo", "same": False, "unknown": 1})


def test_template_stimulus_matches_legacy_for_speaker_and_robot_modes() -> None:
    ctx = build_verification_context()
    reg = _registry()
    for mode in (Mode.OO_SOUND, Mode.TH_SOUND, Mode.SOUND_TALK, Mode.ROBOT_DIGRAPH, Mode.WORD_WITH_LETTERS):
        tpl = BUILDERS[mode](mode)
        gen = reg.get(tpl.generator.ref, tpl.generator.version)
        step = tpl.steps[0]
        params = gen.ParamsModel.model_validate({**tpl.generator.params, **step.params})
        built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, step, random.Random(11))
        with native_body.use_template_specs({mode.value: tpl}):
            legacy = rounds.at_level(mode, 0, 11)
        assert built.prompt == legacy.prompt
        assert built.hear == legacy.hear
        assert built.stimulus["mode"] == mode.value
        assert built.stimulus["mechanic"] == legacy.mechanic.value
        assert bool(built.stimulus.get("show")) == bool(legacy.show)


def _assert_option_contract(gen: object, built: object) -> None:
    from typing import Any

    g: Any = gen
    b: Any = built
    assert g.check(b.key, {"option_id": b.answer}).correct is True
    assert g.check(b.key, {"option": b.answer}).correct is True
    assert g.check(b.key, {}).correct is False
    assert g.check(b.key, {"option_id": "__invalid__"}).correct is False
    for opt in b.options:
        if not opt.correct:
            verdict = g.check(b.key, {"option_id": opt.id})
            assert verdict.correct is False
            assert verdict.reason == opt.distractor
    samples = g.sample_responses(b, b.key)
    assert all(g.check(b.key, resp).correct is True for resp in samples.valid)
    assert all(g.check(b.key, resp).correct is False for resp in samples.invalid)
    for trap in samples.traps:
        verdict = g.check(b.key, trap.response)
        assert verdict.correct is False
        assert verdict.reason == trap.misconception
