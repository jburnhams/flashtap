"""The reading spine's first rounds (`templates/track_b/first_letters.py`): letter shapes, letters for a sound, and the
robot's sound for letters; and `grapheme_sound`'s wrong sounds."""

from __future__ import annotations

import random
from typing import Any

import pytest
from sqlalchemy import create_engine
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import BuiltRound, RoundTemplate, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.learners import db as learner_db
from flashtap.templates.registry import default_registry
from flashtap.templates.track_b import first_letters as fl
from tests import _synthetic as syn

PHASE_2 = ("s", "a", "t", "p", "i", "n", "m", "d", "g", "o", "c", "k", "ck", "e", "u", "r", "h", "b", "f", "ff", "l", "ll", "ss")  # fmt: skip
PHASE_3 = ("j", "v", "w", "x", "y", "z", "qu", "ch", "sh", "th", "ng", "ai", "ee", "igh", "oa", "oo", "ar", "or", "ur", "ow", "oi", "ear", "air", "ure", "er")  # fmt: skip


def _built(ref: str, params: dict[str, Any], choices: int, seed: int) -> BuiltRound:
    generator = default_registry().get(ref, 1)
    built = generator.generate(
        VerificationContext(),
        generator.ParamsModel.model_validate(params),
        generator.DataModel(),
        Wording(),
        Step(label="x", scaffolding="independent", choices=choices),
        random.Random(seed),
    )
    assert len(built.options) == choices
    assert sum(o.correct for o in built.options) == 1
    assert len({o.word for o in built.options}) == choices
    right = next(o for o in built.options if o.correct)
    assert built.answer == right.id
    assert generator.check(built.key or {}, {"option_id": right.id}).correct
    wrong = next(o for o in built.options if not o.correct)
    assert generator.check(built.key or {}, {"option_id": wrong.id}).reason == wrong.distractor
    return built


def _show(built: BuiltRound) -> str:
    return (built.stimulus or {})["show"]


@pytest.mark.parametrize("letters", ["look_alikes", "mirrors"])
def test_a_letter_is_found_among_ones_like_it_and_nothing_says_which_it_is(letters: str) -> None:
    for seed in range(200):
        built = _built("flashtap.letter_shapes", {"letters": letters}, 3, seed)
        assert next(o.word for o in built.options if o.correct) == _show(built)
        assert any(o.distractor not in (None, dx.RANDOM) for o in built.options)
        # a name or a sound said would make it a round about that
        assert built.say == "Look at the letter. Tap the same letter."


def test_every_mirror_of_b_is_beside_it_with_four_tiles() -> None:
    seen = {
        _show(b): {o.word for o in b.options}
        for b in (_built("flashtap.letter_shapes", {"letters": "mirrors"}, 4, s) for s in range(100))
    }
    assert seen["b"] == {"b", "d", "p", "q"}
    assert "w" in seen["m"]


@pytest.mark.parametrize("letters", ["look_alikes", "mirrors"])
def test_only_one_word_has_the_letter(letters: str) -> None:
    for seed in range(200):
        built = _built("flashtap.letter_shapes", {"form": "in_word", "letters": letters}, 3, seed)
        assert [_show(built) in (o.word or "") for o in built.options] == [o.correct for o in built.options]


def test_too_many_tiles_are_refused() -> None:
    with pytest.raises(ValueError, match="more than"):
        _built("flashtap.letter_shapes", {"form": "in_word"}, 4, 0)
    with pytest.raises(ValueError, match="allow beside"):
        _built("flashtap.letters_for_sound", {"graphemes": ["sh", "ch", "th"]}, 3, 1)
    with pytest.raises(ValueError, match="qq"):
        _built("flashtap.letters_for_sound", {"graphemes": ["sh", "qq", "th"]}, 2, 1)


@pytest.mark.parametrize("graphemes", [PHASE_2, PHASE_3])
@pytest.mark.parametrize("wrong", ["apart", "near"])
def test_every_sound_is_asked_and_no_wrong_letters_make_it(graphemes: tuple[str, ...], wrong: str) -> None:
    asked: set[str] = set()
    for seed in range(500):
        built = _built("flashtap.letters_for_sound", {"graphemes": graphemes, "wrong": wrong}, 4, seed)
        right = next(o for o in built.options if o.correct)
        asked.add(right.word or "")
        sound = built.hear.strip("/")
        for o in built.options:
            assert o.correct or sound not in fl.says(o.word or "")
            assert o.word not in built.say.replace(".", "").replace(",", "").split()  # never read off the sentence
    assert asked == set(graphemes)


def test_near_wrong_letters_are_closer_in_sound_than_apart_ones() -> None:
    def close(wrong: str) -> int:
        rounds = [
            _built("flashtap.letters_for_sound", {"graphemes": PHASE_2, "wrong": wrong}, 3, s) for s in range(200)
        ]
        return sum(o.distractor == dx.PHONOLOGICAL_NEIGHBOUR for b in rounds for o in b.options)

    assert close("near") > 250
    assert close("apart") == 0


def test_the_close_step_of_phase_3_lays_sounds_heard_as_each_other() -> None:
    """Letters in pairs had no near sound at all, so "close together" was as random as "apart" (review, 2027-01-01)."""
    for seed in range(200):
        built = _built("flashtap.letters_for_sound", {"graphemes": PHASE_3, "wrong": "near"}, 4, seed)
        near = any(o.distractor == dx.PHONOLOGICAL_NEIGHBOUR for o in built.options)
        assert near or built.hear == "/ŋ/", built  # n and m, heard as ng, are not Phase 3 letters
        card = _built("flashtap.grapheme_sound", {"graphemes": PHASE_3, "wrong": "near"}, 3, seed)
        close = {n for g in fl.correspondences((_show(card),)) for n in dx.close_sounds(g.phoneme)}
        assert _show(card) == "ng" or close & {(o.word or "").strip("/") for o in card.options}, card


def test_a_sound_card_asks_for_nothing_to_be_said() -> None:
    for letters, ask in (("s", "What sound does this letter make?"), ("sh", "What sound do these letters make?")):
        built = _built(
            "flashtap.grapheme_sound",
            {"graphemes": [letters, "m", "t"]},
            2,
            next(
                s
                for s in range(50)
                if _show(_built("flashtap.grapheme_sound", {"graphemes": [letters, "m", "t"]}, 2, s)) == letters
            ),
        )
        assert built.prompt.startswith(ask)


def test_only_the_right_letters_are_heard_in_the_word() -> None:
    for seed in range(600):
        built = _built("flashtap.letters_for_sound", {"graphemes": PHASE_3, "form": "in_word"}, 3, seed)
        for o in built.options:
            assert o.correct == ((o.word or "") in built.hear)
        if built.hear == "sure":
            assert not {"sh", "ch", "or"} & {o.word for o in built.options}


@pytest.mark.parametrize("graphemes", [PHASE_2, PHASE_3])
def test_the_robot_is_right_half_the_time_and_never_wrong_with_a_sound_the_letters_make(
    graphemes: tuple[str, ...],
) -> None:
    vowels = {g.phoneme for g in lexicon.words().gpcs if g.grapheme[0] in "aeiou"}
    right = 0
    for seed in range(400):
        built = _built(
            "flashtap.letters_for_sound", {"graphemes": graphemes, "form": "robot", "wrong": "near"}, 2, seed
        )
        said, shown = built.hear.strip("/"), _show(built)
        own = {g.phoneme for g in fl.correspondences((shown,))}
        assert (built.answer == "yes") == (said in own)
        assert said in own or said not in fl.says(shown)
        assert (said in vowels) == (shown[0] in "aeiou")  # a vowel's letters are never taken for a consonant
        right += built.answer == "yes"
    assert 150 < right < 250


def test_a_sound_card_never_has_a_sound_its_letters_also_make() -> None:
    for wrong in ("apart", "near"):
        for seed in range(300):
            built = _built("flashtap.grapheme_sound", {"graphemes": PHASE_3, "wrong": wrong}, 3, seed)
            for o in built.options:
                assert o.correct or (o.word or "").strip("/") not in fl.says(_show(built))
    with pytest.raises(ValueError, match="allow"):
        _built("flashtap.grapheme_sound", {"graphemes": ["ow", "oa", "sh"], "wrong": "near"}, 3, 5)


def test_near_sounds_are_closer_than_apart_ones_on_a_card_and_from_the_robot() -> None:
    def close(ref: str, params: dict[str, Any], wrong: str, choices: int) -> int:
        n = 0
        for seed in range(200):
            b = _built(ref, {"graphemes": PHASE_2, "wrong": wrong, **params}, choices, seed)
            mine = {p for g in fl.correspondences((_show(b),)) for p in dx.phonological_neighbours(g.phoneme)}
            heard = [b.hear] if params else [o.word or "" for o in b.options if not o.correct]
            n += sum(w.strip("/") in mine for w in heard)
        return n

    for ref, params, choices in (
        ("flashtap.grapheme_sound", {}, 3),
        ("flashtap.letters_for_sound", {"form": "robot"}, 2),
    ):
        assert close(ref, params, "near", choices) > 2 * close(ref, params, "apart", choices) + 30


def test_a_wrong_tap_on_th_is_told_both_its_sounds() -> None:
    told = {
        o.feedback
        for s in range(200)
        for o in _built("flashtap.letters_for_sound", {"graphemes": ["th", "sh", "ch", "ng"]}, 3, s).options
        if o.word == "th" and not o.correct
    }
    assert told
    assert all("th makes /θ/ or /ð/" in t for t in told)


def test_a_template_of_numbered_sound_tiles_verifies(db_env: str) -> None:
    from flashtap.templates.api import verify_spec

    spec = next(t for t in syn.synthetic_templates_for_all_generators() if t.id == "syn_grapheme_sound")
    sounds = spec.model_dump(mode="json")
    sounds["generator"]["params"] = {"graphemes": list(PHASE_2), "wrong": "apart"}
    engine = create_engine(db_env)
    try:
        assert verify_spec(engine, sounds, seeds=20).ok
    finally:
        engine.dispose()


@pytest.mark.parametrize(("negative", "failed"), [([0], []), (["first"], ["syn_grapheme_sound"])])
def test_a_live_template_of_numbered_sound_tiles_imports_live(db_env: str, negative: Any, failed: list[str]) -> None:
    from flashtap.templates.export import export_release_bundle, import_release_bundle

    spec = next(t for t in syn.synthetic_templates_for_all_generators() if t.id == "syn_grapheme_sound")
    raw = spec.model_dump(mode="json")
    raw["generator"]["params"] = {"graphemes": ["p", "t", "s", "a"]}
    raw["extensions"] = {**raw.get("extensions", {}), "negative": negative}
    with scratch_database(False) as src_url:
        src, dst = scratch_engine(src_url), create_engine(db_env)
        try:
            learner_db.PROJECT.upgrade(src)
            syn.seed_synthetic_db(src, templates=[RoundTemplate.model_validate(raw)], live_ids=[spec.id])
            out = import_release_bundle(dst, export_release_bundle(src, release_id="r"), seeds=10)
        finally:
            src.dispose()
            dst.dispose()
    assert out["failed"] == failed
    assert out["published"] == 1 - len(failed)


def test_a_tiles_number_is_no_stand_in_for_a_picture_of_that_name() -> None:
    from flashtap.templates.wanted import with_stand_ins

    known = with_stand_ins({"icon": {"picture": "picture:1"}}, VerificationContext(), stand_in=False).etch_assets
    assert known is not None
    assert "1" in known
    assert "picture:1" not in known
