"""A template's own words for reading and spelling, and a sound round's own wrong letters."""

from __future__ import annotations

import random
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine
from strata_python.templates import Step, Wording

from flashtap.templates import api
from flashtap.templates.registry import default_registry
from tests._synthetic import synthetic_templates_for_all_generators

ENDINGS = [
    {"word": "station", "picture": "noto:station", "parts": ["s", "t", "a", "tion"]},
    {"word": "nature", "picture": "noto:deciduous-tree", "parts": ["n", "a", "ture"]},
    {"word": "picture", "picture": "noto:framed-picture", "parts": ["p", "i", "c", "ture"]},
    "sock",
]
NAMES = {w if isinstance(w, str) else w["word"] for w in ENDINGS}


def _rounds(ref: str, params: dict[str, Any], choices: int = 3, seeds: int = 40) -> list[Any]:
    g = default_registry().get(ref, 1)
    p = g.ParamsModel.model_validate(params)
    step = Step.model_construct(id="s", choices=choices, params={}, level=0)
    return [g.generate(None, p, g.DataModel(), Wording(), step, random.Random(s)) for s in range(seeds)]


@pytest.mark.parametrize("variant", ["read_word", "word_for_picture", "tricky_words"])
def test_a_words_round_shows_only_the_templates_words(variant: str) -> None:
    built = _rounds("flashtap.phonics_words", {"variant": variant, "words": ENDINGS})
    assert {o.word for b in built for o in b.options} <= NAMES
    assert {o.word for b in built for o in b.options if o.correct} == NAMES


def test_spelling_takes_the_templates_words_and_tiles() -> None:
    built = _rounds("flashtap.spelling_build", {"words": ENDINGS, "spare_tiles": 1})
    spelt = {"".join(str(p.word) for p in sorted(b.pieces, key=lambda p: p.id) if p.id.startswith("t")) for b in built}
    assert spelt == NAMES
    for b in built:  # the scored order: each place takes the tile that spells that part of the word
        by_id = {p.id: str(p.word) for p in b.pieces}
        assert "".join(by_id[place.takes[0]] for place in b.places) == b.hear
    tiles = {p.word for b in built for p in b.pieces}
    assert {"tion", "ture", "ck"} <= tiles


def test_wrong_letters_can_be_chosen_as_well_as_the_one_asked() -> None:
    params = {"group": "consonant", "graphemes": ["sh"], "wrong_graphemes": ["j", "v", "qu", "sh"]}
    built = _rounds("flashtap.phonics_group", params)
    assert {o.word for b in built for o in b.options} == {"sh", "j", "v", "qu"}
    with pytest.raises(ValueError, match="too few"):
        _rounds("flashtap.phonics_group", params | {"wrong_graphemes": ["j"]}, seeds=1)


@pytest.mark.parametrize(
    ("words", "match"),
    [
        (["cat"], "too few"),
        (["cat", "cat"], "twice"),
        (["boat", "ship"], "taken for each other"),
        (["cat", "Dog"], "small letters"),
        (["cat", "gun"], "not a word to ask"),
        (["cat", "color"], "colour"),
        (["cat", "adventure"], "no picture"),
        (["cat", {"word": "station", "picture": "noto:no-such-thing"}], "Not a picture"),
        (["cat", {"word": "station", "picture": "noto:cat"}], "same picture"),
    ],
)
def test_a_list_that_cannot_make_a_round_is_refused(words: list[Any], match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        _rounds("flashtap.phonics_words", {"variant": "read_word", "words": words})


def test_words_that_sound_alike_are_not_heard_together() -> None:
    with pytest.raises(ValidationError, match="sound the same"):
        _rounds("flashtap.phonics_words", {"variant": "tricky_words", "words": ["to", "two", "the"]})


@pytest.mark.parametrize(
    ("params", "match"),
    [({"robot": True, "wrong_graphemes": ["j"]}, "sound-pick"), ({"wrong_graphemes": ["zq"]}, "teach no")],
)
def test_wrong_letters_that_cannot_be_used_are_refused(params: dict[str, Any], match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        _rounds("flashtap.phonics_group", {"group": "consonant"} | params)


@pytest.mark.parametrize(
    ("params", "match"),
    [
        ({"words": ["adventure"]}, "no picture"),
        ({"words": [{"word": "station", "picture": "noto:station"}]}, "letter tiles"),
        ({"words": [{"word": "station", "picture": "noto:station", "parts": ["st", "ation", "x"]}]}, "spell"),
        ({"words": ["tent"]}, "repeats a tile"),
        ({"words": ["sock"], "single_letters": True}, "single_letters"),
    ],
)
def test_spelling_words_without_usable_tiles_are_refused(params: dict[str, Any], match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        _rounds("flashtap.spelling_build", params)


def test_fewer_words_than_a_steps_choices_says_so() -> None:
    with pytest.raises(ValueError, match="too few for 4"):
        _rounds("flashtap.phonics_words", {"variant": "read_word", "words": ["cat", "dog"]}, choices=4)


def test_missing_word_takes_no_words() -> None:
    with pytest.raises(ValidationError, match="authored_choice"):
        _rounds("flashtap.phonics_words", {"variant": "missing_word", "words": ["cat", "dog"]})


def test_a_replacement_picture_must_exist() -> None:
    g = default_registry().get("flashtap.calculation", 1)
    with pytest.raises(ValidationError, match="Not a picture"):
        g.ParamsModel.model_validate({"variant": "add", "pictures": {"chicken": "noto:hen"}})


def test_a_template_of_its_own_words_passes_the_checker(db_engine: Engine) -> None:
    refs = ("flashtap.phonics_words", "flashtap.spelling_build")
    specs = {t.generator.ref: t for t in synthetic_templates_for_all_generators() if t.generator.ref in refs}
    assert set(specs) == set(refs)
    for ref, params in ((refs[0], {"variant": "read_word"}), (refs[1], {})):
        spec = specs[ref].model_dump(mode="json")
        spec["generator"]["params"] = params | {"words": ENDINGS}
        report = api.verify_spec(db_engine, spec, mode="draft")
        assert report.ok, [(i.code, i.message) for i in report.issues]


def test_spare_tiles_avoid_the_sounds_a_known_word_has() -> None:
    built = _rounds("flashtap.spelling_build", {"words": ["mother"], "spare_tiles": 3})
    assert "u" not in {p.word for b in built for p in b.pieces}


@pytest.mark.parametrize(
    ("ref", "params", "match"),
    [
        (
            "flashtap.spelling_build",
            {"words": [{"word": "question", "picture": "noto:chicken", "parts": list("question")}]},
            "at most 7",
        ),
        (
            "flashtap.phonics_words",
            {"variant": "tricky_words", "words": ["said", "was", {"word": "one", "picture": "noto:no-such"}]},
            "Not a picture",
        ),
        ("flashtap.spelling_build", {"words": [{"word": "cat", "picture": "NOTO:no-such"}]}, "Not a picture"),
    ],
)
def test_more_bad_lists_are_refused(ref: str, params: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        _rounds(ref, params, seeds=1)
