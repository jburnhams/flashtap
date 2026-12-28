"""`flashtap.sound_reading@1`: one sound, several spellings, read."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, Wording, verify_template

from flashtap.templates import build_verification_context, default_registry
from flashtap.templates.families.sound_reading import SoundReadingParams
from flashtap.templates.families.spelling_patterns import groups, spelling_words
from tests._synthetic import synthetic_template

SOUNDS = {w.word: w.sound for w in spelling_words()}
SPELLINGS = {w.word: w.spelling for w in spelling_words()}


def _build(params: dict[str, object], seed: int, choices: int = 3):
    gen = default_registry().get("flashtap.sound_reading", 1)
    step = Step(label="s", scaffolding="supported", choices=choices)
    built = gen.generate(
        build_verification_context(),
        gen.ParamsModel.model_validate(params),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(seed),
    )
    return gen, built


def _askable() -> list[tuple[str, str]]:
    # the endings are all one sound, so only a heard word can be asked of them
    return [(g, v) for g in groups() for v in ("same_sound", "hear_word") if (g, v) != _ONE_SOUND]


_ONE_SOUND = ("read_endings_le_al_el_il", "same_sound")


@pytest.mark.parametrize(("group", "variant"), _askable())
def test_every_group_builds_a_round_with_one_right_tile(group: str, variant: str) -> None:
    for seed in range(60):
        gen, built = _build({"group": group, "variant": variant}, seed, 4)
        assert len({o.word for o in built.options}) == 4
        assert [o.correct for o in built.options].count(True) == 1
        assert gen.check(built.key, {"option": built.answer}).correct
        wrong = [o for o in built.options if not o.correct]
        assert not gen.check(built.key, {"option": wrong[0].id}).correct
        if variant == "same_sound":
            target, answer = built.target_word, built.answer.removeprefix("w_")
            assert answer != target
            assert SOUNDS[answer] == SOUNDS[target]
            assert all(SOUNDS[o.word] != SOUNDS[target] for o in wrong)
            assert built.stimulus is not None
            assert built.prompt.startswith(target)
            mark = built.stimulus.get("mark")
            assert (mark is None) == ("-" in SPELLINGS[target])
            assert mark is None or mark.replace("[", "").replace("]", "") == target


def test_the_same_letters_with_another_sound_are_offered() -> None:
    for seed in range(30):
        _, built = _build({"group": "gpc_alt_oa", "spellings": ["ow"]}, seed)
        assert any(SPELLINGS[o.word] == "ow" and SOUNDS[o.word] == "/aʊ/" for o in built.options)


def test_one_sound_and_one_spelling_can_be_asked_alone() -> None:
    for seed in range(30):
        _, built = _build({"group": "gpc_alt_air_ear", "sound": "/ɪə/", "spellings": ["eer"]}, seed)
        assert SOUNDS[built.target_word] == "/ɪə/"


@pytest.mark.parametrize(
    "params",
    [
        {"group": "nope"},
        {"group": "gpc_alt_oa", "spellings": ["igh"]},
        {"group": "gpc_alt_oa", "sound": "/aɪ/"},
        {"group": "read_endings_le_al_el_il"},
    ],
)
def test_a_round_that_could_not_be_asked_is_refused(params: dict) -> None:
    with pytest.raises(ValidationError):
        SoundReadingParams.model_validate(params)


@pytest.mark.parametrize("variant", ["same_sound", "hear_word"])
def test_a_template_of_it_passes_the_sweep(variant: str) -> None:
    template = synthetic_template(
        "syn_sound_reading_sweep",
        "flashtap.sound_reading",
        params={"group": "gpc_alt_oa", "variant": variant},
        area="english",
    )
    report = verify_template(template, default_registry(), build_verification_context(), seeds=200)
    assert not [i for i in report.issues if i.severity == "error"], report.issues


def test_the_right_tile_is_written_as_the_step_asks() -> None:
    for seed in range(30):
        _, built = _build({"group": "gpc_alt_oa", "spellings": ["ow"]}, seed)
        assert SPELLINGS[built.answer.removeprefix("w_")] == "ow"


@pytest.mark.parametrize(
    ("group", "pair"),
    [
        ("gpc_alt_ee", ("see", "sea")),
        ("gpc_alt_air_ear", ("bare", "bear")),
        ("gpc_alt_air_ear", ("pair", "pear")),
        ("gpc_alt_air_ear", ("dear", "deer")),
    ],
)
def test_a_heard_word_is_never_beside_one_that_sounds_the_same(group: str, pair: tuple[str, str]) -> None:
    for seed in range(300):
        _, built = _build({"group": group, "variant": "hear_word"}, seed, 4)
        if built.target_word in pair:  # both as wrong tiles of another word are fair
            assert len(set(pair) & {o.word for o in built.options}) == 1


def test_only_words_with_enough_tiles_are_asked() -> None:
    for seed in range(40):
        _, built = _build({"group": "read_tch_dge_ge"}, seed, 7)
        assert len(built.options) == 7
