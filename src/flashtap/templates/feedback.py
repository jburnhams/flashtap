"""What a marked `strata.maths.*@1` board is told, on top of right or wrong.

Each family's sentences live in strata-python; this only finds the one that applies and puts it in the verdict's
shape, so a strata-react board reads it as it stands. Nothing here is sent before an answer has been marked.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from strata_python import manipulatives
from strata_python.exercises import Verdict
from strata_python.maths import coin_model, maths_feedback, part_whole, pattern_continue, word_problem_story
from strata_python.templates import Generator

__all__ = ["board_feedback"]


def _slots(found: list[tuple[Any, str]]) -> dict[str, Any]:
    """A `(status, message)` per row as the two lists a board reads."""
    return {"item_statuses": [s for s, _ in found], "item_messages": [m or None for _, m in found]}


def board_feedback(
    gen: Generator,
    key: Mapping[str, Any],
    stimulus: Mapping[str, Any],
    response: Mapping[str, Any],
    verdict: Verdict,
    attempt: int = 1,
) -> dict[str, Any]:
    """The extra fields of a check: any of `message`, `item_statuses`, `item_messages`, `highlight`, `demo` and
    `act_out`. Empty for a family with nothing more to say than the verdict.

    `attempt` counts the learner's checks of this round from 1: strata-python shows a `demo` (one right item) only from
    the second miss, and `act_out`, which tells the whole answer, is kept for then too."""
    own = getattr(gen, "board_feedback", None)
    if own is not None:
        return cast("dict[str, Any]", own(key, response, verdict, attempt))
    if not gen.ref.startswith("strata.maths."):
        return {}
    kind = str(stimulus.get("kind", ""))
    out: dict[str, Any] = dict(maths_feedback(kind, key, response, attempt) or {})
    offered = getattr(gen, "item_feedback", None)
    if offered is not None:
        items = offered(key, response)
        out["item_statuses"] = list(items.statuses)
        out["item_messages"] = list(items.messages)
    if verdict.correct:
        return out
    if kind == "manipulatives":
        out |= manipulatives.feedback(manipulatives.ManipulativesSpec.model_validate(key["spec"]), response)
    elif kind == "pattern_continue":
        out |= pattern_continue.feedback(pattern_continue.PatternContinueParams.model_validate(key["params"]), response)
    elif kind == "part_whole":
        out |= _slots(part_whole.feedback(part_whole.PartWholeParams.model_validate(key["item"]), response))
    elif kind == "coin_model":
        out |= _slots(coin_model.feedback(coin_model.CoinModelParams.model_validate(key["item"]), response))
    elif kind == "word_problem_story" and attempt > 1:
        story = word_problem_story.StoryParams.model_validate(key["item"])
        if (acted := word_problem_story.act_out(story, response)) is not None:
            out["act_out"] = acted
    return out
