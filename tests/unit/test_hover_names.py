"""Every tile says its name as a mouse comes over it, unless the name answers the question (the owner, 2027-01-01:
"should be exception not to have it")."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from flashtap.templates.quiet import Tile, names_said, tiles_of

DUCK, FISH = Tile("duck", "noto:duck", False), Tile("fish", "noto:fish", False)
THREE, FOUR = Tile("3", "3", False), Tile("4", "4", False)


def on(said: str, *tiles: Tile, skill: str = "maths.counting.objects", quiet: bool = False, authored: bool = False):
    return names_said(quiet=quiet, authored=authored, skill=skill, said=said, answers=tiles[:1], tiles=tiles)


def test_names_are_said_unless_there_is_a_reason_not_to():
    assert on("How many ducks are there?", THREE, FOUR)
    assert on("Which does not start the same?", DUCK, FISH, skill="literacy.phonological.alliteration")
    assert on("Put 3 ducks in the basket.", DUCK, DUCK)  # every tile is one
    assert on("Are they the same or different?", Tile("same", "=", False), Tile("different", "≠", False))
    assert on("Which two make 4?", Tile("2 and 2", "2 + 2", False), Tile("3 and 2", "3 + 2", False))
    assert on("How many sounds in rain?", THREE, FOUR, skill="literacy.phonemic.segment_oral")
    assert on("Which day is missing?", Tile("Friday", "Friday", False), skill="maths.time.day_before_after")


@pytest.mark.parametrize(
    ("said", "tiles", "skill"),
    [
        ("Find the ducks.", (DUCK, FISH), "language.vocabulary.receptive"),  # the name is the answer
        (
            "Find the yellow circle.",
            (
                Tile("yellow circle", "a:a", False),
                Tile("yellow square", "a:b", False),
                Tile("red circle", "a:c", False),
            ),
            "maths.geometry.name_2d",
        ),
        ("Find the ox.", (Tile("ox", "noto:ox", False), FISH), "language.vocabulary.receptive"),  # however short
        ("Find 3.", (THREE, FOUR), "maths.numerals.recognise"),  # so is the numeral
        ("Which word is this?", (Tile("cat", "cat", False),), "literacy.reading.words"),  # reading it is the question
        ("Which has more?", (Tile("3 ducks", "noto:duck noto:duck noto:duck", False),), "maths.comparison.more"),
        ("Which is longest?", (Tile("a ribbon 5 cubes long", "len5", True),), "maths.measures.order_by_size"),
        ("What is this?", (Tile("", "noto:duck", False),), "maths.counting.objects"),
    ],
)
def test_a_name_that_answers_is_not_said(said: str, tiles: tuple[Tile, ...], skill: str):
    assert not on(said, *tiles, skill=skill)


def test_a_step_can_turn_it_on_but_spellings_of_one_another_stay_quiet():
    assert on("Find the duck.", DUCK, authored=True)
    assert not on("Find the duck.", DUCK, authored=True, quiet=True)


def test_a_tile_with_no_picture_prints_its_words_so_it_is_read_not_heard():
    tiles = tiles_of([SimpleNamespace(id=w, word=w, picture=None) for w in ("snow", "cow")], {})
    assert not on("Which word is this?", *tiles, skill="literacy.phonics.decode")


def test_the_rule_knows_a_skill_by_its_name_in_the_research_too():
    """A template's skill is `english.word_reading...`, a built-in kind's `literacy...` (a review heard every word)."""
    words = tiles_of([SimpleNamespace(id=w, word=w, picture=None) for w in ("lamp", "stamp")], {})
    skill = "english.word_reading.decode_clusters"
    assert not on("Which word goes with the picture?", *words, skill=skill)
    assert on("How many sounds in rain?", THREE, FOUR, skill="english.word_reading.segment_oral")
    assert not on("Find 3.", THREE, FOUR, skill="maths.number.numerals.read_write")
    # A template's picture is a bare name, and a picture is not read: its name helps.
    drawn = [SimpleNamespace(id=w, word=w, picture=p) for w, p in (("lamp", "concept-7"), ("sleep", "sleeping-face"))]
    assert on("Read the word, then tap its picture.", *tiles_of(drawn, {}), skill=skill)
