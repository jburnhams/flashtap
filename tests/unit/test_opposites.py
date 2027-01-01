"""Opposites (kinds/opposites.py): a spoken word and pictures."""

import pytest

from flashtap import rounds
from flashtap.mechanics import Mode
from flashtap.templates.domains import opposites


def _opposite_pairs():
    return {(c[1], c[3]) for c in opposites.CASES}


def test_every_case_has_its_opposite_listed_the_other_way_round():
    pairs = _opposite_pairs()
    assert all((b, a) in pairs for a, b in pairs)


def test_the_right_tile_is_the_opposite_and_no_wrong_tile_is_one_too():
    for mode in (Mode.OPPOSITE_OF, Mode.OPPOSITE_HEARD):
        for choices in (2, 3, 4):
            for seed in range(400):
                r = rounds.generate(mode, choices, seed)
                asked = r.prompt if mode is Mode.OPPOSITE_OF else r.say  # the held-out form only says the word
                word = asked.removeprefix("What is the opposite of ").removesuffix("?")
                assert mode is Mode.OPPOSITE_OF or word not in r.prompt
                right = [o for o in r.options if o.correct]
                assert len(right) == 1
                assert (word, right[0].word) in _opposite_pairs()
                assert len({o.picture for o in r.options}) == len({o.word for o in r.options}) == len(r.options)
                for o in r.options:
                    if not o.correct:
                        assert (word, o.word) not in _opposite_pairs()


def test_the_practice_kind_shows_the_word_s_picture_and_the_held_out_form_does_not():
    shown = rounds.generate(Mode.OPPOSITE_OF, 3, 1)
    assert shown.show.startswith("noto:")
    assert rounds.generate(Mode.OPPOSITE_HEARD, 3, 1).show == ""
    assert rounds.TEMPLATES[Mode.OPPOSITE_HEARD].held_out


def test_the_word_itself_is_a_named_wrong_tile_from_three_tiles():
    seen = {
        o.distractor for seed in range(300) for o in rounds.generate(Mode.OPPOSITE_OF, 3, seed).options if not o.correct
    }
    assert "same_as_shown" in seen


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.OPPOSITE_HEARD, Mode.OPPOSITE_OF])):
        yield
