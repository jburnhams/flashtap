"""A spelling step with `gap` asks for the missing letters, set against the group's other spellings."""

import random
from typing import cast

import pytest
from strata_python.templates import Step, VerificationContext, Wording

from flashtap.templates.families.spelling_patterns import (
    _AR_SPELLINGS,
    _SPELLINGS,
    SpellingPatternGenerator,
    SpellingPatternParams,
    _gap_round,
    _gap_word,
    _real_words,
    spelling_words,
)
from flashtap.templates.own_wording import OwnWording

GENERATORS_WITH_WORDING = OwnWording(SpellingPatternGenerator())


def _round(group, choices, seed):
    step = Step(label="step", scaffolding="supported", choices=choices)
    params = SpellingPatternParams(group=group, gap=True)
    ctx = cast("VerificationContext", None)
    return SpellingPatternGenerator().generate(ctx, params, params, Wording(), step, random.Random(seed))


def test_the_right_letters_fill_the_gap_and_the_groups_other_spelling_is_offered():
    for seed in range(100):
        built = _round("read_tion_ture", 2, seed)
        gapped = built.prompt.split()[-1]
        right = next(o for o in built.options if o.correct)
        assert gapped.replace("__", right.label) == built.target_word
        assert {o.label for o in built.options} == {"tion", "ture"}


def test_no_wrong_letters_for_the_same_sound_spell_a_real_word():
    for word in spelling_words():
        gapped, own, others = _gap_word(word)
        for letters in (*own, *others):
            if letters in _SPELLINGS.get(word.sound, ()):
                assert gapped.replace("__", letters).lower() not in _real_words()


def test_wrong_letters_say_the_same_sound_except_in_a_group_set_by_its_letters():
    for word in spelling_words():
        gapped, own, others = _gap_word(word)
        if gapped and word.skill != "read_tion_ture":
            said = _AR_SPELLINGS if word.spelling == "ar" else _SPELLINGS[word.sound]
            assert set(own) | set(others) <= set(said)


def test_every_group_asked_with_gaps_has_rounds_at_two_tiles():
    for group in ("read_tch_dge_ge", "read_tion_ture", "gpc_alt_oa"):
        for seed in range(50):
            built = _round(group, 2, seed)
            assert "__" in built.prompt
            assert len(built.options) == 2


def test_a_two_spelling_group_has_two_answers_for_the_variety_check():
    step = Step(label="step", scaffolding="supported", choices=2)
    params = SpellingPatternParams(group="read_tion_ture", gap=True)
    assert SpellingPatternGenerator().expected_cardinality(params, params, step) == 2


def test_a_capital_in_the_gap_stays_a_capital():
    august = next(w for w in spelling_words() if w.word == "August")
    built = _gap_round(august, 2, random.Random(0))
    right = next(o for o in built.options if o.correct)
    assert built.prompt.split()[-1].replace("__", right.label) == "August"


def test_a_split_spelling_or_own_wording_is_refused_with_gaps():
    with pytest.raises(ValueError, match="asks no 'o-e'"):
        SpellingPatternParams(group="gpc_alt_oa", spellings=("o-e",), gap=True)
    params = GENERATORS_WITH_WORDING.ParamsModel
    with pytest.raises(ValueError, match="hide the gap"):
        params(group="read_tion_ture", gap=True, use_wording=True)
