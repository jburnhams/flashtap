"""The counting pictures with structure (0.53.0, kinds/structured.py): the picture shows the answer, and the numerals
to pick from hold it once."""

import random

import pytest
from pydantic import ValidationError

from flashtap import rounds
from flashtap.engine import policy
from flashtap.mechanics import BondDrawing, Mode, RekenrekDrawing, TenFrameDrawing
from flashtap.templates.domains import structured


def _answer(body: structured.Body) -> int:
    return int(body.answer)


@pytest.mark.parametrize("seed", range(200))
def test_a_ten_frame_shows_the_number_it_asks_for(seed: int) -> None:
    body = structured.ten_frame_count(random.Random(seed), 4, structured.TEN_FRAME_TO_20)
    assert isinstance(body.drawing, TenFrameDrawing)
    assert body.drawing.count == _answer(body)
    assert 1 <= body.drawing.count <= structured.TEN_FRAME_TO_20


@pytest.mark.parametrize("seed", range(200))
def test_a_rekenrek_shows_the_beads_it_asks_for(seed: int) -> None:
    body = structured.rekenrek_count(random.Random(seed), 4, structured.REKENREK_TO_10)
    assert isinstance(body.drawing, RekenrekDrawing)
    assert body.drawing.count == _answer(body)
    assert body.drawing.count <= structured.REKENREK_TO_10


@pytest.mark.parametrize("seed", range(200))
def test_a_bond_leaves_one_part_empty_and_asks_for_it(seed: int) -> None:
    body = structured.number_bond(random.Random(seed), 4, structured.BOND_TO_10)
    assert isinstance(body.drawing, BondDrawing)
    whole, parts = body.drawing.whole, body.drawing.parts
    assert whole == structured.BOND_TO_10
    assert sum(p is None for p in parts) == 1
    known = next(p for p in parts if p is not None)
    assert known + _answer(body) == whole


@pytest.mark.parametrize("mode", [Mode.TEN_FRAME, Mode.REKENREK, Mode.NUMBER_BOND])
@pytest.mark.parametrize("seed", range(50))
def test_the_tiles_are_numerals_with_one_right_answer(mode: Mode, seed: int) -> None:
    r = rounds.generate(mode, 4, seed)
    assert all(o.picture == o.word for o in r.options)  # numerals, read as they are
    assert sum(o.correct for o in r.options) == 1
    assert len({o.picture for o in r.options}) == len(r.options)
    assert all(o.picture.isdigit() for o in r.options)


def test_a_ten_frame_refuses_more_than_twenty() -> None:
    with pytest.raises(ValidationError):
        TenFrameDrawing(count=21)


def test_a_bond_has_exactly_two_parts() -> None:
    with pytest.raises(ValidationError):
        BondDrawing(whole=10, parts=[3, None, 1])


def test_the_structured_kinds_are_utility_26_and_wait_on_the_numerals() -> None:
    assert policy.STRUCTURED_FROM == 26
    assert {Mode.TEN_FRAME, Mode.REKENREK, Mode.NUMBER_BOND} == policy.STRUCTURED_KINDS
    assert not any(s.mode in policy.STRUCTURED_KINDS for s in policy.kept("utility@25").shapes)
    assert any(s.mode in policy.STRUCTURED_KINDS for s in policy.kept("utility@26").shapes)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes([Mode.NUMBER_BOND, Mode.REKENREK, Mode.TEN_FRAME])
    ):
        yield
