"""Words chosen by sound: the spelling split into the inventory's correspondences, and what is kept from the service."""

from typing import Any

import pytest

from flashtap import content, soundwords, wordsource


@pytest.mark.parametrize(
    ("word", "sounds", "graphemes"),
    [
        ("cat", "k a t", "c a t"),
        ("duck", "d ʌ k", "d u ck"),
        ("fox", "f ɒ k s", "f o x"),
        ("tree", "t r iː", "t r ee"),
        ("night", "n aɪ t", "n igh t"),
        ("cake", "k eɪ k", None),  # a split digraph: no correspondence spells it
        ("zebra", "z e b r ə", None),
    ],
)
def test_a_word_is_split_into_the_inventorys_own_correspondences(word: str, sounds: str, graphemes: str | None) -> None:
    got = soundwords.align(word, sounds.split(), tuple(content.load().gpcs()))
    assert (None if got is None else " ".join(g.grapheme for g in got)) == graphemes


class _Concept:
    def __init__(self, ident: int, name: str) -> None:
        self.id, self.name = ident, name


class _Client:
    def concepts(self) -> Any:
        names = ["mop", "big", "rug", "cat", "ice cream"]
        return type("Got", (), {"concepts": [_Concept(i, n) for i, n in enumerate(names, 1)]})()


def _word(word: str, group: str, age: str | None = "4") -> dict[str, Any]:
    return {"word": word, "sounds": ["m", "ɒ", "p"], "lists": [{"fields": {"group": group, "aoa_years": age}}]}


def test_only_clear_single_words_with_an_age_and_a_picture_are_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wordsource, "drawn_by_etch", lambda: True)
    pages = {
        "": {"items": [_word("mop", "home"), _word("big", "describing")], "next": "2"},
        "2": {"items": [_word("rug", "home", None), _word("ice cream", "food"), _word("cat", "animals")]},
    }
    got = wordsource.fetch_sounds(_Client(), lambda concept, tags: False, pages.__getitem__)  # type: ignore[arg-type]
    assert list(got) == ["cat"]  # a bundled picture; etch draws none of the others
    got = wordsource.fetch_sounds(_Client(), lambda concept, tags: True, pages.__getitem__)  # type: ignore[arg-type]
    assert got["mop"] == {"word": "mop", "sounds": "m ɒ p", "age": "4.0", "concept": "1"}
    assert sorted(got) == ["cat", "mop"]
