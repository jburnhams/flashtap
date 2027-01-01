"""The picture words read live: laid over the packaged ones, British, kept, and recorded on a round."""

import urllib.error
import urllib.request
from collections.abc import Collection, Iterator
from contextlib import nullcontext
from email.message import Message
from types import SimpleNamespace
from typing import Any

import pytest
from strata_python.client import Unavailable
from strata_python.clients.taxonomy import ListItem, ListSummary, TaxonomyClient, Understood, WordList

from flashtap import lexicon, rounds, served, wordsource
from flashtap.mechanics import Mode
from flashtap.pictures import library
from flashtap.snapshots import resolve_picture_id
from flashtap.templates import native_body
from tests import _synthetic as syn


def item(key: str, **fields: str) -> ListItem:
    return ListItem(key, fields.get("word", key), None, (), {"id": key, **fields}, None, None, ())


class Service(TaxonomyClient):
    """The service's two lists, without the service."""

    def __init__(self, *words: ListItem, down: bool = False) -> None:
        self.words, self.down = words, down

    def understand(
        self, request: str, *, among: Collection[int] | None = None, meaning: bool = True, limit: int = 5
    ) -> Understood:
        assert not meaning
        hit = NAMES.get(request)
        return Understood(request, hit[0], hit[1], hit[2]) if hit else Understood(request)

    def concepts(self) -> Any:
        return SimpleNamespace(concepts=())  # no concepts: no sound words are asked for

    def colours(self) -> tuple[()]:
        return ()

    def lists(self) -> tuple[ListSummary, ...]:
        if self.down:
            raise Unavailable("down")
        return (ListSummary("american-words", "pictures", 1, "1", {}),)

    def word_list(self, name: str) -> WordList:
        items = (item("lorry", word="truck", british="lorry"),) if name == "american-words" else self.words
        return WordList(name, "1", items, {}, {})


# what a request means: the concept, its tags, how it was read
NAMES = {
    "sofa thing": (7, "", "name"),
    "green sofa thing": (7, "green", "variant"),
    "toy sofa thing": (7, "", "variant"),
}


class Spelling(Service):
    """A service whose spelling list holds these rows."""

    def __init__(self, *rows: ListItem) -> None:
        super().__init__()
        self.rows = rows

    def lists(self) -> tuple[ListSummary, ...]:
        return (ListSummary("spelling-words", "learning", 1, "1", {}),)

    def word_list(self, name: str) -> WordList:
        return WordList(name, "1", self.rows if name == "spelling-words" else (), {}, {})


def test_the_spelling_list_is_read_live(live: None) -> None:
    from flashtap import voice
    from flashtap.templates.families.spelling_patterns import spelling_words

    first = spelling_words()[0]
    before = voice.fingerprint()
    changed = item(first.id, word=f"{first.word}s", sound=first.sound, spelling=first.spelling)
    new = item("unknown", word="rain", sound="/eɪ/", spelling="ai")
    service = Spelling(changed, new)

    assert wordsource.refresh(service)
    words = {w.id: w for w in spelling_words()}
    assert words[first.id].word == f"{first.word}s"
    assert "unknown" not in words  # an id the snapshot lacks has no pinned skill
    assert voice.fingerprint() != before  # so its clips are made
    assert not wordsource.refresh(service)


@pytest.mark.parametrize(
    "fields",
    [
        {"sound": "/x/"},  # no other spellings of it are known
        {"spelling": "("},
        {"word": "zzz"},  # the spelling is not in the word
        {"word": ""},
    ],
)
def test_a_live_spelling_row_no_round_can_be_made_of_is_not_used(live: None, fields: dict[str, str]) -> None:
    from flashtap.templates.families.spelling_patterns import spelling_words, wrong_spellings

    first = spelling_words()[0]
    row = {"word": first.word, "sound": first.sound, "spelling": first.spelling} | fields
    assert wordsource.refresh(Spelling(item(first.id, **row)))  # kept, so the overlay is what refuses it
    words = spelling_words()
    assert words[0] == first
    assert wrong_spellings(words[0]) == wrong_spellings(first)


@pytest.mark.parametrize(("sound", "spelling", "word_"), [("/ɔː/", "ar", "ward"), ("/ɜː/", "wor", "worst")])
def test_a_live_row_in_the_lists_own_spelling_is_used(live: None, sound: str, spelling: str, word_: str) -> None:
    from flashtap.templates.families.spelling_patterns import spelling_words

    first = spelling_words()[0]
    assert wordsource.refresh(Spelling(item(first.id, word=word_, sound=sound, spelling=spelling)))
    assert spelling_words()[0].word == word_


def test_a_spelling_change_is_reported_when_the_picture_words_are_refused(
    live: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flashtap.templates.families.spelling_patterns import spelling_words

    first = spelling_words()[0]
    changed = item(first.id, word=f"{first.word}s", sound=first.sound, spelling=first.spelling)

    class Both(Spelling):
        def word_list(self, name: str) -> WordList:
            if name == "spelling-words":
                return super().word_list(name)
            return WordList(name, "1", (item("narwhal", **{**WHALE, "word": "narwhal"}),), {}, {})

    def refuse() -> None:
        raise ValueError("unusable")

    monkeypatch.setattr(lexicon, "words", refuse)
    assert wordsource.refresh(Both(changed))
    assert not wordsource.kept()


WHALE = {"word": "whale", "category": "animal", "tier": "1", "picture_ref": "whale"}


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "1")
    wordsource.forget()
    yield
    monkeypatch.delenv("FLASHTAP_LIVE_WORDS")
    wordsource.forget()


def word(name: str) -> lexicon.Thing | None:
    return next((t for t in lexicon.words().all if t.word == name), None)


def test_off_when_disabled(monkeypatch: pytest.MonkeyPatch):
    assert not wordsource.refresh(Service(item("narwhal", **WHALE)))
    assert not wordsource.kept()
    monkeypatch.delenv("FLASHTAP_LIVE_WORDS", raising=False)
    assert wordsource.enabled() is True


@pytest.mark.usefixtures("live")
def test_new_words_are_laid_over_the_packaged_ones():
    before = len(lexicon.words().all)
    assert wordsource.refresh(Service(item("narwhal", **{**WHALE, "word": "narwhal"})))
    assert len(lexicon.words().all) == before + 1
    assert word("narwhal") is not None
    assert not wordsource.refresh(Service(item("narwhal", **{**WHALE, "word": "narwhal"})))
    assert not wordsource.refresh(Service(down=True))
    assert word("narwhal") is not None


@pytest.mark.usefixtures("live")
def test_american_words_are_shown_as_british_and_unplayable_rows_left_out():
    truck = {"word": "truck", "category": "vehicle", "tier": "1", "picture_ref": "delivery truck"}
    nothing = {**WHALE, "word": "zzz", "picture_ref": "no such picture"}
    assert wordsource.refresh(Service(item("truck", **truck), item("zzz", **nothing)))
    assert word("lorry") is not None
    assert word("truck") is None
    assert word("zzz") is None


@pytest.mark.usefixtures("live")
def test_a_served_round_is_recalled_after_the_words_change():
    with native_body.use_template_specs(syn.synthetic_legacy_mode_templates()):
        r = served.keep(rounds.generate(Mode.MATCHING, 4, seed=7))
        many = (item(f"new{i}", **{**WHALE, "word": f"beast{i}"}) for i in range(40))
        assert wordsource.refresh(Service(*many))
        assert served.recall(Mode.MATCHING, 4, 7, r.version, r.content) == r


@pytest.mark.usefixtures("live")
def test_a_round_at_a_step_is_recalled_too():
    with native_body.use_template_specs(syn.synthetic_legacy_mode_templates()):
        r = served.keep(rounds.at_level(Mode.MATCHING, 0, 7))
        many = (item(f"new{i}", **{**WHALE, "word": f"beast{i}"}) for i in range(40))
        assert wordsource.refresh(Service(*many))
        assert served.recall(Mode.MATCHING, r.choices, 7, r.version, r.content, r.level) == r


@pytest.mark.usefixtures("live")
def test_a_picture_only_the_library_has_is_asked_of_it(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FLASHTAP_ETCH_BROWSER_URL", "/etch/")
    sofa = {"word": "settee", "category": "home-item", "tier": "1", "picture_ref": "sofa thing"}
    service = Service(item("settee", **sofa))
    assert wordsource.refresh(service, has=lambda concept, _: concept == 7)
    thing = word("settee")
    assert thing is not None
    assert thing.picture == "noto:concept-7"
    assert library.library().pictures["noto:concept-7"].concept_id == 7


SOFA = {"word": "settee", "category": "home-item", "tier": "1", "picture_ref": "sofa thing"}


@pytest.fixture
def etch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLASHTAP_ETCH_BROWSER_URL", "/etch/")
    monkeypatch.delenv("FLASHTAP_PLAYER_URL", raising=False)


def never(concept: int, tags: str) -> bool:
    raise AssertionError(concept)


@pytest.mark.usefixtures("live", "etch")
def test_a_library_picture_needs_etch_in_the_browser_and_no_player(monkeypatch: pytest.MonkeyPatch):
    assert wordsource.refresh(Service(item("settee", **SOFA)), has=lambda _c, _t: True)
    monkeypatch.setenv("FLASHTAP_ETCH_BROWSER_URL", " ")
    wordsource.forget()
    assert word("settee") is None
    assert "noto:concept-7" not in library.library().pictures
    assert "concept" not in wordsource.fetch(Service(item("settee", **SOFA)), has=never)["settee"]
    monkeypatch.setenv("FLASHTAP_ETCH_BROWSER_URL", "/etch/")
    monkeypatch.setattr("flashtap.player.sync.is_configured", lambda: True)
    wordsource.forget()
    assert word("settee") is None
    assert "concept" not in wordsource.fetch(Service(item("settee", **SOFA)), has=never)["settee"]


@pytest.mark.usefixtures("live", "etch")
def test_only_a_picture_that_is_not_bundled_is_drawn_from_its_concept():
    pen = {**WHALE, "picture_ref": "whale (animal)", "concept": "9"}
    asked: list[int] = []
    rows = wordsource.fetch(Service(item("w", **pen)), has=lambda c, _t: asked.append(c) or True)
    assert "concept" not in rows["w"]
    assert asked == [library.pictures()[resolve_picture_id("whale (animal)")].concept_id]  # for what it shows, alone
    missing = Service(item("settee", **SOFA), item("x", **{**WHALE, "picture_ref": "unknown to anyone"}))
    assert all("concept" not in r for r in wordsource.fetch(missing, has=lambda _c, _t: False).values())


@pytest.mark.usefixtures("live", "etch")
def test_a_silent_etch_keeps_the_words_it_drew():
    assert wordsource.refresh(Service(item("settee", **SOFA)), has=lambda _c, _t: True)
    assert not wordsource.refresh(Service(item("settee", **SOFA)), has=lambda _c, _t: None)
    assert word("settee") is not None
    asked: list[int] = []

    def silent(concept: int, tags: str) -> None:
        asked.append(concept)

    two = Service(item("a", **SOFA), item("b", **SOFA))
    assert all("concept" not in r for r in wordsource.fetch(two, has=silent).values())
    assert asked == [7]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (nullcontext(SimpleNamespace(status=200, read=lambda: b"{}")), True),
        (urllib.error.HTTPError("u", 404, "no", Message(), None), False),
        (urllib.error.HTTPError("u", 500, "no", Message(), None), None),
        (TimeoutError(), None),
    ],
)
def test_what_etch_says(monkeypatch: pytest.MonkeyPatch, answer: object, expected: bool | None):
    def urlopen(url: str, timeout: float) -> object:
        assert url == "http://etch/api/v1/concepts/7/meta?look=child-vivid&fallback=noto"
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch/ ")
    assert wordsource._etch_has(7, "") is expected  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setenv("FLASHTAP_ETCH_URL", "")
    assert wordsource._etch_has(7, "") is False  # pyright: ignore[reportPrivateUsage]


@pytest.mark.usefixtures("live")
def test_a_list_the_app_cannot_use_leaves_the_words_it_had(monkeypatch: pytest.MonkeyPatch):
    def refuse() -> None:
        raise ValueError("unusable")

    narwhal = Service(item("narwhal", **{**WHALE, "word": "narwhal"}))
    with monkeypatch.context() as m:
        m.setattr(lexicon, "words", refuse)
        assert not wordsource.refresh(narwhal)
    assert not wordsource.kept()
    assert wordsource.refresh(narwhal)
    with monkeypatch.context() as m:
        m.setattr(lexicon, "words", refuse)
        assert not wordsource.refresh(Service(item("urchin", **{**WHALE, "word": "urchin"})))
    assert word("narwhal") is not None


@pytest.mark.usefixtures("live")
def test_a_kept_list_that_is_not_json_is_left_out():
    path = wordsource._path()  # pyright: ignore[reportPrivateUsage]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{", encoding="utf-8")
    wordsource.forget()
    assert wordsource.kept() == {}


@pytest.mark.usefixtures("live", "etch")
def test_a_variant_is_drawn_with_its_tags_and_stray_words_are_not_the_thing():
    asked: list[tuple[int, str]] = []

    def has(concept: int, tags: str) -> bool:
        asked.append((concept, tags))
        return True

    green = item("g", **{**SOFA, "word": "bench", "picture_ref": "green sofa thing"})
    toy = item("t", **{**SOFA, "word": "pouffe", "picture_ref": "toy sofa thing"})
    assert wordsource.refresh(Service(green, toy), has=has)
    assert asked == [(7, "green")]
    thing = word("bench")
    assert thing is not None
    assert thing.picture == "noto:concept-7-green"
    assert library.library().pictures["noto:concept-7-green"].tags == ["green"]
    assert "concept" not in wordsource.kept()["t"]


def test_etch_is_asked_about_each_tag(monkeypatch: pytest.MonkeyPatch):
    def urlopen(url: str, timeout: float) -> object:
        assert url == "http://etch/api/v1/concepts/7/meta?look=child-vivid&fallback=noto&tag=green&tag=sliced"
        return nullcontext(SimpleNamespace(status=200, read=lambda: b"not json"))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch")
    assert wordsource._etch_has(7, "green sliced") is True  # pyright: ignore[reportPrivateUsage]


def sourced(row: ListItem, **held: Any) -> ListItem:
    return ListItem(row.id, row.label, fields=row.fields, raw=held)


@pytest.mark.usefixtures("live")
def test_the_services_skills_place_a_spelling_word() -> None:
    from flashtap.templates.families.spelling_patterns import spelling_words

    first = spelling_words()[0]
    other = next(w for w in spelling_words() if w.skill != first.skill)
    prefix = "english.word_reading."
    row = item(first.id, word=first.word, sound=first.sound, spelling=first.spelling)
    new = item("unreviewed", word="sail", sound="/eɪ/", spelling="ai")

    def placed(**held: Any) -> str | None:
        wordsource.refresh(Spelling(sourced(row, **held), sourced(new, skills=[prefix + other.skill])))
        words = {w.id: w for w in spelling_words()}
        assert "unreviewed" not in words  # its homophones have not been reviewed
        return words[first.id].skill if first.id in words else None

    assert placed(skills=[prefix + other.skill]) == other.skill
    assert placed(skills=[prefix + "nothing"]) is None
    assert placed(skills=[], sources=[{"framework": "own"}]) is None  # cleared there
    assert placed() == first.skill  # the service holds nothing of it


@pytest.mark.parametrize("change", [{"skills": ["no.rounds"]}, {}], ids=["moved", "respelt"])
@pytest.mark.usefixtures("live")
def test_a_group_never_loses_a_spelling(change: dict[str, Any]) -> None:
    from flashtap.templates.families.spelling_patterns import spelling_words

    mine = [w for w in spelling_words() if (w.skill, w.spelling) == ("gpc_alt_ai", "eigh")]
    assert mine
    respelt = {} if change else {"word": "say", "spelling": "ay"}
    rows = [
        sourced(item(w.id, **{"word": w.word, "sound": w.sound, "spelling": w.spelling} | respelt), **change)
        for w in mine
    ]
    assert wordsource.refresh(Spelling(*rows))
    now = {w.id: w for w in spelling_words()}
    assert [now[w.id] for w in mine] == mine


@pytest.mark.usefixtures("live")
def test_a_word_no_round_can_ask_does_not_hold_a_spelling_and_a_word_put_back_is_counted_again() -> None:
    from flashtap.templates.families.spelling_patterns import SpellingPatternParams, spelling_words

    ai = [w for w in spelling_words() if w.skill == "gpc_alt_ai"]
    ee = [w for w in spelling_words() if (w.skill, w.spelling) == ("gpc_alt_ee", "ey")]
    moved = [w for w in ai if w.spelling == "ey"]
    assert ee
    assert moved

    def row(w: Any, **change: Any) -> ListItem:
        return sourced(item(w.id, word=w.word, sound=w.sound, spelling=w.spelling), **change)

    assert wordsource.refresh(
        Spelling(
            *[row(w, skills=["gpc_alt_ee"]) for w in moved],
            *[row(w, skills=["no.rounds"]) for w in ee],
            *[row(w, skills=["no.rounds"]) for w in ai if w.word == "eight"],
        )
    )
    for group, spelling in (("gpc_alt_ee", "ey"), ("gpc_alt_ai", "ey"), ("gpc_alt_ai", "eigh")):
        SpellingPatternParams(group=group, spellings=(spelling,))


@pytest.mark.usefixtures("live")
def test_a_spelling_only_sound_reading_asks_keeps_its_words() -> None:
    from flashtap.templates.families.sound_reading import SoundReadingParams
    from flashtap.templates.families.spelling_patterns import spelling_words

    wor = [w for w in spelling_words() if (w.skill, w.spelling) == ("gpc_alt_er", "wor")]
    assert wor
    rows = [sourced(item(w.id, word=w.word, sound=w.sound, spelling=w.spelling), skills=["no.rounds"]) for w in wor]
    assert wordsource.refresh(Spelling(*rows))
    SoundReadingParams(group="gpc_alt_er", variant="hear_word", spellings=("wor",))


@pytest.mark.usefixtures("live")
def test_phonics_of_the_wrong_shape_alone_leave_the_pinned_provenance() -> None:
    from flashtap import snapshots

    pinned = next(w for w in snapshots.load_picture_words() if w.id == "cat")
    row = item("cat", **{**WHALE, "word": "cat", "picture_ref": pinned.picture_ref})  # a row the loader takes
    assert wordsource.refresh(Service(sourced(row, phonics={"segments": [1]})))
    assert "provenance" not in wordsource.kept()["cat"]
    got = next(w for w in snapshots.load_picture_words() if w.id == "cat")
    assert (got.segments, got.sources, got.skills) == (pinned.segments, pinned.sources, pinned.skills)


@pytest.mark.usefixtures("live")
def test_a_new_picture_word_has_the_services_sources_and_all_its_sounds_or_none() -> None:
    from flashtap import snapshots

    def phonics(*segments: str) -> dict[str, Any]:
        return {"segments": list(segments), "onset": segments[0], "decodable": False}

    narwhal = item("narwhal", **{**WHALE, "word": "narwhal"})
    part = sourced(narwhal, sources=[{"framework": "own"}], skills=["a.b"], phonics=phonics("zzz", "l"))
    assert wordsource.refresh(Service(part))
    got = next(w for w in snapshots.load_picture_words() if w.id == "narwhal")
    assert (got.sources, got.skills, got.segments) == (({"framework": "own"},), ("a.b",), ("zzz", "l"))
    part_read = word("narwhal")
    assert part_read is not None
    assert not part_read.sounds
    assert part_read.onset is None  # "l" resolves, and is not what the word starts with
    assert wordsource.refresh(Service(sourced(narwhal, phonics=phonics("m", "a:æ", "t"))))
    all_read = word("narwhal")
    assert all_read is not None
    assert len(all_read.sounds) == 3


@pytest.mark.usefixtures("live")
def test_a_word_with_its_first_sound_alone_keeps_it() -> None:
    """98 picture words have an onset and no segments; without theirs they left every round about first sounds."""
    row = sourced(item("narwhal", **{**WHALE, "word": "narwhal"}), phonics={"onset": "n", "decodable": False})
    assert wordsource.refresh(Service(row))
    narwhal = word("narwhal")
    assert narwhal is not None
    assert narwhal.onsets == {"n"}
    assert not narwhal.sounds


@pytest.mark.parametrize("phonics", [{"segments": None}, {"segments": [1]}, {"segments": [], "onset": 2}, "sh"])
@pytest.mark.usefixtures("live")
def test_phonics_of_another_shape_are_not_kept(phonics: object) -> None:
    row = sourced(item("narwhal", **{**WHALE, "word": "narwhal"}), skills=["a.b"], phonics=phonics)
    assert wordsource.refresh(Service(row))
    assert word("narwhal") is not None
    assert '"phonics": {}' in wordsource.kept()["narwhal"]["provenance"]


@pytest.mark.usefixtures("live")
def test_american_sounds_are_not_given_to_the_british_word() -> None:
    truck = {"word": "truck", "category": "vehicle", "tier": "1", "picture_ref": "delivery truck"}
    row = sourced(item("truck", **truck), phonics={"segments": ["t", "r", "u", "ck"]}, skills=["a.b"])
    assert wordsource.refresh(Service(row))
    assert "segments" not in wordsource.kept()["truck"]["provenance"]
    lorry = word("lorry")
    assert lorry is not None
    assert not lorry.sounds
