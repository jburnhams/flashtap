"""Aggregated Track A native template generators (zero templates or builders in Git)."""

from __future__ import annotations

from strata_python.templates import Generator

from flashtap.templates.families import (
    builds_mirrors_rhythm,
    charts_dates_timekeeping,
    clocks,
    experiments_paints,
    fractions_measures_space,
    maps_cycles,
    maths_early_place,
    overlays,
    robot_audio_mirror_rhythm,
    sound_reading,
    spelling_patterns,
    wave3_choose_literacy,
    wave3_phonics,
)

ALL_GENERATORS: tuple[Generator, ...] = (
    *maps_cycles.GENERATORS,
    *clocks.GENERATORS,
    *experiments_paints.GENERATORS,
    *builds_mirrors_rhythm.GENERATORS,
    *robot_audio_mirror_rhythm.GENERATORS,
    *charts_dates_timekeeping.GENERATORS,
    *fractions_measures_space.GENERATORS,
    *maths_early_place.GENERATORS,
    *wave3_choose_literacy.GENERATORS,
    *wave3_phonics.GENERATORS,
    *spelling_patterns.GENERATORS,
    *sound_reading.GENERATORS,
    *overlays.GENERATORS,
)

__all__ = ["ALL_GENERATORS"]
