"""Track B brand-new native `Generator`s and DB-backed `RoundTemplate`s for unserved curriculum skills."""

from __future__ import annotations

from sqlalchemy.engine import Engine
from strata_python.templates import Generator, RoundTemplate
from strata_python.templates.store import TemplateStore

from flashtap.learners import models
from flashtap.templates.track_b.early_maths import (
    LastNumberGenerator,
    OneToOneGenerator,
    VerbalDirectionGenerator,
    build_early_maths_templates,
)
from flashtap.templates.track_b.literacy import (
    ClusterDecodeGenerator,
    GraphemeSoundGenerator,
    MirrorLettersGenerator,
    SentenceReadGenerator,
    build_literacy_templates,
)
from flashtap.templates.track_b.science import ScienceClassifyGenerator, build_science_templates

TRACK_B_GENERATORS: tuple[Generator, ...] = (
    ClusterDecodeGenerator(),
    SentenceReadGenerator(),
    MirrorLettersGenerator(),
    GraphemeSoundGenerator(),
    LastNumberGenerator(),
    OneToOneGenerator(),
    VerbalDirectionGenerator(),
    ScienceClassifyGenerator(),
)


def build_track_b_templates() -> tuple[RoundTemplate, ...]:
    """Return all 17 Track B native templates (5 literacy, 3 early maths, 9 science)."""
    return (
        *build_literacy_templates(),
        *build_early_maths_templates(),
        *build_science_templates(),
    )


def seed_track_b(engine: Engine) -> dict[str, int]:
    """Idempotently seed all Track B native templates into `round_templates` as drafts."""
    store = TemplateStore(engine, models.TEMPLATES)
    seeded = 0
    skipped = 0
    for tpl in build_track_b_templates():
        if store.get_template(tpl.id) is not None:
            skipped += 1
            continue
        store.save_version(tpl, author="human", note="seeded Track B native template")
        seeded += 1
    return {"seeded": seeded, "skipped": skipped}


__all__ = [
    "TRACK_B_GENERATORS",
    "build_track_b_templates",
    "seed_track_b",
]
