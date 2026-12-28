"""`flashtap.chart_build` with a guess: said before a tally, and compared with a made one."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import BuiltRound, Step, VerificationContext, Wording

from flashtap.templates.registry import default_registry

GENERATOR = default_registry().get("flashtap.chart_build", 1)
STEP = Step(label="guess", scaffolding="independent")


def _build(params: dict[str, object], seed: int) -> BuiltRound:
    parsed = GENERATOR.ParamsModel.model_validate(params)
    rng = random.Random(seed)
    return GENERATOR.generate(VerificationContext(), parsed, GENERATOR.DataModel(), Wording(), STEP, rng)


def test_the_tally_and_the_guess_decide_the_right_answer() -> None:
    seen_answers: set[str] = set()
    for seed in range(200):
        built = _build({"kind": "compare"}, seed)
        count = (built.stimulus or {})["display"]["count"]
        guess = int(built.prompt.split()[2].rstrip("."))
        expected = "more" if count > guess else "fewer" if count < guess else "same"
        seen_answers.add(expected)
        assert guess >= 1
        assert built.answer == expected
        assert GENERATOR.check(built.key, {"option_id": expected}).correct
        assert not GENERATOR.check(built.key, {"option_id": "invalid"}).correct
    assert seen_answers == {"more", "fewer", "same"}


def test_a_predicted_tally_says_the_guess_and_still_marks_the_count() -> None:
    built = _build({"kind": "tally", "predicted": True}, 3)
    assert built.prompt.startswith("We guessed ")
    assert GENERATOR.check(built.key, {"counts": built.key["target_counts"]}).correct
    with pytest.raises(ValidationError):
        GENERATOR.ParamsModel.model_validate({"kind": "pictogram", "predicted": True})
