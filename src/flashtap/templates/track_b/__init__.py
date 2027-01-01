"""Track B brand-new native `Generator`s for unserved curriculum skills (zero templates in Git)."""

from __future__ import annotations

from strata_python.templates import Generator

from flashtap.templates.track_b.early_maths import (
    LastNumberGenerator,
    OneToOneGenerator,
    VerbalDirectionGenerator,
)
from flashtap.templates.track_b.first_letters import LettersForSoundGenerator, LetterShapesGenerator
from flashtap.templates.track_b.literacy import (
    ClusterDecodeGenerator,
    GraphemeSoundGenerator,
    MirrorLettersGenerator,
    SentenceReadGenerator,
)
from flashtap.templates.track_b.science import ScienceClassifyGenerator

TRACK_B_GENERATORS: tuple[Generator, ...] = (
    ClusterDecodeGenerator(),
    SentenceReadGenerator(),
    MirrorLettersGenerator(),
    GraphemeSoundGenerator(),
    LetterShapesGenerator(),
    LettersForSoundGenerator(),
    LastNumberGenerator(),
    OneToOneGenerator(),
    VerbalDirectionGenerator(),
    ScienceClassifyGenerator(),
)

__all__ = ["TRACK_B_GENERATORS"]
