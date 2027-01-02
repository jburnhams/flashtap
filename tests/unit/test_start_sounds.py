"""Odd one out by start and Long or short oo, and their held-out forms (kinds/start_sounds.py)."""

from dataclasses import replace

import pytest

from flashtap import distractors as dx
from flashtap import lexicon, rounds, snapshots
from flashtap.engine import pathway, policy
from flashtap.mechanics import Mode
from flashtap.templates.domains import start_sounds as ss

PRACTICE = [Mode.ODD_START, Mode.OO_SOUND]
HELD_OUT = [Mode.SAME_START, Mode.SAME_OO]


def _onset(word_id: str) -> str:
    t = next(t for t in lexicon.words().everything if t.id == word_id)
    assert t.onset is not None
    return t.onset.phoneme


def test_odd_start_has_one_odd_picture_and_the_rest_start_alike():
    for lvl in range(len(rounds.TEMPLATES[Mode.ODD_START].levels)):
        for seed in range(150):
            r = rounds.at_level(Mode.ODD_START, lvl, seed)
            right = [o for o in r.options if o.correct]
            assert len(right) == 1
            rest = {_onset(o.id) for o in r.options if not o.correct}
            assert len(rest) == 1
            assert _onset(right[0].id) not in rest
            assert r.read_aloud


def test_same_start_matches_the_first_sound():
    for seed in range(200):
        r = rounds.generate(Mode.SAME_START, 4, seed)
        right = next(o for o in r.options if o.correct)
        wrong = [o for o in r.options if not o.correct]
        assert len(wrong) == 3
        assert all(_onset(o.id) != _onset(right.id) for o in wrong)


def test_oo_sound_right_picture_has_the_sound_and_wrong_ones_do_not_at_step_one():
    long, short = ss._oo_words()  # pyright: ignore[reportPrivateUsage]
    assert long
    assert short
    for lvl in range(len(rounds.TEMPLATES[Mode.OO_SOUND].levels)):
        for seed in range(150):
            r = rounds.at_level(Mode.OO_SOUND, lvl, seed)
            assert r.hear
            right = next(o for o in r.options if o.correct)
            assert right.id in {t.id for t in (*long, *short)}
            n_oo = sum(o.id in {t.id for t in (*long, *short)} for o in r.options)
            if lvl == 0:
                assert n_oo == 1
            if lvl == 2:
                assert n_oo == len(r.options)


def test_same_oo_wrong_pictures_have_the_other_oo():
    long, short = ss._oo_words()  # pyright: ignore[reportPrivateUsage]
    lids, sids = {t.id for t in long}, {t.id for t in short}
    for seed in range(200):
        r = rounds.generate(Mode.SAME_OO, 3, seed)
        right = next(o for o in r.options if o.correct)
        side = lids if right.id in lids else sids
        other = sids if side is lids else lids
        assert all(o.id in other for o in r.options if not o.correct)


@pytest.mark.parametrize("mode", PRACTICE)
def test_each_kind_is_banded_and_new_at_utility_41(mode):
    shape = next(x for x in policy.POLICY.shapes if x.mode is mode)
    assert shape.primary in rounds.TRANSFER
    assert mode in {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    assert mode in policy.STARTS_KINDS
    assert mode not in {m for _, modes in pathway.bands_for(40) for m in modes}


def test_held_out_kinds_are_never_in_a_band():
    banded = {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    for m in HELD_OUT:
        assert rounds.TEMPLATES[m].held_out
        assert m not in banded
        assert m in policy.STARTS_KINDS


def test_a_wrong_odd_start_tap_says_which_word_it_starts_like() -> None:
    for seed in range(40):
        for lvl in range(3):
            r = rounds.at_level(Mode.ODD_START, lvl, seed)
            for o in r.options:
                if not o.correct:
                    assert "start the same" in o.feedback
                    assert o.word in o.feedback
                    assert "listen to the first sound" in o.feedback
                    assert "rest of the word" not in o.feedback


def test_a_picture_with_two_names_is_never_a_wrong_answer_for_a_sound_either_name_starts_with() -> None:
    nut = next(t for t in lexicon.words().everything if t.id == "nut")
    assert nut.aliases == ("peanut",)
    assert nut.ambiguous
    assert nut.starts_with("n")
    assert nut.starts_with("p")
    for seed in range(300):
        r = rounds.at_level(Mode.LETTERS, 1, seed)
        if r.prompt.endswith(" P?") or r.prompt.endswith("letter P?"):
            assert "nut" not in {o.id for o in r.options}, seed
        r = rounds.at_level(Mode.ODD_START, 1, seed)
        sounds = {_onset(o.id) for o in r.options if o.id != "nut"}
        if "p" in sounds and len(sounds) == 1:  # a round of p words: the odd one is never the nut
            assert "nut" not in {o.id for o in r.options if o.correct}


def test_letters_starts_with_names_read_and_wrong_pictures_far_from_the_answer() -> None:
    things = {t.id: t for t in lexicon.words().letter_words}
    for level in range(4):
        near = 0
        for seed in range(150):
            r = rounds.at_level(Mode.LETTERS, level, seed)
            answer = things[r.answer]
            assert answer.onset is not None
            assert not {"nut", "pepper"} & {o.id for o in r.options}, seed  # the nut is a peanut too
            assert r.read_aloud is (level < 2)  # the names said for them while the letter is the new thing
            look = dx.confusable_graphemes(answer.onset.grapheme)
            sound = dx.phonological_neighbours(answer.onset.phoneme)
            for o in r.options:
                onset = things[o.id].onset
                assert onset is not None
                if not o.correct and (onset.grapheme in look or onset.phoneme in sound):
                    near += 1
        assert (near > 0) is (level >= 2), level


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes([Mode.LETTERS, Mode.ODD_START, Mode.OO_SOUND, Mode.SAME_OO, Mode.SAME_START])
    ):
        yield


def test_a_letters_seed_keeps_its_answer_where_that_picture_is_still_used() -> None:
    """A board from a stored template is marked by building it again, so leaving pictures out must not move the rest."""
    import random

    from flashtap import lexicon
    from flashtap.templates import pool_pick

    words = lexicon.words().letter_words
    for seed in range(200):
        first = random.Random(seed).choice(words)
        answer = pool_pick._letters(random.Random(seed), None, 3, "").answer  # pyright: ignore[reportPrivateUsage]
        if not (first.aliases and first.ambiguous):
            assert answer == first
        assert not (answer.aliases and answer.ambiguous)


def test_a_picture_confusable_with_a_word_of_unknown_sound_is_not_sorted_by_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The live list had no sounds for "mouse", so the rat drawn much like one was sorted under r."""
    packaged = snapshots.load_picture_words()
    silent = tuple(replace(w, onset="", segments=()) if w.id == "mouse" else w for w in packaged)
    monkeypatch.setattr(snapshots, "load_picture_words", lambda: silent)
    rat = next(t for t in lexicon.words.__wrapped__().everything if t.id == "rat")
    assert rat.onsets == {"r"}
    assert rat.start_unsure
    assert rat.ambiguous


def test_words_drawn_with_one_picture_count_as_names_of_it() -> None:
    from flashtap.lexicon import Thing

    def thing(word: str, picture: str, like: str = "") -> Thing:
        onset = next(t.onset for t in lexicon.words().everything if t.id == like) if like else None
        return Thing(id=word, picture=picture, word=word, category="things", onset=onset)

    share = lexicon._share_pictures  # pyright: ignore[reportPrivateUsage]
    father, dad, plane, aeroplane, fish = share(
        (
            thing("father", "p1", "fish"),
            thing("dad", "p1", "dog"),
            thing("plane", "p2", "pig"),
            thing("aeroplane", "p2"),  # no first sound given: still a second name
            thing("fish", "p3", "fish"),
        )
    )
    assert dad.onsets == {"d", "f"}
    assert dad.ambiguous
    assert dad.confusable(father)
    assert plane.start_unsure
    assert plane.ambiguous
    assert aeroplane.onsets == {"p"}
    assert not fish.ambiguous


@pytest.mark.parametrize("top", [None, ss.SIMILAR])
def test_the_odd_one_never_starts_like_another_name_of_a_picture_that_belongs(
    monkeypatch: pytest.MonkeyPatch, top: int | None
) -> None:
    import random

    from flashtap.templates import pool_pick

    words = ss.starters()
    f = next(t.onset for t in words if t.id == "fish")
    assert f is not None
    dads = tuple(replace(t, alias_onsets=(f,)) if t.onset and t.onset.phoneme == "d" else t for t in words)
    monkeypatch.setattr(pool_pick, "starters", lambda: dads)
    beside = 0
    for seed in range(400):
        scene = pool_pick._odd_start(random.Random(seed), top, 3, "")  # pyright: ignore[reportPrivateUsage]
        same = [t for t, why in scene.shown if why]
        beside += any(t.onset and t.onset.phoneme == "d" for t in same)
        assert not any(t.onsets & scene.answer.onsets for t in same), seed
    assert beside
