"""Counting on to 100, in 2s, 5s and 10s, and number words (kinds/counting.py, 0.37.0): what each kind asks, what its
steps change, and the wrong answers each slip would give."""

from itertools import pairwise

import pytest

from flashtap import distractors as dx
from flashtap import mistakes, rounds
from flashtap.mechanics import Mode
from flashtap.templates.domains import counting as cnt

SEEDS = range(300)


def run_of(r: rounds.Round) -> list[int | None]:
    return [None if x == "?" else int(x) for x in r.run]


def right(r: rounds.Round) -> rounds.Option:
    return next(o for o in r.options if o.correct)


def test_number_words_read_as_year_1_writes_them():
    assert [cnt.word(n) for n in (0, 7, 12, 16, 20, 21, 40, 99, 100)] == [
        "zero", "seven", "twelve", "sixteen", "twenty", "twenty-one", "forty", "ninety-nine", "one hundred",
    ]  # fmt: skip
    assert (cnt.teen_twin(16), cnt.teen_twin(60), cnt.teen_twin(12), cnt.teen_twin(20)) == (60, 16, None, None)


@pytest.mark.parametrize("level", range(4))
def test_count_on_runs_by_one_across_a_ten_and_the_gap_is_the_answer(level):
    for seed in SEEDS:
        r = rounds.at_level(Mode.COUNT_ON, level, seed)
        run = run_of(r)
        gap = run.index(None)
        back = r.prompt.startswith("Count back")
        whole = [x if x is not None else int(right(r).word) for x in run]
        assert all(b - a == (-1 if back else 1) for a, b in pairwise(whole))
        assert len({x // 10 for x in whole}) == 2 or 100 in whole  # it crosses a ten
        assert min(whole) >= 0
        assert max(whole) <= (30 if level == cnt.ON_TO_30 else 100)
        assert back == (level == cnt.BACK_TO_100) or level == cnt.THE_TEN
        if level == cnt.THE_TEN:
            assert whole[gap] % 10 == 0
            assert 0 < gap < len(run) - 1
    assert {rounds.at_level(Mode.COUNT_ON, 3, s).prompt for s in SEEDS} == {
        "Which number is missing?",
        "Count back. Which number is missing?",
    }


def test_count_on_offers_the_wrong_ten_and_a_teens_reversal():
    why = {o.distractor for s in SEEDS for o in rounds.at_level(Mode.COUNT_ON, 0, s).options}
    assert {dx.WRONG_TEN, dx.REVERSAL} <= why
    shown = [mistakes.traps(rounds.at_level(Mode.COUNT_ON, 0, s)) for s in SEEDS]
    assert any(mistakes.TEEN_REVERSAL in t for t in shown)
    for seed in SEEDS:
        r = rounds.at_level(Mode.COUNT_ON, 1, seed)
        n = int(right(r).word)
        for o in r.options:
            if o.distractor == dx.WRONG_TEN:
                assert abs(int(o.word) - n) == 10


@pytest.mark.parametrize(("level", "step"), [(cnt.TENS, 10), (cnt.TWOS, 2), (cnt.FIVES, 5)])
def test_count_in_steps_goes_up_in_its_step_from_a_multiple(level, step):
    for seed in SEEDS:
        r = rounds.at_level(Mode.COUNT_STEPS, level, seed)
        assert r.prompt == f"Count in {step}s. Which number is missing?"
        whole = [x if x is not None else int(right(r).word) for x in run_of(r)]
        assert all(x % step == 0 for x in whole)
        assert all(b - a == step for a, b in pairwise(whole))
        assert run_of(r)[0] is not None  # the step is seen before the gap
        ones = [o for o in r.options if o.distractor == dx.IN_ONES]
        assert all(int(o.word) % step for o in ones)


def test_count_in_steps_mixes_the_steps_and_counts_back_at_its_last_step():
    asked = {rounds.at_level(Mode.COUNT_STEPS, cnt.ANY_STEP, s).prompt for s in SEEDS}
    assert asked == {f"Count{way} in {k}s. Which number is missing?" for way in ("", " back") for k in (2, 5, 10)}


def test_count_the_groups_counts_things_not_groups():
    for seed in SEEDS:
        r = rounds.generate(Mode.COUNT_GROUPS, 4, seed)
        groups = r.show.split(cnt.GROUP_GAP)
        sizes = {len(g.split(" ")) for g in groups}
        assert len(sizes) == 1
        assert sizes <= {2, 5, 10}
        assert int(right(r).word) == len(groups) * sizes.pop()
        assert {int(o.word) for o in r.options if o.distractor == dx.GROUPS_COUNTED} <= {len(groups)}


def test_number_words_go_to_10_then_20_then_set_each_teen_beside_its_ty():
    for seed in SEEDS:
        r = rounds.at_level(Mode.NUMBER_WORDS, 0, seed)
        n = int(r.show)
        assert r.prompt == f"Find the word for {n}."
        assert right(r).word == cnt.word(n)
        assert max(cnt.ONES.index(o.word) for o in r.options) <= 10
        assert all(o.distractor != dx.TEEN_TY for o in rounds.at_level(Mode.NUMBER_WORDS, 2, seed).options)
    traps = [rounds.at_level(Mode.NUMBER_WORDS, 3, s) for s in SEEDS]
    teens = [r for r in traps if 13 <= int(r.show) <= 19]
    assert len(teens) > len(traps) // 2
    for r in teens:
        twin = [o for o in r.options if o.distractor == dx.TEEN_TY]
        assert [o.word for o in twin] == [cnt.word(cnt.teen_twin(int(r.show)) or 0)]
        assert mistakes.traps(r) == {mistakes.TEEN_TY: [twin[0].id]}


def test_word_to_number_shows_the_word_and_offers_its_ty_for_a_teen():
    for seed in SEEDS:
        r = rounds.generate(Mode.WORD_TO_NUMBER, 4, seed)
        n = int(right(r).word)
        assert r.show == cnt.word(n)
        assert str(n) not in r.say
        twin = cnt.teen_twin(n)
        if twin is not None:
            assert str(twin) in [o.word for o in r.options]


def test_what_comes_next_is_one_on_or_one_back_and_never_offers_the_number_shown():
    for seed in SEEDS:
        r = rounds.generate(Mode.NEXT_NUMBER, 4, seed)
        k = int(r.show)
        n = int(right(r).word)
        assert n == (k + 1 if "after" in r.prompt else k - 1)
        assert str(k) not in [o.word for o in r.options]


def test_every_counting_kind_has_a_transfer_kind_and_four_tiles_at_most():
    for m in (Mode.COUNT_ON, Mode.COUNT_STEPS, Mode.NUMBER_WORDS):
        primary = rounds.TEMPLATES[m].skills[0][0]
        assert rounds.HELD_OUT.get(rounds.TRANSFER[primary]) == primary
        assert primary in cnt.SKILLS
        for level in range(len(rounds.TEMPLATES[m].levels)):
            want = rounds.TEMPLATES[m].levels[level].choices
            assert all(len(rounds.at_level(m, level, s).options) == want for s in range(50))


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.COUNT_GROUPS,
                Mode.COUNT_ON,
                Mode.COUNT_STEPS,
                Mode.NEXT_NUMBER,
                Mode.NUMBER_WORDS,
                Mode.WORD_TO_NUMBER,
            ]
        )
    ):
        yield
