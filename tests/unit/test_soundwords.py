"""Words chosen by sound: the spelling split into the inventory's correspondences, and what is kept from the service."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from strata_python.client import Unavailable
from strata_python.clients.taxonomy import ListItem, WordListEntry, WordPage, WordRecord

from flashtap import content, lexicon, snapshots, soundwords, wordsource
from flashtap.pictures import library


@pytest.mark.parametrize(
    ("word", "sounds", "graphemes"),
    [
        ("cat", "k a t", "c a t"),
        ("duck", "d ʌ k", "d u ck"),
        ("fox", "f ɒ k s", "f o x"),
        ("tree", "t r iː", "t r ee"),
        ("night", "n aɪ t", "n igh t"),
        ("ice", "aɪ s", None),  # a soft c: no correspondence says it
        ("zebra", "z e b r ə", None),
    ],
)
def test_a_word_is_split_into_the_inventorys_own_correspondences(word: str, sounds: str, graphemes: str | None) -> None:
    got = soundwords.align(word, sounds.split(), tuple(content.load().gpcs()))
    assert (None if got is None else " ".join(g.grapheme for g in got)) == graphemes


class _Concept:
    def __init__(self, ident: int, name: str) -> None:
        self.id, self.name = ident, name
        self.meaning = ""
        self.world: Any = None
        self.world_variants: dict[str, Any] = {}


class _Client:
    def understand(self, request: str, *, meaning: bool = True) -> Any:
        return SimpleNamespace(concept_id=None, how="none", tags="")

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
    assert got["mop"] == {"word": "mop", "sounds": "m ɒ p", "age": "4.0", "concept": "1", "tags": ""}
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
    def __init__(self, *words: dict[str, Any], down: bool = False) -> None:
        self._words = words
        self._down = down

    def lists(self) -> tuple[()]:
        return ()

    def word_list(self, name: str) -> Any:
        return SimpleNamespace(items=())

    def colours(self) -> tuple[()]:
        return ()

    def words(
        self,
        *,
        max_age: float | None = None,
        limit: int = 500,
        after: str = "0",
    ) -> WordPage:
        if self._down:
            raise Unavailable("down")
        hits = tuple(
            WordRecord(
                word=w["word"],
                sounds=tuple(w["sounds"]),
                lists=tuple(WordListEntry(list="", id="", fields=dict(x["fields"])) for x in w["lists"]),
            )
            for w in self._words
        )
        return WordPage(items=hits, next=None)


@pytest.mark.usefixtures("live")
def test_refreshed_sound_words_reach_the_sound_kinds_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wordsource, "drawn_by_etch", lambda: True)
    names = [{**_word("mop", "home"), "sounds": ["m", "ɒ", "p"]}, {**_word("rug", "home"), "sounds": ["ə"]}]
    client = _Service(*names)
    assert wordsource.refresh(client, lambda concept, tags: True)  # type: ignore[arg-type]
    words = lexicon.words()
    (mop,) = words.sounding
    assert (mop.word, mop.age, mop.picture) == ("mop", 4.0, f"{snapshots.LIBRARY_PICTURE}1")
    assert mop in words.decodable
    assert mop in words.segmented
    assert mop not in words.all
    assert mop not in words.everything
    # The browser is told the concept, or it asks for a bundled file that was never made.
    monkeypatch.setenv(library.ENV, "/etch")
    assert library.library().pictures[mop.picture].concept_id == 1
    assert not wordsource.refresh(client, lambda concept, tags: True)  # type: ignore[arg-type]  # nothing changed
    client._down = True
    assert not wordsource.refresh(client, lambda concept, tags: True)  # type: ignore[arg-type]  # the ones held are kept
    assert list(wordsource.kept_sounds()) == ["mop", "rug"]


@pytest.mark.usefixtures("live")
def test_a_sound_change_is_reported_when_the_picture_words_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    class Refused(_Service):
        def word_list(self, name: str) -> Any:
            fields = {"id": "narwhal", "word": "narwhal", "category": "animal", "tier": "1", "picture_ref": "whale"}
            return SimpleNamespace(items=(ListItem("narwhal", "narwhal", None, (), fields, None, None, ()),))

    def refuse() -> None:
        raise ValueError("unusable")

    monkeypatch.setattr(wordsource, "drawn_by_etch", lambda: True)
    monkeypatch.setattr(lexicon, "words", refuse)
    assert wordsource.refresh(Refused(_word("mop", "home")), lambda concept, tags: True)  # type: ignore[arg-type]
    assert not wordsource.kept()
    assert list(wordsource.kept_sounds()) == ["mop"]


def test_no_sound_words_without_live_words_or_from_a_bad_file(monkeypatch: pytest.MonkeyPatch, live: Path) -> None:
    path = live / "wordlists" / "sound-words.json"
    path.parent.mkdir(parents=True)
    path.write_text("not json", encoding="utf-8")
    assert wordsource.kept_sounds() == {}
    monkeypatch.delenv("FLASHTAP_LIVE_WORDS", raising=False)
    assert wordsource.enabled() is True
    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "0")
    assert wordsource.enabled() is False


@pytest.mark.parametrize(
    ("word", "sounds", "graphemes"),
    [
        ("cake", "k eɪ k", "c a_e k"),
        ("bike", "b aɪ k", "b i_e k"),
        ("home", "h əʊ m", "h o_e m"),
        ("snake", "s n eɪ k", "s n a_e k"),
        ("cube", "k j uː b", None),
        ("have", "h a v", None),
    ],
)
def test_a_split_digraph_is_the_vowel_then_the_consonant(word: str, sounds: str, graphemes: str | None) -> None:
    got = soundwords.align(word, sounds.split(), tuple(content.load().gpcs()))
    assert (None if got is None else " ".join(g.grapheme for g in got)) == graphemes


def test_a_word_is_drawn_from_the_concept_its_name_means(monkeypatch: pytest.MonkeyPatch) -> None:
    class Named(_Client):
        def understand(self, request: str, *, meaning: bool = True) -> Any:
            return SimpleNamespace(concept_id=9, how="name", tags="")

    monkeypatch.setattr(wordsource, "drawn_by_etch", lambda: True)
    page = {"items": [_word("zzcake", "food")]}
    got = wordsource.fetch_sounds(Named(), lambda concept, tags: True, lambda after: page)  # type: ignore[arg-type]
    assert got["zzcake"]["concept"] == "9"


@pytest.mark.usefixtures("live")
def test_split_digraph_words_are_kept_for_listening_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wordsource, "drawn_by_etch", lambda: True)
    cake = {"word": "cake", "sounds": "k eɪ k", "age": "3.0", "concept": "4"}
    client = _Service({**_word("mop", "home"), "sounds": ["m", "ɒ", "p"]})
    assert wordsource.refresh(client, lambda concept, tags: True)  # type: ignore[arg-type]
    path = Path(os.environ["FLASHTAP_HOME"]) / "wordlists" / "sound-words.json"
    path.write_text(json.dumps({"cake": cake}), encoding="utf-8")
    wordsource.forget()
    words = lexicon.words()
    assert [t.word for t in words.split] == ["cake"]
    assert "cake" not in [t.word for t in (*words.decodable, *words.segmented)]
