"""Read the er word and Er word for the picture (kinds/er_words.py)."""

import random

import pytest

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.mechanics import Mode
from flashtap.templates.domains import er_words


def test_the_pool_is_the_segmented_words_that_end_in_er():
    ids = {t.id for t in er_words.er_words()}
    assert {"hamster", "lobster", "printer", "scooter", "ladder", "hammer", "butter"} <= ids
    assert all(t.sounds[-1].grapheme == "er" for t in er_words.er_words())


@pytest.mark.parametrize("mode", [Mode.READ_ER, Mode.ER_WORD_FOR_PICTURE])
def test_the_ending_alone_is_never_enough(mode):
    ids = {t.id for t in er_words.er_words()}
    for seed in range(200):
        r = rounds.generate(mode, 4, seed)
        # Er word for the picture has one word that does not end in er, so the ending is read too.
        assert len({o.id for o in r.options} - ids) == (mode is Mode.ER_WORD_FOR_PICTURE)
        assert [o.correct for o in r.options].count(True) == 1


def test_read_er_prints_the_word_and_never_says_it():
    for seed in range(50):
        r = rounds.generate(Mode.READ_ER, 3, seed)
        assert r.show == r.answer
        assert not r.read_aloud


def test_er_word_for_picture_shows_the_picture_and_written_words():
    for seed in range(50):
        r = rounds.generate(Mode.ER_WORD_FOR_PICTURE, 3, seed)
        assert r.show.startswith("noto:")
        assert all(o.picture == o.word for o in r.options)


def test_read_a_cluster_word_credits_no_cluster_position_skill():
    """A round credits one set of skills to every answer, and a word has a cluster at only one end or both, so the
    start and end cluster skills are not credited to it (CodeRabbit, PR 153)."""
    skills = {s.skill for s in rounds.generate(Mode.READ_CLUSTER, 3, 1).skills}
    assert not skills & {"literacy.gpc.initial_clusters", "literacy.gpc.final_clusters"}


def test_the_kinds_are_new_at_utility_42_and_banded():
    banded = {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    assert Mode.READ_ER in banded
    assert Mode.READ_ER not in {m for _, modes in pathway.bands_for(41) for m in modes}
    assert Mode.ER_WORD_FOR_PICTURE not in banded
    assert rounds.TEMPLATES[Mode.ER_WORD_FOR_PICTURE].held_out
    assert {Mode.READ_ER, Mode.ER_WORD_FOR_PICTURE} == policy.ER_KINDS


@pytest.mark.parametrize(("choices", "top"), [(2, 0), (3, 0), (2, 1), (4, 1)])
def test_the_er_has_to_be_read_when_a_step_says_so(choices, top):
    for seed in range(60):
        body = er_words.er_word_for_picture(random.Random(seed), choices, top)
        right = next(o.word for o in body.options if o.correct)
        plain = [o.word for o in body.options if not o.word.endswith("er")]
        assert len(body.options) == choices
        assert len({o.word for o in body.options}) == choices
        assert len(plain) == 1
        assert plain[0][:2] == right[:2]  # the first letters settle nothing
        if top == er_words.WORD_INSIDE:
            assert plain == [er_words.INSIDE[right]]


def test_the_later_step_has_the_words_with_none_inside_them():
    def asked(top):
        bodies = (er_words.er_word_for_picture(random.Random(seed), 2, top) for seed in range(150))
        return {frozenset(o.word for o in b.options) for b in bodies}

    opens = {frozenset(pair) for pair in er_words.OPENS.items()}
    assert {"father", "fat"} in asked(er_words.ANY_ER)
    assert not asked(er_words.WORD_INSIDE) & opens


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes([Mode.ER_WORD_FOR_PICTURE, Mode.READ_CLUSTER, Mode.READ_ER])
    ):
        yield
