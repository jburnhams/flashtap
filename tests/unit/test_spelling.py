"""Spelling a word from its sounds (0.70.0, kinds/spelling.py): Spell the word and its held-out Spelled right."""

import random

import pytest

from flashtap import distractors as dx
from flashtap import lexicon, rounds
from flashtap.mechanics import Mode
from flashtap.templates.domains import spelling
from flashtap.templates.domains.spelling import InvalidRound, Thing


def _graphemes(word: str) -> list[str]:
    return [g.grapheme for g in next(t for t in lexicon.words().segmented if t.word == word).sounds]


def test_a_word_that_repeats_a_grapheme_is_left_out_of_the_tile_round_only() -> None:
    tiles = {t.word for top in (3, 4, 5) for t in spelling.spellable(top)}
    every = {t.word for top in (3, 4, 5) for t in spelling._with_sounds(top)}  # pyright: ignore[reportPrivateUsage]
    assert {"tent", "sunset"} <= every
    assert not tiles & {"tent", "sunset"}  # t twice, s twice
    assert {"coin", "crab", "basket", "chicken", "rocket"} <= tiles
    assert tiles < every


@pytest.mark.parametrize("seed", range(40))
@pytest.mark.parametrize("level", range(4))
def test_spell_the_word_has_one_tile_a_sound_and_one_place_for_each(level: int, seed: int) -> None:
    r = rounds.at_level(Mode.SPELL_WORD, level, seed)
    assert len(r.pieces) == len(r.places) >= 3
    spelt = "".join(next(p.word for p in r.pieces if p.id == pl.takes[0]) for pl in r.places)
    assert spelt in {t.word for t in lexicon.words().segmented}
    assert [_graphemes(spelt)[i] for i in range(len(r.places))] == [
        next(p.word for p in r.pieces if p.id == pl.takes[0]) for pl in r.places
    ]  # a digraph is one tile, as the word's sounds are
    assert [pl.word for pl in r.places][:3] == ["first", "second", "third"]


def test_the_steps_lengthen_the_word_and_the_last_two_only_say_it() -> None:
    sizes = [len(rounds.at_level(Mode.SPELL_WORD, lv, 3).pieces) for lv in range(4)]
    assert sizes[0] == 3
    assert sizes[1] == sizes[2] == 4
    assert sizes[3] >= 5
    levels = rounds.TEMPLATES[Mode.SPELL_WORD].levels
    assert [lv.heard for lv in levels] == [False, False, True, True]
    heard = rounds.at_level(Mode.SPELL_WORD, 2, 3)
    assert heard.show.endswith("speaker-high-volume")
    assert heard.prompt == "Listen, then tap the letters in order."
    assert heard.say.startswith("Spell ")  # the word is still said


@pytest.mark.parametrize("seed", range(40))
def test_spelled_right_has_one_right_spelling_and_wrong_ones_that_are_not_words(seed: int) -> None:
    pool = lexicon.words()
    words = {t.word for t in (*pool.everything, *pool.later)}
    r = rounds.at_level(Mode.SPELLED_RIGHT, 2, seed)
    right = [o for o in r.options if o.correct]
    assert len(right) == 1
    assert right[0].word in words
    wrong = [o for o in r.options if not o.correct]
    assert len(wrong) == 3
    assert not {o.word for o in wrong} & words
    assert len({o.word for o in r.options}) == 4
    assert {o.distractor for o in wrong} <= {
        dx.SOUNDS_RIGHT,
        dx.SWAPPED_SOUNDS,
        dx.LETTER_MISSING,
        dx.LETTER_DOUBLED,
        dx.WRONG_VOWEL,
    }


@pytest.mark.parametrize("top", [3, 4, 5])
def test_spelled_right_keeps_to_words_of_so_many_sounds_and_one_wrong_tile_sounds_right(top: int) -> None:
    sounds = {t.word: t.sounds for t in spelling.words_to_recognise()}
    seen = 0
    for seed in range(60):
        r = spelling.spelled_right(random.Random(seed), 2, top)
        answer = next(o.word for o in r.options if o.correct)
        assert len(sounds[answer]) == top or (top == 5 and len(sounds[answer]) > 5)
        wrong = next(o for o in r.options if not o.correct)
        slips = spelling._misspellings(answer, [g.grapheme for g in sounds[answer]])  # pyright: ignore[reportPrivateUsage]
        fair = [w for w, why in slips if why == dx.SOUNDS_RIGHT and w not in spelling._known_words()]  # pyright: ignore[reportPrivateUsage]
        assert (wrong.distractor == dx.SOUNDS_RIGHT) == bool(fair)  # first whenever the word has one
        if fair:
            seen += 1
            assert "sounds right" in wrong.feedback
    assert seen > 10


def test_the_misspellings_name_their_slip() -> None:
    got = dict(spelling._misspellings("frog", ["f", "r", "o", "g"]))  # pyright: ignore[reportPrivateUsage]
    assert got["rfog"] == dx.SWAPPED_SOUNDS
    assert got["fog"] == dx.LETTER_MISSING
    assert got["frag"] == dx.WRONG_VOWEL
    assert got["frogg"] == dx.LETTER_DOUBLED
    assert "ffrog" not in got  # the first letter is not doubled
    assert "og" not in dict(spelling._misspellings("on", ["o", "n"]))  # pyright: ignore[reportPrivateUsage]


def test_spelling_is_credited_with_its_skill_and_the_twin_is_held_out() -> None:
    assert Mode.SPELL_WORD in rounds.PRACTICE
    assert rounds.TEMPLATES[Mode.SPELL_WORD].skills[0][0] == "literacy.spelling.build_words"
    assert Mode.SPELLED_RIGHT not in rounds.PRACTICE
    assert rounds.TEMPLATES[Mode.SPELLED_RIGHT].held_out
    assert rounds.TEMPLATES[Mode.SPELLED_RIGHT].skills[0][0] == "literacy.spelling.build_words"


def test_no_slip_of_any_word_in_the_pack_is_a_real_word_and_each_has_enough_wrong_spellings() -> None:
    pool = lexicon.words()
    known = {t.word for t in (*pool.everything, *pool.later)} | spelling.REAL_WORDS
    for t in pool.segmented:
        slips = {
            w
            for w, _ in spelling._misspellings(t.word, [g.grapheme for g in t.sounds])  # pyright: ignore[reportPrivateUsage]
            if w not in known
        }
        assert len(slips) >= 3, t.word  # a round of four needs three
        assert t.word not in slips


def test_a_slip_of_cat_that_is_a_word_is_never_offered() -> None:
    cat = next(t for t in lexicon.words().segmented if t.word == "cat")
    offered = {
        o.word for seed in range(200) for o in spelling.spelled_right(__import__("random").Random(seed), 4).options
    }
    assert not offered & {"act", "cot", "cut"}
    assert cat.word  # the word is in the pack


def test_the_prompt_never_prints_the_word() -> None:
    for seed in range(40):
        r = rounds.at_level(Mode.SPELL_WORD, 0, seed)
        word = r.say.removeprefix("Spell ").split(".")[0]
        assert word not in r.prompt


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.SPELLED_RIGHT, Mode.SPELL_WORD])):
        yield


def test_spelled_right_draws_another_word_when_one_has_too_few_wrong_spellings(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def wrong(rng: random.Random, answer: Thing, known: set[str]) -> list[tuple[str, str]]:
        asked.append(answer.word)
        return [] if len(asked) == 1 else [(f"{answer.word}x", "why"), (f"{answer.word}y", "why")]

    monkeypatch.setattr(spelling, "_wrong_spellings", wrong)
    body = spelling.spelled_right(random.Random(0), 3)

    assert len(asked) == 2
    assert body.hear == asked[-1]
    assert asked[-1] in {o.word for o in body.options}


def test_spelled_right_says_so_when_no_word_has_enough_wrong_spellings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(spelling, "_wrong_spellings", lambda *a: [])

    with pytest.raises(InvalidRound, match="wrong spellings"):
        spelling.spelled_right(random.Random(0), 3)
