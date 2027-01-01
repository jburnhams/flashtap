"""The params that keep a number round's steps small (docs/template-controls.md, "Number rounds that grow gently")."""

import hashlib
import json
import random
from typing import Any

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, VerificationContext, Wording

from flashtap import content, reviewkit, rounds
from flashtap import distractors as dx
from flashtap.engine import marks
from flashtap.mechanics import PLATE_HOLDS, BondDrawing, Mode
from flashtap.templates.domains import calculation, counting, even, place, position, structured
from flashtap.templates.families.maths_early_place import (
    ArrangementMathsParams,
    CalculationParams,
    CountingSequenceParams,
    EarlyQuantityParams,
    StructuredMathsParams,
)
from flashtap.templates.registry import default_registry
from tests import _synthetic as syn

SEEDS = range(300)


def _built(ref: str, params: dict[str, Any], choices: int = 3) -> list[Any]:
    gen = default_registry().get(ref, 1)
    step = Step(label="s", scaffolding="independent", choices=choices)
    p = gen.ParamsModel(**params)
    return [
        gen.generate(VerificationContext(), p, gen.DataModel(), Wording(), step, random.Random(seed)) for seed in SEEDS
    ]


def _digest(made: list[Any]) -> str:
    seen = [[r.prompt, r.stimulus, [[o.id, o.correct, o.distractor, o.feedback] for o in r.options]] for r in made]
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:16]


@pytest.mark.parametrize("variant", ["add", "take_away"])
@pytest.mark.parametrize("top", [1, 3])
def test_a_sum_is_kept_as_small_as_its_step_says(variant: str, top: int) -> None:
    wholes: set[int] = set()
    for r in _built(
        "flashtap.calculation", {"variant": variant, "top": top, "fair": True, "most": 7, "most_second": 2}
    ):
        a, _, b, *_ = r.prompt.split()
        whole = int(a) + int(b) if variant == "add" else int(a)
        assert whole <= 7
        assert int(b) <= 2
        assert sum(o.correct for o in r.options) == 1
        assert len(r.options) == 3
        wholes.add(whole)
    assert max(wholes) == 7


@pytest.mark.parametrize(("top", "most", "largest"), [(calculation.DOUBLE_PICTURES, 6, 6), (None, 12, 12), (1, 20, 10)])
def test_doubles_start_as_small_as_the_step_says(top: int | None, most: int, largest: int) -> None:
    rounds_made = _built("flashtap.calculation", {"variant": "doubles", "top": top, "fair": True, "most": most})
    assert {int(o.label) for r in rounds_made for o in r.options if o.correct} == set(range(2, largest + 1, 2))
    assert all(len(r.options) == 3 for r in rounds_made)


def test_adding_in_place_of_taking_away_is_still_a_tile() -> None:
    """The sum is often far over what is left, past the near numbers, and is the mistake the round is there to see."""
    found = [calculation.take_away(random.Random(s), 3, calculation.NUMERALS_TO_20, fair=True) for s in SEEDS]
    sums = [(b, o) for b in found for o in b.options if o.distractor == dx.WRONG_OPERATION]
    assert any(int(o.picture) - int(next(x.picture for x in b.options if x.correct)) > 5 for b, o in sums)


def test_a_step_is_never_made_bigger_than_its_own_limit() -> None:
    sums = [calculation.add(random.Random(s), 3, calculation.PICTURES_TO_5, most=20) for s in SEEDS]
    assert max(int(o.picture) for b in sums for o in b.options if o.correct) == 5


@pytest.mark.parametrize(
    ("top", "step", "most", "largest"), [(1, 2, 8, 8), (2, 5, 25, 25), (2, 5, 8, 20), (0, 10, 49, 40)]
)
def test_counting_in_a_new_step_starts_small(top: int, step: int, most: int, largest: int) -> None:
    for r in _built("flashtap.counting_sequence", {"variant": "count_steps", "top": top, "fair": True, "most": most}):
        right = next(o for o in r.options if o.correct)
        run = [int(x) for x in r.stimulus["run"] if str(x).isdigit()]
        assert max([*run, int(right.label)]) <= largest
        assert len(r.options) == 3
        assert all(int(o.label) % step == 0 for o in r.options)
        assert " back " not in r.prompt


def test_counting_back_can_have_a_step_of_its_own() -> None:
    for seed in SEEDS:
        back = counting.count_steps(random.Random(seed), 3, 1, most=12, back=True)
        assert back.prompt.startswith("Count back in")
        known = [int(x) for x in back.run if x.isdigit()]
        assert known == sorted(known, reverse=True)
    assert not any("back" in counting.count_steps(random.Random(s), 3, back=False).prompt for s in SEEDS)


def test_counting_on_can_start_with_what_comes_next_to_20() -> None:
    """Across a ten to 30 with the gap anywhere was the first step: here only the next number is asked for, to 20."""
    params = {"variant": "count_on", "top": 0, "fair": True, "most": 20, "at_end": True}
    places = [0, 0, 0]
    answers: set[int] = set()
    for r in _built("flashtap.counting_sequence", params):
        right = next(o for o in r.options if o.correct)
        run = r.stimulus["run"]
        assert run[-1] == "?"
        assert [int(x) for x in run[:-1]] == list(range(int(right.label) - 4, int(right.label)))
        assert int(right.label) <= 20
        answers.add(int(right.label))
        places[sorted(r.options, key=lambda o: int(o.label)).index(right)] += 1
    assert max(places) < len(SEEDS) * 0.43, places
    assert answers == set(range(5, 21))  # any run there is: across a ten it was 20 half the time, or 11 to 13


@pytest.mark.parametrize("fair", [True, False])
def test_a_bigger_whole_can_have_a_small_missing_part(fair: bool) -> None:
    answers = {int(structured.number_bond(random.Random(s), 3, 13, fair=fair, most_part=3).answer) for s in SEEDS}
    assert answers == ({1, 2, 3} if fair else {0, 1, 2, 3})
    gen = default_registry().get("flashtap.structured_maths", 1)
    params = StructuredMathsParams(variant="number_bond", top=13, fair=fair, most_part=3)
    step = Step(label="s", scaffolding="independent", choices=3)
    assert gen.expected_cardinality(params, gen.DataModel(), step) == len(answers)


@pytest.mark.parametrize(
    ("ref", "params"),
    [
        ("structured_maths", {"variant": "number_bond", "top": 10}),
        ("structured_maths", {"variant": "number_bond", "top": 20}),
        ("structured_maths", {"variant": "ten_frame", "top": 10}),
        ("calculation", {"variant": "bonds_10", "only_ten": True}),
        ("calculation", {"variant": "doubles"}),
        # The answers of these sit at the low end of their range, so the smallest tile won most often.
        ("calculation", {"variant": "bonds_5", "top": 0}),
        ("calculation", {"variant": "take_away", "top": 0}),
        ("calculation", {"variant": "add", "top": 0}),
        ("counting_sequence", {"variant": "count_on", "top": 0, "most": 20, "at_end": True}),
        ("counting_sequence", {"variant": "count_steps", "top": 1}),
    ],
)
def test_no_place_among_the_tiles_wins(ref: str, params: dict[str, Any]) -> None:
    places = [0, 0, 0]
    for r in _built(f"flashtap.{ref}", {**params, "fair": True}):
        places[sorted(r.options, key=lambda o: int(o.label)).index(next(o for o in r.options if o.correct))] += 1
    assert max(places) < len(SEEDS) * 0.43, places  # a third each, and room for 300 draws to stray


@pytest.mark.parametrize(("top", "most"), [(0, 50), (1, 10), (2, 25)])
def test_a_short_count_in_steps_has_no_winning_tile(top: int, most: int) -> None:
    """Its run nearly fills the numbers there are, so two can never be under the answer: one is, as often as none."""
    places = [0, 0]
    for r in _built("flashtap.counting_sequence", {"variant": "count_steps", "top": top, "most": most, "fair": True}):
        places[sorted(r.options, key=lambda o: int(o.label)).index(next(o for o in r.options if o.correct))] += 1
    assert max(places) < len(SEEDS) * 0.6, places


@pytest.mark.parametrize("queue", [3, 4, 5, 7])
def test_how_many_between_has_no_winning_tile_of_two(queue: int) -> None:
    """Both mistakes of counting the ends are over the answer, so it was the smaller tile every time."""
    small = sum(even.place(position.how_many_between(random.Random(s), 2, queue)) == 0 for s in SEEDS)
    assert len(SEEDS) * 0.4 < small < len(SEEDS) * 0.6


def test_none_at_all_is_an_empty_plate() -> None:
    seen: set[int] = set()
    for r in _built("flashtap.early_quantity", {"variant": "count_none", "top": 3, "plate": True}, choices=2):
        assert r.prompt == "How many are on the plate?"
        assert "drawing" not in r.stimulus
        items = r.stimulus["display"]["items"]
        assert r.stimulus["display"]["kind"] == "plate"
        assert len(set(items)) <= 1
        assert next(o.label for o in r.options if o.correct) == str(len(items))
        seen.add(len(items))
    assert seen == {0, 1, 2, 3}


# The first rounds of each changed builder with no new param, as they were before the params came (0.149.0).
BEFORE: dict[tuple[str, str, int | None], str] = {
    ("flashtap.calculation", "add", 0): "05e8f5fb534d675a",
    ("flashtap.calculation", "add", 1): "21c1e4e763b02535",
    ("flashtap.calculation", "add", 3): "f61dff047bb9408e",
    ("flashtap.calculation", "take_away", 0): "37b2cecd87a06caf",
    ("flashtap.calculation", "take_away", 1): "2db76dc5856d8b8a",
    ("flashtap.calculation", "take_away", 3): "fdedeefc53c07327",
    ("flashtap.calculation", "doubles", None): "2e290f5abefe619c",
    ("flashtap.calculation", "bonds_10", None): "5d54bc6790cef6d6",
    ("flashtap.counting_sequence", "count_steps", 1): "10ce9b9160ddb7a0",
    ("flashtap.counting_sequence", "count_steps", None): "1230c9ddc5b3a9c5",
    ("flashtap.counting_sequence", "count_on", 0): "6d8374532281d612",
    ("flashtap.counting_sequence", "count_on", None): "d00a6176ea770172",
    ("flashtap.structured_maths", "number_bond", 10): "89948b5e4a88d1d5",
    ("flashtap.structured_maths", "ten_frame", 10): "c7ee7e6bf7bdfe34",
    ("flashtap.early_quantity", "count_none", 5): "86a030a301de582e",
}


@pytest.mark.parametrize(("ref", "variant", "top"), list(BEFORE))
def test_with_no_new_param_every_seed_builds_as_it_did(ref: str, variant: str, top: int | None) -> None:
    rounds_made = _built(ref, {"variant": variant, "top": top})
    assert _digest(rounds_made) == BEFORE[ref, variant, top]


@pytest.mark.parametrize(
    ("model", "params", "why"),
    [
        (CalculationParams, {"variant": "odd_even", "most": 5}, "takes no `most`"),
        (CalculationParams, {"variant": "doubles", "most_second": 5}, "takes no `most_second`"),
        (CountingSequenceParams, {"variant": "count_on", "back": False}, "takes no `back`"),
        (CountingSequenceParams, {"variant": "next_number", "most": 20}, "takes no `most`"),
        (StructuredMathsParams, {"variant": "ten_frame", "most_part": 2}, "takes no `most_part`"),
        (CountingSequenceParams, {"variant": "count_steps", "top": 1, "at_end": True}, "takes no `at_end`"),
        (CountingSequenceParams, {"variant": "count_on", "at_end": True}, "at_end needs a top"),
        (CountingSequenceParams, {"variant": "count_on", "top": 0, "most": 15}, "whole tens from 20"),
        (ArrangementMathsParams, {"variant": "order", "choices": 3, "least": 2}, "takes no `least`"),
        (ArrangementMathsParams, {"variant": "give", "choices": 3, "least": 6}, "more than the most"),
        (EarlyQuantityParams, {"variant": "five_and", "plate": True}, "takes no `plate`"),
        (EarlyQuantityParams, {"variant": "count_none", "plate": True}, "plate needs a top"),
        (EarlyQuantityParams, {"variant": "count_none", "plate": True, "top": PLATE_HOLDS + 1}, "plate needs a top"),
        (EarlyQuantityParams, {"variant": "count_none", "plate": True, "top": 0}, "plate needs a top"),
    ],
)
def test_a_param_is_refused_where_it_does_nothing(model: Any, params: dict[str, Any], why: str) -> None:
    with pytest.raises(ValidationError, match=why):
        model(**params)


def test_giving_up_to_ten_can_ask_for_eight_or_more() -> None:
    asked = {place.give(random.Random(s), 3, 10, least=8).places[0].holds for s in range(60)}
    assert asked == {8, 9, 10}


def test_the_kit_names_the_easier_kind_a_kind_follows() -> None:
    assert reviewkit._follows("part_whole") == {
        "id": "number_bond",
        "name": rounds.TEMPLATES[Mode.NUMBER_BOND].name,
        "description": rounds.TEMPLATES[Mode.NUMBER_BOND].description,
        "right_answers_first": marks.FOLLOWS_RIGHT,
    }
    assert reviewkit._follows("counting") is None
    own = reviewkit._follows("counting", {"follows": "my_template"})
    assert own is not None
    assert own["name"] == "my_template"
    spec = syn.synthetic_mode_template(Mode.NEXT_TO, "flashtap.row_position", params={"kind": "how_many_between"})
    summary = content.summarise(content.load(), {})
    spec = spec.model_copy(update={"extensions": {"follows": "number_bond"}})
    assert reviewkit.template_dossier(spec, 1, summary)["follows"]["id"] == "number_bond"


def test_a_fair_number_bond_says_the_part_it_shows_and_the_whole_fact_at_the_end() -> None:
    """A reviewer heard only the whole, and after the last miss only "It was 2."."""
    for seed in range(20):
        round_ = structured.number_bond(random.Random(seed), 4, 5, fair=True)
        drawing = round_.drawing
        assert isinstance(drawing, BondDrawing)
        known = next(p for p in drawing.parts if p is not None)
        assert round_.prompt == f"{known} and how many make {drawing.whole}?"
        right = next(o for o in round_.options if o.correct)
        assert int(right.word) + known == drawing.whole
        fact = f"{counting.word(int(right.word)).capitalize()} and {counting.word(known)} make {counting.word(5)}."
        assert (right.feedback, right.reveal) == (f"Yes! {fact}", f"It was {right.word}. {fact}")


def test_a_fair_ten_frame_of_one_says_there_is_one_counter() -> None:
    made = [structured.ten_frame_count(random.Random(s), 3, 3, fair=True) for s in range(60)]
    assert {next(o.feedback for o in r.options if o.correct) for r in made if r.answer == "1"} == {
        "Yes! There is one counter."
    }
