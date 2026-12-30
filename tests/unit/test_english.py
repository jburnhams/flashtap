"""The article and plural a line names a picture with."""

import pytest

from flashtap import lexicon
from flashtap.english import plural_of, with_article


@pytest.mark.parametrize(
    ("word", "article", "said"),
    [
        ("cat", "", "a cat"),
        ("owl", "", "an owl"),
        ("unicorn", "", "a unicorn"),
        ("hour", "", "an hour"),
        ("grapes", "some", "some grapes"),
        ("weather", "some", "weather"),
        ("thread", "some", "thread"),
        ("elephant", "an", "an elephant"),
    ],
)
def test_the_article(word: str, article: str, said: str) -> None:
    assert with_article(word, article) == said


@pytest.mark.parametrize(
    ("word", "many"), [("teddy", "teddies"), ("key", "keys"), ("box", "boxes"), ("cat", "cats"), ("dish", "dishes")]
)
def test_the_plural(word: str, many: str) -> None:
    assert plural_of(word) == many


def test_no_picture_word_is_called_some_of_a_thing_that_is_not_many() -> None:
    words = lexicon.words()
    assert not [
        t.a for t in (*words.all, *words.sounding, *words.split) if t.a.startswith("some ") and t.word[-1] != "s"
    ]
