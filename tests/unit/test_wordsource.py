"""The picture words read live: laid over the packaged ones, British, kept, and recorded on a round."""

from collections.abc import Iterator

import pytest
from strata_python.client import Unavailable
from strata_python.clients.taxonomy import Concept, ConceptBook, ListItem, ListSummary, TaxonomyClient, WordList

from flashtap import lexicon, rounds, served, wordsource
from flashtap.mechanics import Mode
from flashtap.pictures import library
from flashtap.templates import native_body
from tests import _synthetic as syn


def item(key: str, **fields: str) -> ListItem:
    return ListItem(key, fields.get("word", key), None, (), {"id": key, **fields}, None, None, ())


class Service(TaxonomyClient):
    """The service's two lists, without the service."""

    def __init__(self, *words: ListItem, down: bool = False) -> None:
        self.words, self.down = words, down

    def concepts(self) -> ConceptBook:
        return ConceptBook(1, (Concept.from_json({"id": 7, "name": "sofa thing"}),))

    def lists(self) -> tuple[ListSummary, ...]:
        if self.down:
            raise Unavailable("down")
        return (ListSummary("american-words", "pictures", 1, "1", {}),)

    def word_list(self, name: str) -> WordList:
        items = (item("lorry", word="truck", british="lorry"),) if name == "american-words" else self.words
        return WordList(name, "1", items, {}, {})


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


def test_off_by_default():
    assert not wordsource.refresh(Service(item("narwhal", **WHALE)))
    assert not wordsource.kept()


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
    assert wordsource.refresh(service, has=lambda concept: concept == 7)
    thing = word("settee")
    assert thing is not None
    assert thing.picture == "noto:concept-7"
    assert library.library().pictures["noto:concept-7"].concept_id == 7
