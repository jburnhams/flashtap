"""Aggregated Track A Wave 2 native template generators and builders (82 modes)."""

from __future__ import annotations

from collections.abc import Callable

from strata_python.templates import Generator, RoundTemplate

from flashtap.mechanics import Mode
from flashtap.templates.families import (
    charts_dates_timekeeping,
    fractions_measures_space,
    maths_early_place,
    robot_audio_mirror_rhythm,
)

WAVE2_GENERATORS: tuple[Generator, ...] = (
    *robot_audio_mirror_rhythm.GENERATORS,
    *charts_dates_timekeeping.GENERATORS,
    *fractions_measures_space.GENERATORS,
    *maths_early_place.GENERATORS,
)

WAVE2_BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    **robot_audio_mirror_rhythm.BUILDERS,
    **charts_dates_timekeeping.BUILDERS,
    **fractions_measures_space.BUILDERS,
    **maths_early_place.BUILDERS,
}

__all__ = ["WAVE2_BUILDERS", "WAVE2_GENERATORS"]
