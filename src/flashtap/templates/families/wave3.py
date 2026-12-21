"""Aggregated Track A Wave 3 native template generators and builders (141 modes)."""

from __future__ import annotations

from collections.abc import Callable

from strata_python.templates import Generator, RoundTemplate

from flashtap.mechanics import Mode
from flashtap.templates.families import wave3_choose_literacy, wave3_phonics, wave3_twins

WAVE3_GENERATORS: tuple[Generator, ...] = (
    *wave3_twins.GENERATORS,
    *wave3_choose_literacy.GENERATORS,
    *wave3_phonics.GENERATORS,
)

WAVE3_BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    **wave3_twins.BUILDERS,
    **wave3_choose_literacy.BUILDERS,
    **wave3_phonics.BUILDERS,
}

__all__ = ["WAVE3_BUILDERS", "WAVE3_GENERATORS"]
