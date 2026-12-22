"""The judge of `explain` rubric questions."""

from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Any, cast

import pytest
from strata_python.maths.rubric_marker import RubricMarkerGenerator, RubricMarkerParams
from strata_python.templates.model import EmptyModel, Wording

from flashtap.templates import default_registry
from flashtap.templates.judge import remembering


def test_the_rubric_marker_has_a_judge() -> None:
    judge = getattr(default_registry().get("strata.maths.rubric_marker", 1), "judge", None)
    assert getattr(judge, "__qualname__", "") == "remembering.<locals>.ask"


def test_a_reply_is_kept_and_a_failure_asked_again(tmp_path: Path) -> None:
    calls: list[str] = []
    replies: list[object] = [None, "  ", {"criteria": []}]

    def judge(prompt: str, schema: dict[str, Any]) -> object:
        calls.append(prompt)
        return replies.pop(0)

    for _ in range(2):
        with pytest.raises(LookupError):
            remembering(judge, lambda: tmp_path)("why", {})
    assert remembering(judge, lambda: tmp_path)("why", {}) == {"criteria": []}
    # A second judge (the server restarted) reads the same reply, and a stale one is pruned when another is kept.
    assert remembering(judge, lambda: tmp_path)("why", {}) == {"criteria": []}
    assert calls == ["why"] * 3
    kept = next(tmp_path.glob("*.json"))
    kept.write_text('{"crit', encoding="utf-8")  # torn: asked again rather than raising
    assert remembering(lambda p, s: {"criteria": []}, lambda: tmp_path)("why", {}) == {"criteria": []}
    os.utime(kept, (0, 0))
    remembering(lambda p, s: "{}", lambda: tmp_path)("another", {})
    assert not kept.exists()


def test_an_explanation_is_judged_the_same_on_check_and_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    reply: dict[str, object] = {"criteria": [{"id": "c1", "met": True, "quote": "five plates"}]}

    def judge(prompt: str, schema: dict[str, Any]) -> object:
        calls.append(prompt)
        return reply

    params = RubricMarkerParams.model_validate(
        {
            "rubric": {
                "prompt": "Why will one child have no napkin?",
                "mode": "explain",
                "rubric": {
                    "criteria": [{"id": "c1", "text": "says there are five plates"}],
                    "pass": "all",
                    "examples": {
                        "pass": ["five plates", "there are five plates", "I count five plates"],
                        "fail": ["yes", "because", "they are white"],
                    },
                },
            }
        }
    )
    gen = RubricMarkerGenerator(remembering(judge, lambda: tmp_path))
    built = gen.generate(cast("Any", None), params, EmptyModel(), Wording(), cast("Any", None), random.Random(1))
    answer = {"input": "text", "text": "five plates"}
    assert gen.check(built.key, answer).correct
    assert RubricMarkerGenerator(remembering(judge, lambda: tmp_path)).check(built.key, answer).correct
    assert len(calls) == 1
    down = RubricMarkerGenerator(remembering(lambda p, s: None, lambda: tmp_path))
    assert down.check(built.key, {"input": "text", "text": "five cups"}).reason == "answered"
