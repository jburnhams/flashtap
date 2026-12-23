"""Track B Part 2: registration of `strata_python.maths` (`strata.maths.*@1`) generators (zero templates in Git)."""

from __future__ import annotations

from strata_python.maths import MATHS_GENERATORS
from strata_python.maths.rubric_marker import RubricMarkerGenerator
from strata_python.templates import GeneratorRegistry

from flashtap.templates.judge import flashtap_judge


def register_mep_generators(registry: GeneratorRegistry) -> None:
    """Register all 45 `strata.maths.*@1` generators on `registry`, the rubric marker with its judge."""
    for gen in MATHS_GENERATORS:
        registry.register(RubricMarkerGenerator(flashtap_judge()) if gen.ref == RubricMarkerGenerator.ref else gen)


__all__ = [
    "MATHS_GENERATORS",
    "register_mep_generators",
]
