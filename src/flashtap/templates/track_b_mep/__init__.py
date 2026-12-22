"""Track B Part 2: registration of `strata_python.maths` (`strata.maths.*@1`) generators (zero templates in Git)."""

from __future__ import annotations

from strata_python.maths import MATHS_GENERATORS, register_maths_generators
from strata_python.templates import GeneratorRegistry


def register_mep_generators(registry: GeneratorRegistry) -> None:
    """Register all 21 `strata.maths.*@1` generators on `registry`."""
    register_maths_generators(registry)


__all__ = [
    "MATHS_GENERATORS",
    "register_mep_generators",
]
