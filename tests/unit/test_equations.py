"""The number sentence kinds (kinds/equations.py): each round has one right answer, checked by doing the arithmetic."""

import random

import pytest

from flashtap import rounds
from flashtap.engine import model, pathway, policy
from flashtap.mechanics import Mode
from flashtap.templates.domains import equations

MINUS = equations.MINUS
SEEDS = range(200)


def _holds(sentence: str) -> bool:
    """Whether a number sentence is true: only digits, + and minus, ? absent and one = (or an order sign)."""
    s = sentence.replace(MINUS, "-")
    for sign in ("<", ">"):
        if sign in s:
            a, b = (int(x) for x in s.split(sign))
            return a < b if sign == "<" else a > b
    left, right = s.split("=")
    return eval(left) == eval(right)  # noqa: S307 -- digits and + - only, built above


def _right(r: rounds.Round) -> rounds.Option:
    return next(o for o in r.options if o.correct)


@pytest.mark.parametrize("mode", [Mode.SIGN, Mode.SIGN_WORDS])
def test_the_sign_between_two_numbers_is_the_one_that_holds(mode: Mode) -> None:
    for level in range(len(rounds.TEMPLATES[mode].levels)):
        for seed in SEEDS:
            r = rounds.at_level(mode, level, seed)
            if mode is Mode.SIGN:
                a, b = (int(x) for x in r.prompt.split(" ? "))
                assert [o.picture for o in r.options if o.correct] == [equations._sign(a, b)]
                assert len({o.picture for o in r.options}) == len(r.options)
                assert equations.SAME not in {o.picture for o in r.options} or level > 0
            else:
                assert [_holds(o.picture) for o in r.options].count(True) == 1
                assert _holds(_right(r).picture)


def test_the_first_step_of_which_sign_never_asks_for_the_same() -> None:
    for seed in SEEDS:
        r = rounds.at_level(Mode.SIGN, 0, seed)
        a, b = (int(x) for x in r.prompt.split(" ? "))
        assert a != b
        assert {o.picture for o in r.options} == {"<", ">"}


def test_which_is_true_has_exactly_one_balanced_sentence() -> None:
    for level in range(len(rounds.TEMPLATES[Mode.WHICH_TRUE].levels)):
        for seed in SEEDS:
            r = rounds.at_level(Mode.WHICH_TRUE, level, seed)
            assert [_holds(o.picture) for o in r.options].count(True) == 1
            assert [o.id for o in r.options if o.correct] == [r.answer]
            assert _holds(_right(r).picture)


def _fits(sentence: str, n: int) -> bool:
    return _holds(sentence.replace("?", str(n)))


def test_missing_in_a_sum_has_one_number_that_makes_it_true() -> None:
    for level in range(len(rounds.TEMPLATES[Mode.SUM_GAP].levels)):
        for seed in SEEDS:
            r = rounds.at_level(Mode.SUM_GAP, level, seed)
            assert [int(o.word) for o in r.options if _fits(r.prompt, int(o.word))] == [int(_right(r).word)]


def test_the_gap_moves_and_take_away_arrives_with_the_steps() -> None:
    last = {r.prompt.index("?") > 2 for r in (rounds.at_level(Mode.SUM_GAP, 0, s) for s in SEEDS)}
    assert last == {True}  # the first step: the gap sits after the plus, "3 + ? = 8"
    assert not any(MINUS in rounds.at_level(Mode.SUM_GAP, 0, s).prompt for s in SEEDS)
    assert any(MINUS in rounds.at_level(Mode.SUM_GAP, 3, s).prompt for s in SEEDS)
    assert all(MINUS in rounds.at_level(Mode.SUM_GAP, 3, s).prompt for s in SEEDS)
    assert any(MINUS in rounds.at_level(Mode.SUM_GAP, 4, s).prompt for s in SEEDS)
    assert any("+" in rounds.at_level(Mode.SUM_GAP, 4, s).prompt for s in SEEDS)


def test_ten_more_or_less_is_ten_away_in_the_right_direction() -> None:
    for level in range(len(rounds.TEMPLATES[Mode.TEN_MORE].levels)):
        for seed in SEEDS:
            r = rounds.at_level(Mode.TEN_MORE, level, seed)
            more, start = r.prompt.split(" than ")
            start = int(start.rstrip("?"))
            n = int(_right(r).word)
            assert n == start + 10 if "more" in more else n == start - 10
            assert 0 <= n <= (50 if level < 2 else 100)
    assert all("more" in rounds.at_level(Mode.TEN_MORE, 0, s).prompt for s in SEEDS)
    assert any("less" in rounds.at_level(Mode.TEN_MORE, 3, s).prompt for s in SEEDS)


def test_the_held_out_forms_have_one_right_answer() -> None:
    for seed in SEEDS:
        balance = rounds.at_level(Mode.MAKE_BALANCE, 0, seed)
        left, right = balance.prompt.replace("?", "{}").split("=")
        assert [o for o in balance.options if _holds(f"{left}={right.format(int(o.word))}")] == [_right(balance)]
        gap = rounds.at_level(Mode.GAP_FILLED, 0, seed)
        n = int(gap.prompt.removeprefix("? = "))
        assert [o.picture for o in gap.options if _fits(o.picture, n)] == [_right(gap).picture]
        apart = rounds.at_level(Mode.TEN_APART, 0, seed)
        gaps = [abs(int(x) - int(y)) for x, y in (o.picture.split(" and ") for o in apart.options)]
        assert gaps.count(10) == 1
        assert gaps[[o.correct for o in apart.options].index(True)] == 10


def test_wrong_options_are_named_and_the_right_one_is_not() -> None:
    for mode in (Mode.SIGN, Mode.WHICH_TRUE, Mode.SUM_GAP, Mode.TEN_MORE):
        for seed in range(50):
            r = rounds.at_level(mode, len(rounds.TEMPLATES[mode].levels) - 1, seed)
            assert all(o.distractor == "" for o in r.options if o.correct)
            assert all(o.distractor for o in r.options if not o.correct)


def test_a_slip_is_named_for_ten_more() -> None:
    seen = {o.distractor for s in SEEDS for o in rounds.at_level(Mode.TEN_MORE, 3, s).options}
    assert {"one_not_ten", "wrong_way"} <= seen


def test_the_number_sentence_kinds_come_with_utility_29() -> None:
    assert policy.POLICY.version >= 29
    assert {s.mode for s in policy.kept("utility@29").shapes} >= policy.EQUATION_KINDS
    assert not policy.EQUATION_KINDS & {s.mode for s in policy.kept("utility@28").shapes}
    assert (
        policy.SKILLS_SINCE[29]
        == {s for m in policy.EQUATION_KINDS for s in {sk for sk, _ in rounds.TEMPLATES[m].skills}}
        - policy.UNASSESSED_BEFORE_29
        # How much are the coins also credits counting money, a second skill no kind teaches yet
        - {"maths.measurement.money.count_amounts"}
    )
    # the bands utility@28 decided by do not hold them, so a replay's candidates are what was logged
    before = {m for _, modes in pathway.bands_for(28) for m in modes}
    assert not pathway.EQUATION_MODES & before
    assert pathway.EQUATION_MODES - {Mode.SIGN_WORDS} <= {m for _, modes in pathway.bands_for(29) for m in modes}


def test_each_kind_waits_on_a_skill_a_practice_kind_teaches() -> None:
    for mode, waits in policy.EQUATION_WAITS.items():
        shape = next(x for x in policy.POLICY.shapes if x.mode is mode)
        assert waits <= policy.needs(shape, model.graph(), policy.POLICY.version), mode


def test_the_kinds_use_only_their_own_random_generator() -> None:
    a, b = random.Random(1), random.Random(1)
    assert equations.ten_more(a, 3).prompt == equations.ten_more(b, 3).prompt


def test_a_replay_of_utility_28_keeps_the_early_skills_the_graph_already_had() -> None:
    """Two parts, zero, five and some more and Same number assess skills that were in the graph before utility@29 (part_whole
    leads to the bonds): an older decision is remade on a graph that still holds them, and waits on none of them."""
    assert not policy.UNASSESSED_BEFORE_29 & policy.later_skills(28)
    assert set(model.graph().without(policy.later_skills(28)).skills) >= policy.UNASSESSED_BEFORE_29
    old = policy.kept("utility@28")
    for shape in old.shapes:
        assert not policy.needs(shape, model.graph(), 28) & policy.UNASSESSED_BEFORE_29
    # the newest policy does wait on them where a kind builds on one
    assert policy.UNASSESSED_BEFORE_29 & policy.TAUGHT == policy.UNASSESSED_BEFORE_29


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.GAP_FILLED,
                Mode.MAKE_BALANCE,
                Mode.SIGN,
                Mode.SIGN_WORDS,
                Mode.SUM_GAP,
                Mode.TEN_APART,
                Mode.TEN_MORE,
                Mode.WHICH_TRUE,
            ]
        )
    ):
        yield
