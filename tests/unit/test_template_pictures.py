"""A template round of a built-in kind is drawn as the learner's round is: same pictures, not their bare names.

The story kinds are left out: the two paths pick their story from different synthetic overlays.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import cast

import pytest
from sqlalchemy import Engine

from flashtap import rounds
from flashtap.learners import db as learner_db
from flashtap.mechanics import Mode
from flashtap.templates.families.overlays import use_overlay_pool
from flashtap.templates.runtime import build_template_round, built_round_to_api
from tests import _synthetic as syn


@pytest.fixture
def engine() -> Iterator[Engine]:
    eng = learner_db.open_engine()
    syn.seed_synthetic_db(eng)
    yield eng
    eng.dispose()


@pytest.mark.parametrize(
    "mode_id", sorted(m for m in syn.synthetic_legacy_mode_templates() if not m.startswith("story_"))
)
def test_template_round_draws_what_the_learners_round_draws(mode_id: str, engine: Engine) -> None:
    for seed in (11, 207):
        out = built_round_to_api(build_template_round(engine, mode_id, level=0, seed=seed))
        stimulus = out.stimulus or {}
        if out.scoring == "verifier_check":
            continue  # drawn by a widget from the stimulus, not from tiles
        native = rounds.generate(Mode(mode_id), out.choices, seed, level=0)
        assert stimulus["show"] == native.show
        assert [(p.picture, p.caption) for p in out.pieces] == [(p.picture, p.caption) for p in native.pieces]
        assert [p.picture for p in out.places] == [p.picture for p in native.places]
        assert [o.picture for o in out.options] == [o.picture for o in native.options]
        plates = cast("dict[str, list[list[str]]]", stimulus.get("option_plates") or {})
        assert [plates.get(o.id) for o in out.options] == [o.plates for o in native.options]


def test_a_day_card_shows_its_number(engine: Engine) -> None:
    spec = syn.synthetic_mode_template(Mode.DAYS, "flashtap.dates", params={"mode": "days", "top": 2, "cue": 1})
    out = built_round_to_api(build_template_round(engine, spec.id, spec_override=spec, level=0, seed=11))
    assert out.pieces
    assert all(p.caption for p in out.pieces)


def test_a_template_with_no_built_in_mode_still_draws_its_pictures(engine: Engine) -> None:
    spec = syn.synthetic_legacy_mode_templates()[Mode.SAME_SHAPE.value].model_copy(update={"id": "draft_new_template"})
    out = built_round_to_api(build_template_round(engine, spec.id, spec_override=spec, level=0, seed=11))
    pictures = [o.picture or "" for o in out.options]
    assert pictures
    assert all(p.startswith("noto:") for p in pictures)


def test_a_new_template_with_word_tiles_keeps_its_words(engine: Engine) -> None:
    spec = syn.synthetic_legacy_mode_templates()[Mode.SAME_SHAPE.value].model_copy(update={"id": "draft_new_words"})
    built = build_template_round(engine, spec.id, spec_override=spec, level=0, seed=11)
    bare = tuple(replace(o, picture=None) for o in built.built.options)
    out = built_round_to_api(replace(built, built=replace(built.built, options=bare)))
    assert not any((o.picture or "").startswith("noto:") for o in out.options)


def test_a_lesson_rounds_speaker_is_drawn_not_printed(engine: Engine) -> None:
    spec = syn.synthetic_lesson_templates_all_kinds()["lesson_detail"]
    with use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()):
        out = built_round_to_api(build_template_round(engine, spec.id, spec_override=spec, level=0, seed=11))
    assert (out.stimulus or {})["show"] == "noto:speaker-high-volume"
