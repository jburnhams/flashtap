"""No wrong tile's picture also shows the answer: "dig" is drawn as a dog digging."""

import http.client
import json
import random
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import nullcontext
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

import pytest
from strata_python.templates import BuiltOption, BuiltPiece, BuiltPlace, BuiltRound, Step, VerificationContext, Wording

from flashtap import lexicon, pictured, wordsource
from flashtap.pictures import library
from flashtap.templates.registry import default_registry


@pytest.fixture
def words(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Two sound words strata-etch draws: "dig", and "mud", which it records a pig in."""
    rows = {
        "dig": {"word": "dig", "sounds": "d \u026a \u0261", "age": "4", "concept": "1", "tags": "", "drawing": "aa"},
        "mud": {"word": "mud", "sounds": "m ʌ d", "age": "4", "concept": "2", "tags": "", "things": '["pig"]'},
        "lad": {"word": "lad", "sounds": "l a d", "age": "4", "concept": "3", "tags": "", "drawing": "bb"},
        "kid": {"word": "kid", "sounds": "k ɪ d", "age": "4", "concept": "3", "tags": "", "drawing": "bb"},
    }
    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "1")
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path))
    (tmp_path / "wordlists").mkdir()
    (tmp_path / "wordlists" / "sound-words.json").write_text(json.dumps(rows), encoding="utf-8")
    wordsource.forget()
    yield tmp_path
    monkeypatch.delenv("FLASHTAP_LIVE_WORDS")
    wordsource.forget()


@pytest.mark.usefixtures("words")
def test_what_a_picture_shows_is_read_by_hand_from_etch_and_from_a_shared_drawing() -> None:
    assert pictured.between("dog", "dig")
    assert pictured.between("dig", "dog")
    assert pictured.between("lamp", "light")
    assert pictured.between("pig", "mud")
    assert pictured.between("lad", "kid")
    assert not pictured.between("dig", "dig")
    assert not pictured.between("dog", "mud")
    dig, dog = ({t.word: t for t in lexicon.words().decodable}[w] for w in ("dig", "dog"))
    assert dig.confusable(dog)
    assert dog.confusable(dig)


@pytest.mark.usefixtures("words")
def test_sound_talk_never_lays_a_digging_dog_beside_the_dog() -> None:
    gen = default_registry().get("flashtap.phonics_blend", 1)
    params = gen.ParamsModel.model_validate({"variant": "sound_talk"})
    step = Step(choices=4, label="x", scaffolding="stretch")
    seen: set[str] = set()
    for seed in range(600):
        r = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
        tiles = {o.word for o in r.options}
        answer = next(o.word for o in r.options if o.correct)
        seen |= tiles
        assert not any(pictured.between(answer, t) for t in tiles), (seed, tiles)
    assert {"dig", "dog"} <= seen  # both still come up, apart


def _round(*options: BuiltOption, **more: object) -> BuiltRound:
    return BuiltRound(prompt="?", say="?", options=options, **more)  # type: ignore[arg-type]


def test_a_clash_needs_a_picture_and_the_right_answer() -> None:
    dog = BuiltOption("a", word="dog", correct=True, picture="noto:dog")
    dig, read = BuiltOption("b", word="dig", picture="picture:dig"), BuiltOption("b", word="dig")
    hat = BuiltOption("c", word="hat", correct=True, picture="noto:hat")
    assert pictured.clash(_round(dog, dig)) == ("dog", "dig")
    assert pictured.clash(_round(hat, dig, BuiltOption("d", word="dog"))) is None  # two wrong tiles may look alike
    assert pictured.clash(_round(dog, read)) is None  # a tile that reads "dig" is not what the dog's picture shows
    said = (BuiltOption("a", word="dog", correct=True), read)
    assert pictured.clash(_round(*said, pictures=("noto:dog",))) is None
    assert pictured.clash(_round(*said)) is None
    wanted = (BuiltOption("a", word="dig", correct=True), BuiltOption("b", word="dog"))  # the other way round it is
    assert pictured.clash(_round(*wanted, pictures=("picture:dig",))) == ("dig", "dog")
    assert pictured.clash(_round(*wanted, pictures=("noto:cat",))) is None  # a picture of neither
    pieces = (BuiltPiece("p", word="dog"), BuiltPiece("q", word="hat"))
    places = (BuiltPlace("x", word="dig", picture="noto:dig", takes=("q",)),)
    assert pictured.clash(_round(pieces=pieces, places=places)) == ("dig", "dog")


def test_a_picture_a_template_gives_is_what_is_checked() -> None:
    cat = BuiltOption("a", word="cat", picture="noto:dog")
    dog = BuiltOption("b", word="dog", correct=True, picture="noto:dog")
    assert pictured.clash(_round(cat, dog)) == ("dog", "cat")
    sun = (
        BuiltOption("a", word="day", picture="noto:sun"),
        BuiltOption("b", word="hot", correct=True, picture="noto:sun"),
    )
    assert pictured.clash(_round(*sun), ["day"]) == ("hot", "day")  # the same picture twice, the word of neither

    gen = default_registry().get("flashtap.phonics_blend", 1)
    params = gen.ParamsModel.model_validate({"variant": "sound_talk", "pictures": {"cat": "noto:dog"}})
    step = Step(choices=4, label="x", scaffolding="stretch")
    given = 0
    for seed in range(300):
        r = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
        drawn = {o.word: o.picture for o in r.options}
        given += drawn.get("cat") == "dog"
        answer = next(o for o in r.options if o.correct)
        assert not {"cat", "dog"} <= set(drawn) or answer.word not in {"cat", "dog"}, seed
    assert given


def test_a_question_whose_own_tiles_clash_is_refused() -> None:
    gen = default_registry().get("flashtap.authored_choice", 1)
    params = gen.ParamsModel.model_validate(
        {
            "question": "Which one barks?",
            "answer": "dog",
            "others": ["dig", "hat"],
            "pictures": {"dog": "noto:dog", "dig": "noto:dog", "hat": "noto:hat"},
        }
    )
    with pytest.raises(ValueError, match="'dog' and 'dig' show the same thing"):
        gen.generate(
            VerificationContext(),
            params,
            gen.DataModel(),
            Wording(),
            Step(choices=3, label="x", scaffolding="stretch"),
            random.Random(1),
        )


def test_what_etch_records_is_kept_with_the_word(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = [
        b'{"svg_sha256": "0123456789abcdef0", "shows": {"things": ["Pig", "mud"]}}',
        b'{"svg_sha256": "", "shows": null}',
        b"[]",
    ]
    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch")
    for i, body in enumerate(answers):
        said = nullcontext(SimpleNamespace(status=200, read=lambda body=body: body))
        monkeypatch.setattr(urllib.request, "urlopen", lambda *_a, said=said, **_k: said)
        assert wordsource._etch_has(i, "") is True  # pyright: ignore[reportPrivateUsage]
    kept = [wordsource._with_shown({}, i, "", {}) for i in range(3)]  # pyright: ignore[reportPrivateUsage]
    assert kept == [{"things": '["mud", "pig"]', "drawing": "0123456789abcdef"}, {}, {}]
    before = {"concept": "99", "things": '["pig"]'}  # strata-etch did not answer: what was known stands
    assert wordsource._with_shown({}, 99, "", before) == {"things": '["pig"]'}  # pyright: ignore[reportPrivateUsage]
    assert wordsource._with_shown({}, 98, "", before) == {}  # pyright: ignore[reportPrivateUsage]


def test_a_picture_given_in_its_place_does_not_show_what_the_words_own_did() -> None:
    dog = BuiltOption("a", word="dog", correct=True, picture="noto:dog")
    assert pictured.clash(_round(dog, BuiltOption("b", word="dig", picture="noto:top-hat")), ["dog", "dig"]) is None
    own = BuiltOption("b", word="dig", picture="picture:dig")  # the word's own, given by name
    assert pictured.clash(_round(dog, own), ["dog", "dig"]) == ("dog", "dig")
    bare = BuiltOption("b", word="dig", picture="dig")  # as `picture_or_none` leaves it for a round
    assert pictured.clash(_round(dog, bare), ["dog", "dig"]) == ("dog", "dig")


def test_rows_of_both_lists_count_and_one_with_no_word_is_passed_over(words: Path) -> None:
    rows = {"x": {"id": "x"}, "mud": {"id": "mud", "word": "mud"}}
    (words / "wordlists" / "picture-words.json").write_text(json.dumps(rows), encoding="utf-8")
    wordsource.kept.cache_clear()
    pictured._recorded.cache_clear()  # pyright: ignore[reportPrivateUsage]
    assert pictured.between("pig", "mud")


def test_a_bundled_picture_keeps_what_etch_says_it_shows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLASHTAP_ETCH_BROWSER_URL", "/etch/")
    monkeypatch.delenv("FLASHTAP_PLAYER_URL", raising=False)
    held = library.pictures()["noto:dog"]
    key = (held.concept_id, " ".join(held.tags))
    monkeypatch.setattr(wordsource, "_shown", {key: {"things": '["puppy"]'}})
    rows: wordsource.Rows = {"dog": {"word": "dog"}, "fox": {"word": "fox"}}
    was = {"fox": {"things": '["tail"]', "drawing": "aa"}}
    asked: list[int] = []

    def has(concept: int, _tags: str) -> bool | None:
        asked.append(concept)
        return True if concept == held.concept_id else None

    wordsource._with_bundled(rows, {"dog": "dog", "fox": "fox"}, was, has)  # pyright: ignore[reportPrivateUsage]
    assert rows == {"dog": {"word": "dog", "things": '["puppy"]'}, "fox": {"word": "fox"} | was["fox"]}
    assert len(asked) == 2


def test_an_answer_cut_short_is_one_strata_etch_did_not_give(monkeypatch: pytest.MonkeyPatch) -> None:
    def cut() -> bytes:
        raise http.client.IncompleteRead(b"{")

    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *_a, **_k: nullcontext(SimpleNamespace(status=200, read=cut)))
    assert wordsource._etch_has(97, "") is None  # pyright: ignore[reportPrivateUsage]


def test_a_drawing_strata_etch_withdrew_shows_nothing_more(monkeypatch: pytest.MonkeyPatch) -> None:
    def gone(*_a: object, **_k: object) -> None:
        raise urllib.error.HTTPError("http://etch", 404, "gone", Message(), None)

    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch")
    monkeypatch.setattr(wordsource, "_shown", {(96, ""): {"things": '["pig"]'}})
    monkeypatch.setattr(urllib.request, "urlopen", gone)
    before = {"concept": "96", "things": '["pig"]', "drawing": "aa"}
    assert wordsource._etch_has(96, "") is False  # pyright: ignore[reportPrivateUsage]
    assert wordsource._with_shown({}, 96, "", before) == {}  # pyright: ignore[reportPrivateUsage]
