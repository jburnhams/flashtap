"""Flashtap is tap only (the owner, 2026-12-29): a round asks a learner to show or learn knowledge and intelligence by
tapping, picking and simple placing. Nothing that needs exact timing, drawing or colouring by hand, a ruler or a cutting
tool, precise dragging or other dexterity, speaking or typing words (a countdown to remember or count is fine). What
needs those belongs in another app; the ones written before the rule are in learning-research `nonflashtap-rounds/`.

This refuses the generators and tasks that are known to break it. It cannot judge a new one: that is the writer's and the
reviewer's job (AGENTS.md, "Tap only").
"""

from collections.abc import Iterator, Mapping
from typing import Any, cast

from strata_python.templates import VerificationIssue

RULE = "Flashtap rounds are tap only (AGENTS.md, 'Tap only')"
GENERATORS = {
    "flashtap.beat_tap": "it times taps against a beat",
    "strata.maths.ruler": "it measures or draws with a ruler by hand",
    "strata.maths.spoken_answer": "it is answered by speaking",
    "strata.maths.mirror_fold": "it draws or cuts by hand",
    "strata.maths.draw_cut": "it draws or cuts by hand",
    "strata.maths.arrange_pieces": "it needs pieces dragged and turned into place",
}
KINDS = frozenset({"tap_beat"})  # built-in kinds that may not be put live
PEN_TASKS = frozenset({"colour", "place", "join", "containers", "clusters"})  # each can be done by tapping
MEASURE_TASKS = frozenset({"order", "match_tool", "steps"})


def _dicts(value: object) -> Iterator[Mapping[str, Any]]:
    if isinstance(value, Mapping):
        found = cast("Mapping[str, Any]", value)
        yield found
        for child in found.values():
            yield from _dicts(child)
    elif isinstance(value, list | tuple):
        for child in cast("list[object]", value):
            yield from _dicts(child)


def _reasons(spec: Mapping[str, Any]) -> Iterator[str]:
    generator = cast("Mapping[str, Any]", spec.get("generator") or {})
    ref = str(generator.get("ref", ""))
    if reason := GENERATORS.get(ref):
        yield reason
    base = cast("dict[str, Any]", generator.get("params") or {})
    steps = cast("list[Mapping[str, Any]]", spec.get("steps") or [])
    merged: list[dict[str, Any]] = [{**base, **cast("dict[str, Any]", s.get("params") or {})} for s in steps]
    everything = [*_dicts(generator), *(d for m in merged for d in _dicts(m))]
    if any(d.get("input") == "speech" for d in everything):
        yield "it is answered by speaking"
    if ref == "strata.maths.value_entry" and any(d.get("kind") == "number_words" for d in everything):
        yield "it is answered by typing words"
    if ref == "strata.maths.measure_compare" and any(m.get("task") not in MEASURE_TASKS for m in merged):
        yield f"its task must be one of {', '.join(sorted(MEASURE_TASKS))}: the others measure, cut or drag by hand"
    if ref == "strata.maths.pen_canvas":
        for params in merged:
            kinds: set[str] = {
                str(t.get("type"))
                for d in _dicts(params)
                for t in cast("list[Mapping[str, Any]]", d.get("tasks") or [])
            }
            if not kinds:
                kinds = {str(params.get("task", "any"))}
            if drawn := sorted(kinds - PEN_TASKS):
                yield f"the pen task {', '.join(drawn)} draws by hand"


def issues(spec: Mapping[str, Any]) -> list[VerificationIssue]:
    return [
        VerificationIssue(
            code="NOT_TAP_ONLY",
            severity="error",
            stage="references",
            path="/generator",
            message=f"{RULE}: {reason}.",
        )
        for reason in dict.fromkeys(_reasons(spec))
    ]
