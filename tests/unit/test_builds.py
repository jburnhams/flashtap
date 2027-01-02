"""Charts the learner builds (0.100.0, kinds/builds.py): Make a tally and Make a pictogram, judged as a choose round whose
options are every set of counts the chart can hold."""

import itertools
import re

import pytest

from flashtap import distractors as dx
from flashtap import rounds, voice
from flashtap.engine import model, pathway, policy
from flashtap.mechanics import InvalidRound, Mechanic, Mode, check
from flashtap.templates import helpers

BUILDS = {Mode.MAKE_TALLY: "maths.statistics.tally_charts", Mode.MAKE_PICTOGRAM: "maths.data.pictogram_one"}


def test_each_kind_credits_its_skill_and_the_policy_and_bands_know_it():
    for mode, skill in BUILDS.items():
        t = rounds.TEMPLATES[mode]
        assert t.skills == ((skill, "primary"),)
        assert t.mechanic is Mechanic.BUILD_CHART
        assert not any("to pick from" in step.says for step in t.levels)  # a chart is built, not picked from tiles
        assert mode in policy.BUILD_KINDS
        # making is held out by the reading kinds of the same skill, which ask the other way round
        assert any(h.held_out and h.skills[0][0] == skill for h in rounds.TEMPLATES.values())
    assert policy.BUILD_KINDS == pathway.BUILD_MODES
    assert not policy.BUILD_KINDS & policy.OFFERS["utility@50"]
    assert policy.OFFERS["utility@51"] >= policy.BUILD_KINDS
    assert not pathway.BUILD_MODES & {m for _, ms in pathway.bands_for(50) for m in ms}
    assert {m for _, ms in pathway.bands_for(51) for m in ms} >= pathway.BUILD_MODES


def test_a_tally_has_an_option_for_every_count_and_names_the_gates_slip():
    gates = 0
    for seed in range(40):
        for level in range(len(rounds.TEMPLATES[Mode.MAKE_TALLY].levels)):
            r = rounds.at_level(Mode.MAKE_TALLY, level, seed)
            check(r)
            assert r.chart is not None
            assert r.chart.look == "tally"
            assert [o.id for o in r.options] == [str(n) for n in range(r.chart.max + 1)]
            assert r.prompt == f"Make a tally of {r.answer}."
            assert [o.id for o in r.options if o.correct] == [r.answer]
            gates += any(o.distractor == dx.GATES_COUNTED for o in r.options)
    assert gates  # a bundle of five counted as one stroke is offered


def test_a_pictogram_has_an_option_for_every_set_of_counts_and_says_the_counts_printed_only():
    swapped = off = 0
    shapes = set()
    for seed in range(40):
        for level in range(len(rounds.TEMPLATES[Mode.MAKE_PICTOGRAM].levels)):
            r = rounds.at_level(Mode.MAKE_PICTOGRAM, level, seed)
            check(r)
            assert r.chart is not None
            rows, most = len(r.chart.categories), r.chart.max
            shapes.add((rows, most))
            every = [helpers.counts_id(c) for c in itertools.product(range(most + 1), repeat=rows)]
            assert [o.id for o in r.options] == every
            counts = tuple(int(n) for n in r.answer.split(","))
            assert all(1 <= n <= most for n in counts)
            assert r.say == "Make the pictogram. Add one picture for each one."  # few lines to voice
            assert all(c.picture for c in r.chart.categories)
            assert tuple(int(n) for n in re.findall(r"(\d+) ", r.prompt)) == counts  # the counts are in the question
            swapped += any(o.distractor == dx.ROWS_SWAPPED for o in r.options)
            off += any(o.distractor == dx.ONE_ROW_OFF for o in r.options)
    assert shapes == set(helpers.BUILD_SHAPES.values())
    assert swapped  # the right counts in the wrong rows are offered
    assert off  # and one row one out


def test_a_chart_round_must_be_a_build_chart_with_an_option_for_every_count():
    r = rounds.at_level(Mode.MAKE_TALLY, 0, 1)
    with pytest.raises(InvalidRound, match="only a chart to build"):
        check(r.model_copy(update={"mechanic": Mechanic.SELECT_ONE}))
    with pytest.raises(InvalidRound, match="only a chart to build"):
        check(r.model_copy(update={"chart": None}))
    with pytest.raises(InvalidRound, match="option for every set of counts"):
        check(r.model_copy(update={"options": r.options[:-1], "answer": r.answer}))
    wrong_ids = [o.model_copy(update={"id": f"x{i}"}) for i, o in enumerate(r.options)]  # as many, but not the counts
    with pytest.raises(InvalidRound, match="its id the counts in row order"):
        check(
            r.model_copy(update={"options": wrong_ids, "answer": f"x{int(r.answer)}"})
        )  # the tally's count is its index
    p = rounds.at_level(Mode.MAKE_PICTOGRAM, 0, 1)
    assert p.chart is not None
    same = p.chart.categories[0]
    with pytest.raises(InvalidRound, match="told apart"):
        check(p.model_copy(update={"chart": p.chart.model_copy(update={"categories": [same, same]})}))


def test_the_engine_offers_a_chart_its_whole_answer_set_so_a_guess_is_not_a_coin_toss():
    """The chance of a guess is what the engine, the simulated learners and the recorded attempts agree on (`RoundShape.options`)."""
    for mode in BUILDS:
        shape = model.SHAPE[mode]
        for level in range(len(rounds.TEMPLATES[mode].levels)):
            sizes = {len(rounds.at_level(mode, level, seed).options) for seed in range(20)}
            assert sizes == {shape.options(2, level)}  # every seed of a step offers as many as the engine counts
            assert shape.options(2, level) > 2
        # a round by hand has no step: the tally's most, the smallest pictogram (the highest chance of a guess)
        assert shape.options(2) == (31 if mode is Mode.MAKE_TALLY else 36)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.MAKE_PICTOGRAM, Mode.MAKE_TALLY])):
        yield


def test_a_chart_to_build_voices_none_of_its_possible_answers() -> None:
    """They are what the chart is judged by, never tiles: a build had asked for 413,868 of them."""
    for mode in BUILDS:
        r = rounds.at_level(mode, 0, 3).model_copy(update={"say_on_hover": True, "read_aloud": True})
        assert not {o.word for o in r.options} & set(voice.round_lines(r))
