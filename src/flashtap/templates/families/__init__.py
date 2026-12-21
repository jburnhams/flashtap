"""Aggregated Track A native template generators and builders."""

from __future__ import annotations

from collections.abc import Callable

from strata_python.templates import Generator, RoundTemplate

from flashtap.mechanics import Mode
from flashtap.templates.families import builds_mirrors_rhythm, clocks, experiments_paints, maps_cycles

ALL_GENERATORS: tuple[Generator, ...] = (
    *maps_cycles.GENERATORS,
    *clocks.GENERATORS,
    *experiments_paints.GENERATORS,
    *builds_mirrors_rhythm.GENERATORS,
)

ALL_BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    **maps_cycles.BUILDERS,
    **clocks.BUILDERS,
    **experiments_paints.BUILDERS,
    **builds_mirrors_rhythm.BUILDERS,
}

__all__ = ["ALL_BUILDERS", "ALL_GENERATORS"]
