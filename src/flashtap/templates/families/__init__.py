"""Aggregated Track A native template generators and builders (Wave 1 + Wave 2 + Wave 3 + Overlays)."""

from __future__ import annotations

from collections.abc import Callable

from strata_python.templates import Generator, RoundTemplate

from flashtap.mechanics import Mode
from flashtap.templates.families import builds_mirrors_rhythm, clocks, experiments_paints, maps_cycles, overlays
from flashtap.templates.families.wave2 import WAVE2_BUILDERS, WAVE2_GENERATORS
from flashtap.templates.families.wave3 import WAVE3_BUILDERS, WAVE3_GENERATORS

ALL_GENERATORS: tuple[Generator, ...] = (
    *maps_cycles.GENERATORS,
    *clocks.GENERATORS,
    *experiments_paints.GENERATORS,
    *builds_mirrors_rhythm.GENERATORS,
    *WAVE2_GENERATORS,
    *WAVE3_GENERATORS,
    *overlays.GENERATORS,
)

ALL_BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    **maps_cycles.BUILDERS,
    **clocks.BUILDERS,
    **experiments_paints.BUILDERS,
    **builds_mirrors_rhythm.BUILDERS,
    **WAVE2_BUILDERS,
    **WAVE3_BUILDERS,
    **overlays.STORY_BUILDERS,
}

LESSON_BUILDERS: dict[str, Callable[[], RoundTemplate]] = dict(overlays.LESSON_BUILDERS)

__all__ = ["ALL_BUILDERS", "ALL_GENERATORS", "LESSON_BUILDERS"]
