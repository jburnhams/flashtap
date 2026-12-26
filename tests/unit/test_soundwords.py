"""Words chosen by sound: the spelling split into the inventory's correspondences, and what is kept from the service."""

import io
import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from flashtap import content, lexicon, snapshots, soundwords, wordsource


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


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "1")
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path))
    wordsource.forget()
    yield tmp_path
    monkeypatch.delenv("FLASHTAP_LIVE_WORDS")
    wordsource.forget()


class _Service(_Client):
    def lists(self) -> tuple[()]:
        return ()

    def word_list(self, name: str) -> Any:
        return SimpleNamespace(items=())


def _answer(monkeypatch: pytest.MonkeyPatch, *words: dict[str, Any]) -> None:
    body = json.dumps({"items": list(words), "next": None}).encode()
    monkeypatch.setattr(wordsource.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(body))


@pytest.mark.usefixtures("live")
def test_refreshed_sound_words_reach_the_sound_kinds_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wordsource, "drawn_by_etch", lambda: True)
    names = [{**_word("mop", "home"), "sounds": ["m", "ɒ", "p"]}, {**_word("rug", "home"), "sounds": ["ə"]}]
    _answer(monkeypatch, *names)
    client: Any = _Service()
    assert wordsource.refresh(client, lambda concept, tags: True)
    words = lexicon.words()
    (mop,) = words.sounding
    assert (mop.word, mop.age, mop.picture) == ("mop", 4.0, f"{snapshots.LIBRARY_PICTURE}1")
    assert mop in words.decodable
    assert mop in words.segmented
    assert mop not in words.all
    assert mop not in words.everything
    assert not wordsource.refresh(client, lambda concept, tags: True)  # nothing changed
    monkeypatch.setattr(wordsource.urllib.request, "urlopen", _down)
    assert not wordsource.refresh(client, lambda concept, tags: True)  # the ones held are kept
    assert list(wordsource.kept_sounds()) == ["mop", "rug"]


def _down(url: str, timeout: float) -> Any:
    raise OSError("down")


def test_no_sound_words_without_live_words_or_from_a_bad_file(monkeypatch: pytest.MonkeyPatch, live: Path) -> None:
    path = live / "wordlists" / "sound-words.json"
    path.parent.mkdir(parents=True)
    path.write_text("not json", encoding="utf-8")
    assert wordsource.kept_sounds() == {}
    monkeypatch.setenv("STRATA_TAXONOMY_URL", "file:///etc")
    with pytest.raises(OSError, match="not a web address"):
        wordsource._words_page("")  # pyright: ignore[reportPrivateUsage]
