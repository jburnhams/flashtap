"""Letters and Sounds Phase 4 (0.69.0, kinds/phase4.py): words with two consonants together and words of two syllables."""

import random

import pytest

from flashtap import distractors as dx
from flashtap import lexicon, rounds
from flashtap.content.model import GPC
from flashtap.lexicon import Thing
from flashtap.mechanics import Mode
from flashtap.templates.domains import phase4


def _words(things: tuple[Thing, ...]) -> set[str]:
    return {t.word for t in things}


def test_a_cluster_is_two_single_consonants_at_an_end_of_a_one_syllable_word() -> None:
    start = _words(phase4.clusters(phase4.AT_START))
    both = _words(phase4.clusters(phase4.AT_START_OR_END))
    assert {"frog", "drum", "crab", "clock", "snail", "star", "tree"} <= start
    assert not start & {"nest", "tent", "milk"}  # a cluster at the end opens at the second step
    assert {"nest", "tent", "milk"} <= both
    assert not both & {"chips", "chicken", "basket", "cat", "ship"}  # a plural s, a long word, none, a digraph


def test_long_words_have_two_vowel_sounds_and_a_dot_between_the_syllables() -> None:
    parts = {t.word: phase4.apart(t) for t in phase4.long_words()}
    assert parts == {
        "chicken": "chick·en",
        "rocket": "rock·et",
        "basket": "bas·ket",
        "laptop": "lap·top",
        "sunset": "sun·set",
        "trumpet": "trum·pet",
        # a cluster in the middle (0.71.0): between two consonants, before the last two when they open a word, else
        # before the last (a compound's second word)
        "cactus": "cac·tus",
        "lobster": "lob·ster",
        "hamster": "ham·ster",
        "chipmunk": "chip·munk",
        "tractor": "trac·tor",
        # words that end in er (0.76.0): a double letter is shared between the syllables
        "butter": "but·ter",
        "hammer": "ham·mer",
        "ladder": "lad·der",
        "scooter": "scoot·er",
        "feather": "feath·er",
        "mother": "moth·er",
        "father": "fath·er",
        "brother": "broth·er",
        "weather": "weath·er",
        "handbag": "hand·bag",
        "printer": "prin·ter",
        "ticket": "tick·et",
    }


@pytest.mark.parametrize("seed", range(30))
def test_read_a_cluster_word_offers_the_word_less_a_letter(seed: int) -> None:
    r = rounds.at_level(Mode.READ_CLUSTER, 3, seed)
    assert r.show in _words(phase4.clusters(phase4.AT_START_OR_END))
    right = next(o for o in r.options if o.correct)
    assert right.word == r.show
    for o in r.options:
        if o.distractor == dx.DROPPED_SOUND:
            assert o.word in {r.show[:i] + r.show[i + 1 :] for i in range(len(r.show))}


def test_tent_is_offered_with_ten_beside_it() -> None:
    seen = {
        o.word
        for seed in range(80)
        for r in [rounds.at_level(Mode.READ_CLUSTER, 2, seed)]
        if r.show == "tent"
        for o in r.options
        if o.distractor == dx.DROPPED_SOUND
    }
    assert seen == {"ten"}


@pytest.mark.parametrize("seed", range(30))
def test_the_first_step_keeps_the_cluster_at_the_start(seed: int) -> None:
    for mode in (Mode.READ_CLUSTER, Mode.COUNT_CLUSTER_SOUNDS):
        r = rounds.at_level(mode, 0, seed)
        word = r.show if mode is Mode.READ_CLUSTER else r.hear
        assert word in _words(phase4.clusters(phase4.AT_START))


@pytest.mark.parametrize("seed", range(30))
def test_counting_offers_the_cluster_as_one_sound(seed: int) -> None:
    r = rounds.at_level(Mode.COUNT_CLUSTER_SOUNDS, 3, seed)
    word = next(t for t in phase4.clusters(phase4.AT_START_OR_END) if t.word == r.hear)
    n = len(word.sounds)
    assert r.answer == f"n{n}"
    one = [o for o in r.options if o.distractor == dx.CLUSTER_AS_ONE]
    assert [o.word for o in one] == [str(n - 1)]


@pytest.mark.parametrize("seed", range(30))
def test_sounds_to_picture_has_one_picture_with_that_many_sounds(seed: int) -> None:
    r = rounds.at_level(Mode.CLUSTER_SOUNDS_PICTURE, 2, seed)
    n = int(r.show)
    by_id = {t.id: t for t in phase4.clusters(phase4.AT_START_OR_END)}
    assert len(by_id[r.answer].sounds) == n
    wrong = [o for o in r.options if not o.correct]
    assert wrong
    assert r.read_aloud
    # every wrong picture is a word with another number of sounds
    lookup = {t.id: t for t in phase4._segmented()}  # pyright: ignore[reportPrivateUsage]
    assert all(len(lookup[o.id].sounds) != n for o in wrong)


@pytest.mark.parametrize("seed", range(30))
def test_read_a_long_word_shows_the_syllables_apart_until_the_third_step(seed: int) -> None:
    apart = rounds.at_level(Mode.READ_LONG_WORD, 0, seed)
    plain = rounds.at_level(Mode.READ_LONG_WORD, 2, seed)
    assert "·" in apart.show
    assert "·" not in plain.show
    assert apart.show.replace("·", "") in _words(phase4.long_words())
    assert next(o for o in plain.options if o.correct).word == plain.show


@pytest.mark.parametrize("seed", range(10))
def test_the_transfer_kinds_show_a_picture_and_the_written_words(seed: int) -> None:
    for mode, pool in (
        (Mode.CLUSTER_WORD_FOR_PICTURE, _words(phase4.clusters(phase4.AT_START_OR_END))),
        (Mode.LONG_WORD_FOR_PICTURE, _words(phase4.long_words())),
    ):
        r = rounds.at_level(mode, 2, seed)
        right = next(o for o in r.options if o.correct)
        assert right.word in pool
        assert r.show == right.picture or r.show.startswith("noto:")
        assert not rounds.TEMPLATES[mode].levels[0].heard


def test_the_words_beside_a_cluster_word_are_spelt_like_it() -> None:
    pool = {t.word for t in phase4.clusters(phase4.AT_START)}
    for seed in range(60):
        body = phase4.cluster_word_for_picture(random.Random(seed), 3, phase4.AT_START)
        right = next(o.word for o in body.options if o.correct)
        assert right in pool
        assert {o.distractor for o in body.options if not o.correct} == {dx.SPELT_ALIKE}


def test_the_new_kinds_are_credited_with_their_skills_and_the_transfer_kinds_are_held_out() -> None:
    skill = {
        Mode.READ_CLUSTER: "literacy.decoding.clusters",
        Mode.COUNT_CLUSTER_SOUNDS: "literacy.phonemic.segment_clusters_oral",
        Mode.READ_LONG_WORD: "literacy.decoding.polysyllabic",
    }
    twin = {
        Mode.CLUSTER_WORD_FOR_PICTURE: "literacy.decoding.clusters",
        Mode.CLUSTER_SOUNDS_PICTURE: "literacy.phonemic.segment_clusters_oral",
        Mode.LONG_WORD_FOR_PICTURE: "literacy.decoding.polysyllabic",
    }
    for mode, primary in skill.items():
        assert mode in rounds.PRACTICE
        assert rounds.TEMPLATES[mode].skills[0][0] == primary
    for mode, primary in twin.items():
        assert mode not in rounds.PRACTICE
        assert rounds.TEMPLATES[mode].held_out
        assert rounds.TEMPLATES[mode].skills[0][0] == primary


def test_a_later_word_may_give_segments_and_stays_out_of_every_other_kind() -> None:
    from flashtap import lexicon

    words = lexicon.words()
    assert "frog" in _words(words.segmented)
    assert "frog" not in _words(words.decodable)  # level 1: only the kinds that ask for a level may draw it
    assert next(t for t in words.later if t.word == "frog").onset is not None


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.CLUSTER_SOUNDS_PICTURE,
                Mode.CLUSTER_WORD_FOR_PICTURE,
                Mode.COUNT_CLUSTER_SOUNDS,
                Mode.LONG_WORD_FOR_PICTURE,
                Mode.READ_CLUSTER,
                Mode.READ_LONG_WORD,
            ]
        )
    ):
        yield


def test_a_word_with_a_cluster_at_each_end_waits_for_the_later_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    def gpc(letter: str) -> GPC:
        return GPC(grapheme=letter, phoneme=letter, example=letter)

    def word(w: str) -> lexicon.Thing:
        return lexicon.Thing(
            id=w, picture=w, word=w, category="things", article="a", onset=gpc(w[0]), sounds=tuple(map(gpc, w))
        )

    monkeypatch.setattr(phase4, "_segmented", lambda: (word("frog"), word("stamp"), word("nest"), word("cat")))
    phase4.clusters.cache_clear()
    try:
        assert [t.word for t in phase4.clusters(phase4.AT_START)] == ["frog"]
        assert [t.word for t in phase4.clusters(phase4.AT_START_OR_END)] == ["frog", "stamp", "nest"]
        # The wrong words are read as well, so the first step keeps those with a cluster at the end out of them too.
        for seed in range(20):
            first = phase4.cluster_word_for_picture(random.Random(seed), 3, phase4.AT_START)
            assert {o.word for o in first.options} == {"frog", "cat"}
    finally:
        phase4.clusters.cache_clear()


def test_the_first_long_words_to_find_have_one_letter_for_each_vowel() -> None:
    for seed in range(40):
        body = phase4.long_word_for_picture(random.Random(seed), 3, phase4.ONE_LETTER_VOWELS)
        by_word = {t.word: t for t in lexicon.words().segmented}
        vowels = [g.grapheme for o in body.options for g in by_word[o.word].sounds if g.grapheme[0] in "aeiou"]
        assert len(body.options) == 3
        assert all(len(v) == 1 for v in vowels)
    every = {
        next(
            o.word for o in phase4.long_word_for_picture(random.Random(seed), 3, phase4.ANY_VOWELS).options if o.correct
        )
        for seed in range(80)
    }
    assert every & {"feather", "tractor", "scooter"}  # the later steps have the rest


def test_a_first_long_word_to_read_can_keep_to_one_letter_for_each_vowel() -> None:
    by_word = {t.word: t for t in lexicon.words().segmented}
    for seed in range(40):
        for top, dotted in ((phase4.APART_EASY, True), (phase4.PLAIN_EASY, False)):
            shown = phase4.read_long_word(random.Random(seed), 3, top).show
            assert ("·" in shown) == dotted
            sounds = by_word[shown.replace("·", "")].sounds
            assert all(len(g.grapheme) == 1 for g in sounds if g.grapheme[0] in "aeiou")
