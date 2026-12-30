"""A template that says what fills it (`every`) must list every line its rounds can say: the voice build no longer
looks for them by drawing rounds, so a line left out here is a line no clip is made for."""

import pytest

import tests._synthetic as syn
from flashtap import rounds, voice
from flashtap.mechanics import Mode
from flashtap.templates import native_body

DECLARED = [Mode.SPELL_WORD, Mode.SPELLED_RIGHT]


@pytest.mark.parametrize("mode", DECLARED)
def test_every_line_a_drawn_round_says_is_declared(mode: Mode) -> None:
    with native_body.use_template_specs(syn.synthetic_templates_for_modes(DECLARED)):
        declared = native_body.every_native_round(mode)
        assert declared is not None
        lines = {line for r in declared for line in voice.round_lines(r)}
        drawn = [
            rounds.at_level(mode, level, seed)
            for level in range(len(rounds.TEMPLATES[mode].levels))
            for seed in range(150)
        ]
        drawn += [rounds.generate(mode, c, seed) for c in (rounds.MIN_CHOICES, 4) for seed in range(150)]
        assert {line for r in drawn for line in voice.round_lines(r)} <= lines
        assert voice.sweep_kinds(range(3), range(3))[mode] == lines


def test_a_template_with_spare_tiles_declares_every_letter_that_can_be_spare() -> None:
    specs = syn.synthetic_templates_for_modes([Mode.SPELL_WORD])
    spec = specs[Mode.SPELL_WORD.value]
    generator = spec.generator.model_copy(update={"params": {**spec.generator.params, "spare_tiles": 2}})
    with native_body.use_template_specs({Mode.SPELL_WORD.value: spec.model_copy(update={"generator": generator})}):
        declared = native_body.every_native_round(Mode.SPELL_WORD)
        assert declared is not None
        said = {line for r in declared for line in voice.round_lines(r)}
        drawn = [rounds.at_level(Mode.SPELL_WORD, 0, seed) for seed in range(200)]
        assert {line for r in drawn for line in voice.round_lines(r)} <= said


def test_a_kind_that_declares_nothing_or_rewords_after_is_swept() -> None:
    specs = syn.synthetic_templates_for_modes([Mode.COUNTING, Mode.SPELLED_RIGHT])
    spec = specs[Mode.SPELLED_RIGHT.value]
    generator = spec.generator.model_copy(update={"params": {**spec.generator.params, "use_wording": True}})
    specs = {**specs, Mode.SPELLED_RIGHT.value: spec.model_copy(update={"generator": generator})}
    with native_body.use_template_specs(specs):
        assert native_body.every_native_round(Mode.COUNTING) is None
        assert native_body.every_native_round(Mode.SPELLED_RIGHT) is None
    with native_body.use_template_specs({}):
        assert native_body.every_native_round(Mode.SPELL_WORD) is None
