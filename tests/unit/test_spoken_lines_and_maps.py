"""Lines a learner hears that agents reported: quoted answers, nudges, unknown pool names and map names."""

import random
from types import SimpleNamespace
from typing import Any

import pytest
from strata_python.templates import EmptyModel, Step, VerificationContext, Wording

from flashtap.templates import nudges
from flashtap.templates.api import ANSWER_WARNING, answer_in_question
from flashtap.templates.authored_choice import AuthoredChoiceGenerator, AuthoredChoiceParams
from flashtap.templates.families.maps_cycles import HotspotMapGenerator, HotspotMapParams, _which_noun  # pyright: ignore[reportPrivateUsage]
from flashtap.templates.registry import PoolPickGenerator, PoolPickParams

STEP = Step(label="x", scaffolding="supported")


def _choice(**params: Any) -> list[str]:
    gen = AuthoredChoiceGenerator()
    built = gen.generate(
        VerificationContext(), AuthoredChoiceParams(**params), EmptyModel(), Wording(), STEP, random.Random(1)
    )
    return [o.feedback for o in sorted(built.options, key=lambda o: not o.correct)]


def test_answers_are_quoted() -> None:
    right, wrong = _choice(
        question="What is aren't short for?", answer="are not", others=("do not",), why="Yes. aren't is are not."
    )
    assert right == "“are not” is right. Aren't is are not."
    assert wrong.startswith("“do not” is not right. ")


def test_sentences_and_said_forms() -> None:
    right, wrong = _choice(
        question="Which is a question?", answer="Can we go?", others=("|||||",), said={"|||||": "five lines"}
    )
    assert right == "Yes, that is right: Can we go?"
    assert wrong.startswith("“five lines” is not right. ")
    with pytest.raises(ValueError, match="`said`"):
        AuthoredChoiceParams(question="q", answer="a", others=("b",), said={"c": "d"})


def test_answer_in_question_is_advice() -> None:
    spec = {
        "generator": {"ref": "flashtap.authored_choice@1", "params": {"others": ["dog"]}},
        "steps": [{"params": {"question": "Which word is cat?", "answer": "cat"}}],
    }
    issue = answer_in_question(spec)
    assert issue is not None
    assert issue.code == ANSWER_WARNING
    spec["steps"] = [{"params": {"question": "Is a cat or a dog bigger?", "answer": "dog", "others": ["cat"]}}]
    assert answer_in_question(spec) is None


@pytest.mark.parametrize(
    "kind", ["how_full", "long_or_short", "quick_dots", "predict_float", "hear_higher", "hear_louder"]
)
def test_kinds_have_their_own_nudge(kind: str) -> None:
    option = SimpleNamespace(correct=False, feedback="No, look again.", distractor=None)
    nudge = nudges.NUDGES.get(kind) or nudges.VARIANT_NUDGES[kind]
    assert nudge != nudges.DEFAULT
    assert nudges._wrong_line(option, "Which?", nudge).endswith(nudge)  # pyright: ignore[reportPrivateUsage]


def test_unknown_pool_and_distractor_name_the_known_ones() -> None:
    gen = PoolPickGenerator()
    for params, listed in (
        (PoolPickParams(pool="zzz"), "one_category"),
        (PoolPickParams(pool="one_category", distractor="zzz"), "wrong_way"),
    ):
        with pytest.raises(ValueError, match=listed):
            gen.generate(VerificationContext(), params, EmptyModel(), Wording(), STEP, random.Random(1))


def _map(step: Step | None = None, seed: int = 1, **params: Any) -> Any:
    return HotspotMapGenerator().generate(
        VerificationContext(),
        HotspotMapParams(**params),
        EmptyModel(),
        Wording(),
        step or STEP,
        random.Random(seed),
    )


def test_australia_and_the_noun_of_a_which_round() -> None:
    for seed in range(40):
        built = _map(seed=seed, map_id="world", variant="find")
        assert "Oceania" not in built.prompt
        assert "Oceania" not in {o.label for o in built.options}
        assert _map(seed=seed, map_id="world", variant="which").prompt == "Which of these is a continent?"
    with pytest.raises(ValueError, match="continent"):
        _map(map_id="world", variant="which", noun="ocean")


def test_a_heard_find_does_not_print_the_name() -> None:
    step = Step.model_validate({"label": "x", "scaffolding": "supported", "aids": {"hide_cue": True}})
    built = _map(step, map_id="uk", variant="find")
    target = next(o for o in built.options if o.correct)
    assert built.prompt == "Listen, then find it on the map."
    assert target.label in built.say


def test_punctuation_tiles_keep_a_name() -> None:
    right, wrong = _choice(question="Which is a comma?", answer=",", others=(";",))
    assert right == "“,” is right."
    assert wrong.startswith("“;” is not right.")


@pytest.mark.parametrize(
    "spec",
    [
        {"steps": [{"params": 1}]},
        {"steps": [{"params": {"one_of": 1}}]},
        {"steps": [{"params": {"question": "cat?", "answer": "cat", "others": 1}}]},
    ],
)
def test_answer_in_question_leaves_malformed_drafts_to_the_schema(spec: dict[str, Any]) -> None:
    assert answer_in_question({"generator": {"ref": "flashtap.authored_choice@1"}, **spec}) is None


def test_said_never_changes_what_a_tile_prints() -> None:
    params = AuthoredChoiceParams(question="Which?", answer="|||||", others=("||",), said={"|||||": "five lines"})
    built = AuthoredChoiceGenerator().generate(
        VerificationContext(), params, EmptyModel(), Wording(), STEP, random.Random(1)
    )
    assert all(o.word == o.label for o in built.options)


def test_the_uk_map_asks_for_a_country_in_the_uk() -> None:
    assert _which_noun("uk", "") == "a country in the UK"
