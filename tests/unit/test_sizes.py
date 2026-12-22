"""Put in order by length, Sort in two and their held-out forms (kinds/sizes.py, 0.64.0)."""

from itertools import pairwise

import pytest

from flashtap import lexicon, rounds
from flashtap.mechanics import LengthDrawing, Mechanic, Mode, arranged_right
from flashtap.templates.domains import sizes


def _length(p) -> int:  # type: ignore[no-untyped-def]
    assert isinstance(p.drawing, LengthDrawing)
    return p.drawing.length


@pytest.mark.parametrize("level", range(4))
def test_order_pieces_are_drawn_lengths_that_are_never_said_aloud(level: int) -> None:
    gaps = {0: 3, 1: 2, 2: 2, 3: 1}
    for seed in range(200):
        r = rounds.at_level(Mode.ORDER_SIZES, level, seed)
        assert r.mechanic is Mechanic.SEQUENCE
        lengths = sorted(_length(p) for p in r.pieces)
        assert len(lengths) == len(set(lengths)) == (3, 3, 4, 5)[level]
        assert all(b - a >= gaps[level] for a, b in pairwise(lengths))
        assert not r.read_aloud  # a piece's name has its length, which speech would give away
        assert not r.say_on_hover
        # the places hold the pieces in the order the prompt names
        order = [_length(next(p for p in r.pieces if p.id == pl.takes[0])) for pl in r.places]
        assert order == (lengths if "shortest first" in r.prompt else lengths[::-1])
        if level < 2:
            assert "shortest first" in r.prompt  # the easy steps only ask the way a row is first learnt
        assert arranged_right(r, {pl.takes[0]: pl.id for pl in r.places})


def test_the_harder_steps_ask_both_ways_round() -> None:
    asked = {"shortest" in rounds.at_level(Mode.ORDER_SIZES, 2, s).prompt.split(",")[1] for s in range(60)}
    assert asked == {True, False}


@pytest.mark.parametrize("level", range(4))
def test_sort_in_two_puts_each_piece_in_the_one_group_that_fits(level: int) -> None:
    for seed in range(200):
        r = rounds.at_level(Mode.SORT_IN_TWO, level, seed)
        assert len(r.places) == 2
        assert sorted(k for pl in r.places for k in pl.takes) == sorted(p.id for p in r.pieces)
        assert all(pl.holds == len(pl.takes) >= 2 for pl in r.places)
        if level >= sizes.BY_LENGTH:
            by = {pl.id: {_length(p) for p in r.pieces if p.id in pl.takes} for pl in r.places}
            assert min(by["long"]) - max(by["short"]) >= 3  # a clear gap, never a length that is both
        else:
            assert all(p.drawing is None for p in r.pieces)
            attr = "colour" if level == sizes.BY_COLOUR else "shape"
            by_id = {t.id: getattr(t, attr) for t in lexicon.words().shapes}
            groups = [{by_id[k] for k in pl.takes} for pl in r.places]
            assert all(len(g) == 1 for g in groups)  # each group shares one colour (or shape)
            assert groups[0] != groups[1]


def test_sort_by_colour_and_by_shape_name_what_the_group_has_in_common() -> None:
    r = rounds.at_level(Mode.SORT_IN_TWO, sizes.BY_COLOUR, 5)
    assert all(pl.word.startswith("the ") and pl.word.endswith(" ones") for pl in r.places)
    r = rounds.at_level(Mode.SORT_IN_TWO, sizes.BY_SHAPE, 5)
    assert all(pl.word.endswith("s") for pl in r.places)


def test_next_longer_shows_a_length_and_the_next_one_up() -> None:
    for seed in range(300):
        r = rounds.generate(Mode.NEXT_LONGER, 2 + seed % 3, seed)
        assert isinstance(r.drawing, LengthDrawing)
        right = next(o for o in r.options if o.correct)
        assert isinstance(right.drawing, LengthDrawing)
        assert right.drawing.length == r.drawing.length + 1
        for o in r.options:
            assert isinstance(o.drawing, LengthDrawing)
            if not o.correct:  # a shorter one, or one that skips past the next
                assert o.drawing.length < r.drawing.length or o.drawing.length > right.drawing.length


def test_long_or_short_is_always_two_tiles_and_a_clear_length() -> None:
    for seed in range(100):
        r = rounds.generate(Mode.LONG_OR_SHORT, 4, seed)
        assert isinstance(r.drawing, LengthDrawing)
        assert {o.id for o in r.options} == {"long", "short"}
        assert r.answer == ("long" if r.drawing.length >= 8 else "short")
        assert r.drawing.length >= 8 or r.drawing.length <= 3


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes([Mode.LONG_OR_SHORT, Mode.NEXT_LONGER, Mode.ORDER_SIZES, Mode.SORT_IN_TWO])
    ):
        yield
