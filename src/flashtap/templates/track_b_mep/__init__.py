"""Track B Part 2: registration of `strata_python.maths` (`strata.maths.*@1`) generators (zero templates in Git)."""

from __future__ import annotations

from strata_python.maths import MATHS_GENERATORS as SHARED_GENERATORS
from strata_python.maths.rubric_marker import RubricMarkerGenerator
from strata_python.maths.spoken_answer import SpokenAnswerGenerator
from strata_python.templates import GeneratorRegistry

from flashtap.templates.judge import flashtap_judge

MATHS_GENERATORS = SHARED_GENERATORS


class _SpokenAnswer(SpokenAnswerGenerator):
    """Says its authored turns give one answer whatever the seed, or verification wants three. strata-python does this
    itself from 1.0.30: drop this class when the pin gets there."""

    def expected_cardinality(self, params: object, data: object, step: object) -> int:
        return 1


def register_mep_generators(registry: GeneratorRegistry) -> None:
    """Register all `strata.maths.*@1` generators on `registry`, the two that mark words with the judge."""
    judged = {g.ref: g(flashtap_judge()) for g in (RubricMarkerGenerator, _SpokenAnswer)}
    for gen in MATHS_GENERATORS:
        registry.register(judged.get(gen.ref, gen))


__all__ = [
    "MATHS_GENERATORS",
    "register_mep_generators",
]
