"""A spelling step with `gap` asks for the missing letters, set against the group's other spellings."""

import random
from typing import cast

from strata_python.templates import Step, VerificationContext, Wording

from flashtap.templates.families.spelling_patterns import (
    SpellingPatternGenerator,
    SpellingPatternParams,
    _gap_word,
    _real_words,
    spelling_words,
)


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
        gapped, _, others = _gap_word(word)
        for letters in others:
            assert gapped.replace("__", letters).lower() not in _real_words()


def test_every_group_asked_with_gaps_has_rounds_at_two_tiles():
    for group in ("read_tch_dge_ge", "read_tion_ture", "gpc_alt_oa"):
        for seed in range(50):
            assert len(_round(group, 2, seed).options) == 2
