"""Position and direction on a row of pictures (0.55.0, kinds/position.py): the row holds the answer exactly once, and
the tiles never name the picture the question is about."""

import random
from typing import Literal

import pytest
from strata_python.templates import Step, VerificationContext, Wording

from flashtap import rounds
from flashtap.engine import policy
from flashtap.mechanics import Mode
from flashtap.templates.domains import position
from flashtap.templates.families.fractions_measures_space import RowPositionGenerator, RowPositionParams
from flashtap.templates.registry import default_registry

SEEDS = range(300)


def _row(body: position.Body) -> list[str]:
    return body.show.split("  ")


def _picture(body: position.Body, word: str) -> str:
    return next(o.picture for o in body.options if o.word == word)


@pytest.mark.parametrize("top", [position.ENDS_OF_THREE, position.ENDS_OF_FOUR, position.BESIDE_NAMED])
@pytest.mark.parametrize("seed", SEEDS)
def test_left_and_right_answer_is_the_picture_on_the_asked_side(top: int, seed: int) -> None:
    b = position.left_right(random.Random(seed), 4, top)
    row = _row(b)
    right = next(o for o in b.options if o.correct)
    assert len(set(row)) == len(row)
    if top == position.BESIDE_NAMED:
        side = "left" if b.prompt.endswith(" on the left?") else "right"
        named = next(p for p, w in position.THINGS if f"next to {w} on the" in b.prompt)
        at = row.index(named)
        assert row.index(right.picture) == at + (-1 if side == "left" else 1)
        assert named not in {o.picture for o in b.options}
    else:
        side = "left" if "left" in b.prompt else "right"
        assert row.index(right.picture) == (0 if side == "left" else len(row) - 1)


@pytest.mark.parametrize("seed", SEEDS)
def test_tiles_never_put_a_wrong_picture_where_the_question_points(seed: int) -> None:
    """The tiles are a row of pictures too: asked which is on the right, the tile on the right has to be right."""
    gen = default_registry().get("flashtap.row_position", 1)
    for top in (position.ENDS_OF_THREE, position.ENDS_OF_FOUR, position.BESIDE_NAMED):
        for choices in (2, 3, 4):
            b = position.left_right(random.Random(seed), choices, top)
            offered = {o.picture for o in b.options}
            assert [o.picture for o in b.options] == [p for p in _row(b) if p in offered]
            step = Step(label="s", scaffolding="independent", choices=choices)
            params = RowPositionParams(kind="left_right", top=top)
            built = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
            assert [o.id for o in built.options] == [o.id for o in b.options]
    b = position.next_to(random.Random(seed), 4, position.BETWEEN)
    assert [o.picture for o in b.options] == _row(b)
    step = Step(label="s", scaffolding="independent", choices=4)
    params = RowPositionParams(kind="next_to", top=position.BETWEEN)
    built = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
    assert [o.id for o in built.options] == [o.id for o in b.options]


def test_between_with_three_tiles_has_no_favourite_place() -> None:
    """In the row's order the answer would always be the middle tile, and the verifier does not look (below)."""
    gen = default_registry().get("flashtap.row_position", 1)
    step = Step(label="s", scaffolding="independent", choices=3)
    at = [0, 0, 0]
    for seed in SEEDS:
        params = RowPositionParams(kind="next_to")
        built = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
        at[[o.correct for o in built.options].index(True)] += 1
    assert min(at) > len(SEEDS) / 4


@pytest.mark.parametrize(
    ("kind", "top", "placed"),
    [
        ("left_right", None, True),
        ("next_to", None, True),
        ("next_to", position.BETWEEN, True),
        ("next_to", position.NEXT_TO, False),
        ("next_to", position.NEXT_ON_SIDE, False),
        ("hop", None, False),
    ],
)
def test_only_questions_whose_tiles_keep_the_row_are_excused_even_places(
    kind: Literal["left_right", "next_to", "hop"], top: int | None, placed: bool
) -> None:
    assert RowPositionGenerator().answer_is_a_place(RowPositionParams(kind=kind, top=top)) is placed


@pytest.mark.parametrize("top", [position.BETWEEN, position.NEXT_TO, position.NEXT_ON_SIDE])
@pytest.mark.parametrize("seed", SEEDS)
def test_next_to_has_one_right_picture_and_never_offers_the_other_neighbour(top: int, seed: int) -> None:
    b = position.next_to(random.Random(seed), 4, top)
    row = _row(b)
    right = next(o for o in b.options if o.correct)
    i = row.index(right.picture)
    if top == position.BETWEEN:
        named = [p for p, w in position.THINGS if w in b.prompt]
        assert sorted(row.index(p) for p in named) == [i - 1, i + 1]
    else:
        named = next(p for p, w in position.THINGS if f"to {w}?" in b.prompt or f"to {w} on the" in b.prompt)
        assert abs(row.index(named) - i) == 1
        near = {row[k] for k in (row.index(named) - 1, row.index(named) + 1) if 0 <= k < len(row)}
        if top == position.NEXT_ON_SIDE and len(near) == 2:  # the other side's neighbour is the slip it offers
            assert near <= {o.picture for o in b.options}
        else:
            assert {o.picture for o in b.options} & near == {right.picture}  # the other neighbour is never a wrong tile


@pytest.mark.parametrize("top", [position.HOP_ONE, position.HOP_TWO, position.HOP_THREE, position.HOP_EITHER])
@pytest.mark.parametrize("seed", SEEDS)
def test_a_hop_lands_where_the_frog_says(top: int, seed: int) -> None:
    b = position.hop(random.Random(seed), 4, top)
    row = _row(b)
    steps = int(b.prompt.split()[3])
    assert steps <= min(top, 3)
    step = 1 if "right" in b.prompt else -1
    assert top >= position.HOP_EITHER or step == 1
    right = next(o for o in b.options if o.correct)
    assert row.index(right.picture) == row.index(position.FROG) + step * steps
    assert position.FROG not in {o.picture for o in b.options}


@pytest.mark.parametrize("seed", SEEDS)
def test_the_frog_started_where_a_hop_right_ago(seed: int) -> None:
    b = position.hop_back(random.Random(seed), 4)
    row = _row(b)
    steps = int(b.prompt.split()[3])
    right = next(o for o in b.options if o.correct)
    assert row.index(right.picture) == row.index(position.FROG) - steps


@pytest.mark.parametrize("seed", SEEDS)
def test_a_place_in_words_names_the_side_or_the_middle(seed: int) -> None:
    b = position.name_place(random.Random(seed), 3)
    row = _row(b)
    named = next(p for p, w in position.THINGS if w in b.prompt)
    want = ["on the left", "in the middle", "on the right"][row.index(named)]
    assert next(o.word for o in b.options if o.correct) == want


@pytest.mark.parametrize("seed", SEEDS)
def test_exactly_one_sentence_about_the_row_is_true(seed: int) -> None:
    b = position.true_sentence(random.Random(seed), 4)
    row = _row(b)
    words = dict(position.THINGS)

    def true(sentence: str) -> bool:
        """`X is between A and B` is true when X stands anywhere between A and B in the row."""
        body = sentence.removesuffix(".")
        x, rest = body.split(" is between ")
        a, c = rest.split(" and ")
        at = next(i for i, p in enumerate(row) if words[p] == x.lower())
        flank = {next(i for i, p in enumerate(row) if words[p] == n) for n in (a, c)}
        return min(flank) < at < max(flank)

    assert [true(o.word) for o in b.options].count(True) == 1
    assert true(next(o.word for o in b.options if o.correct))


def test_the_position_kinds_are_utility_27_and_the_kinds_before_do_not_weigh_them() -> None:
    assert {
        Mode.NEXT_TO,
        Mode.LEFT_RIGHT,
        Mode.HOP,
        Mode.NAME_PLACE,
        Mode.TRUE_SENTENCE,
        Mode.HOP_BACK,
    } == policy.POSITION_KINDS
    assert not any(s.mode in policy.POSITION_KINDS for s in policy.kept("utility@26").shapes)
    assert any(s.mode in policy.POSITION_KINDS for s in policy.kept("utility@27").shapes)


def test_each_position_skill_has_a_held_out_form() -> None:
    assert rounds.TRANSFER["maths.geometry.left_right"] is Mode.NAME_PLACE
    assert rounds.TRANSFER["maths.geometry.position_words"] is Mode.TRUE_SENTENCE
    assert rounds.TRANSFER["maths.geometry.directed_moves"] is Mode.HOP_BACK


def test_a_decision_before_utility_27_is_remade_without_the_position_skills() -> None:
    """Replay takes later skills (and the edges through them, which gate Turns) out of the graph, so utility@26 and
    before decide on the graph they saw."""
    skills = {"maths.geometry.position_words", "maths.geometry.left_right", "maths.geometry.directed_moves"}
    assert skills <= policy.later_skills(26)
    assert not skills & policy.later_skills(27)
