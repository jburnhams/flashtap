"""What a marked picture board is told (`flashtap.templates.feedback`), and what of an answer is logged."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.maths import maths_feedback
from strata_python.templates import RoundTemplate, Step
from strata_python.templates.store import TemplateStore

from flashtap.learners import db as learner_db
from flashtap.learners import models, store
from flashtap.templates import api as templates_api
from flashtap.templates import build_verification_context, default_registry
from flashtap.templates.runtime import TemplateCheckIn, build_template_round, built_round_to_api
from tests import _synthetic as syn

TEMPLATES = {
    t.id.removeprefix("syn_"): t
    for t in syn.synthetic_templates_for_all_generators()
    if t.generator.ref.startswith("strata.maths.")
}


def _checked(tid: str, params: dict[str, object], response: dict[str, Any], attempt: int = 1) -> dict[str, Any]:
    """One step of `tid` with `params`, built and marked as the API does it, without a database."""
    from flashtap.templates.feedback import board_feedback

    spec = TEMPLATES[tid]
    reg = default_registry()
    gen = reg.get(spec.generator.ref, spec.generator.version)
    import random

    step = Step(label="one", scaffolding="supported", params=params)
    built = gen.generate(
        build_verification_context(),
        gen.ParamsModel.model_validate(params),
        gen.DataModel(),
        spec.wording,
        step,
        random.Random(3),
    )
    verdict = gen.check(built.key, response)
    assert not verdict.correct
    return board_feedback(gen, built.key, built.stimulus, response, verdict, attempt)


def test_maths_feedback_gives_the_family_sentence() -> None:
    out = _checked("number_line_marking", {"task": "mark"}, {"marks": []})
    assert out["message"] == "Count the steps from 0."
    assert maths_feedback("number_pyramid", {}, {}) is None  # a family with no sentences of its own says nothing


def test_item_feedback_marks_each_slot() -> None:
    out = _checked("equation_from_picture", {"mode": "fixed"}, {"sentences": [["9", "+", "9", "=", "1"]]})
    assert out["item_statuses"][0] == "wrong"
    assert out["item_messages"][0]


@pytest.mark.parametrize(
    ("tid", "params", "response"),
    [
        ("manipulatives", {"variant": "top_up"}, {"zones": {"z": {}}}),
        ("pattern_continue", {"level": 1}, {"rows": [["zzz"]]}),
        ("part_whole", {"mode": "complement"}, {"rows": [[99, 99]]}),
        ("coin_model", {"task": "group"}, {"groups": [[]]}),
    ],
)
def test_families_with_their_own_board_feedback(tid: str, params: dict[str, object], response: dict[str, Any]) -> None:
    assert "item_statuses" in _checked(tid, params, response)


def test_a_story_is_acted_out_only_from_the_second_miss() -> None:
    params: dict[str, object] = {"kind": "join", "level": "reception"}
    response = {"steps": {"s1": {"answer": 99}}}
    assert "act_out" not in _checked("word_problem_story", params, response, attempt=1)
    acted = _checked("word_problem_story", params, response, attempt=2)["act_out"]
    assert acted["acts"][0]["total"] >= 0


def test_check_endpoint_carries_the_feedback_and_open_calendar_answers_are_not_logged() -> None:
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            templates = TemplateStore(eng, models.TEMPLATES)
            templates.save_version(TEMPLATES["number_line_marking"], author="human", note="test")
            out = templates_api.check_response(
                eng, "syn_number_line_marking", TemplateCheckIn(level=0, seed=7, response={"marks": []})
            )
            assert out.message == "Count the steps from 0."

            # An authored open question: what was said is about the learner, so only that something was said is kept.
            base = TEMPLATES["calendar_days"]
            question = {"op": "own_month", "own": "birth_month"}
            steps = (base.steps[0].model_copy(update={"params": {"question": question}}),)
            spec: RoundTemplate = base.model_copy(update={"id": "calendar_own", "steps": steps})
            templates.save_version(spec, author="human", note="test")
            built = build_template_round(eng, "calendar_own", level=0, seed=1)
            at = datetime.now(UTC)
            with Session(eng) as db:
                learner = store.add_learner(db, "Fox")
                attempt = store.AttemptIn(
                    event_id="00000000-0000-0000-0000-000000000001",
                    learner_id=learner.id,
                    session_id="00000000-0000-0000-0000-000000000002",
                    mode="calendar_own",
                    version=1,
                    choices=built.choices,
                    seed=1,
                    level=0,
                    asked="calendar_own",
                    presented_at=at,
                    answered_at=at,
                    first_answer=store.FirstAnswer(response={"answer": "May", "events": [{"type": "pick"}]}),
                    tries=1,
                    outcome="left",
                )
                assert not store.record(db, attempt).duplicate
                assert store.record(db, attempt).duplicate  # the retry matches the redacted row
                row = db.get(models.Attempt, "00000000-0000-0000-0000-000000000001")
                assert row is not None
                assert row.first_answer["response"] == {"answer": None, "answered": True, "events": []}
                assert row.first_answer["redacted"] is True
        finally:
            eng.dispose()


def test_a_maths_round_is_sent_without_its_answer() -> None:
    spec = TEMPLATES["word_problem_story"]
    built = build_template_round(None, spec.id, level=0, seed=3, spec_override=spec)
    assert built.built.answer  # the generator does state one
    assert built_round_to_api(built).answer is None
