"""Unit tests covering `kitsources`, `templates.helpers`, `pool_pick.PoolPickSpec`, and `templates.native_body` edge paths."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import BuiltRound

from flashtap import kitsources, rounds
from flashtap.kinds import Body
from flashtap.mechanics import (
    Clock,
    Fraction,
    Mechanic,
    MixerPicture,
    Mode,
    Option,
    PaintMixPicture,
    PaintSwatch,
    Piece,
    StampPicture,
)
from flashtap.templates import helpers, native_body, pool_pick
from flashtap.templates.domains import dates
from flashtap.templates.domains import timekeeping as tk


def test_kitsources_dossier_and_sources_cover_word_and_non_word_modes() -> None:
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_legacy_mode_templates()):
        d = kitsources.dossier(Mode.COLOURS)
        assert d["mode"] == Mode.COLOURS.value

        colour_sources = kitsources.sources(Mode.COLOURS)
        assert [s["name"] for s in colour_sources] == ["kind-dossier"]

        matching_sources = kitsources.sources(Mode.MATCHING)
        assert [s["name"] for s in matching_sources] == ["kind-dossier", "word-table"]


def test_helpers_prefix_and_display_edge_cases() -> None:
    assert helpers.restore_icon_prefix("") == ""
    assert helpers.restore_icon_prefix(None) == ""
    assert helpers.restore_icon_prefix("noto:cat-face") == "noto:cat-face"
    assert helpers.restore_icon_prefix("map:uk") == "map:uk"
    assert helpers.restore_icon_prefix("cow") == "noto:cow"
    assert helpers.restore_icon_prefix("dumbbell") == "lucide:dumbbell"
    assert helpers.restore_icon_prefix("boy") == "noto:boy"
    assert helpers.restore_icon_prefix("red-apple") == "noto:red-apple"
    assert helpers.restore_icon_prefix("plainword") == "plainword"

    displays = [
        {"kind": "picture_row", "items": ["noto:cow", "lucide:dumbbell", "plain"]},
        {"kind": "rows", "rows": [["noto:cow"], ["lucide:dumbbell", "plain"]]},
        {"kind": "groups", "groups": [["noto:cow", "lucide:dumbbell"], ["plain"]]},
        {"kind": "take_away", "items": [{"picture": "noto:cow", "gone": True}, {"picture": "lucide:dumbbell"}]},
    ]
    for disp in displays:
        stripped = helpers.strip_display_prefixes(disp)
        assert helpers.restore_display_prefixes(stripped) == disp
    assert helpers.restore_display_prefixes(None) is None


def test_pool_pick_spec_validation_errors() -> None:
    with pytest.raises(ValidationError, match="is not a pool"):
        pool_pick.PoolPickSpec(mode="x", pool="missing", prompt="p", show="s", success="ok")
    with pytest.raises(ValidationError, match="is not a distractor constant"):
        pool_pick.PoolPickSpec(
            mode="x",
            pool="one_category",
            prompt="p",
            show="s",
            success="ok",
            distractor="no_such_distractor",
        )
    with pytest.raises(ValidationError, match="needs a distractor"):
        pool_pick.PoolPickSpec(mode="x", pool="one_category", prompt="p", show="s", success="ok")
    with pytest.raises(ValidationError, match="takes no distractor"):
        pool_pick.PoolPickSpec(
            mode="x",
            pool="letters",
            prompt="p",
            show="s",
            success="ok",
            distractor="same_category",
        )
    with pytest.raises(ValidationError, match="variants mismatch"):
        pool_pick.PoolPickSpec(
            mode="x",
            pool="odd_start",
            prompt={"given": "p"},
            show="",
            success="ok",
        )
    with pytest.raises(ValidationError, match="must give wording for each"):
        pool_pick.PoolPickSpec(
            mode="x",
            pool="odd_start",
            prompt="plain string",
            show="",
            success="ok",
        )
    with pytest.raises(ValidationError, match=r"pool_pick x: the template '\{bad\}' is not one the fields fill in"):
        pool_pick.PoolPickSpec(
            mode="x",
            pool="letters",
            prompt="{bad}",
            show="",
            success="ok",
        )


def test_native_body_edge_branches() -> None:
    from strata_python.db.scratch import scratch_database
    from strata_python.db.testing import scratch_engine

    from flashtap.learners import db as learner_db
    from tests import _synthetic as syn

    specs = syn.synthetic_legacy_mode_templates()
    assert native_body.is_native_mode(Mode.COUNTING) is False
    with native_body.use_template_specs(specs):
        assert native_body.is_native_mode(Mode.COUNTING) is True
        assert native_body.is_native_mode(Mode.LESSON_DETAIL_SCIENCE_BIOLOGY_ANIMAL_FOOD_WATER) is False
        assert native_body.has_scoped_override() is True
        called = False

        def _fail_factory():
            nonlocal called
            called = True
            raise AssertionError("should not be called when already scoped")

        with native_body.use_engine_if_unscoped(_fail_factory):
            assert called is False

    assert native_body.has_scoped_override() is False
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            syn.seed_synthetic_db(eng, templates=[specs[Mode.COUNTING.value]], live_ids=["counting"])
            with native_body.use_engine_if_unscoped(lambda: eng):
                assert native_body.is_native_mode(Mode.COUNTING) is True
                assert "counting" in native_body.available_template_ids()
                assert "counting" in native_body.available_template_ids(eng)
                assert native_body.native_template(Mode.MATCHING) is None
                assert "counting" in native_body.load_active_runtime_templates()
            with native_body.use_engine_if_unscoped(lambda: None):
                assert native_body.native_template(Mode.COUNTING) is None
            native_body.clear_template_cache()
        finally:
            eng.dispose()
    with scratch_database(False) as db_url_v2:
        from strata_python.templates.store import TemplateStore

        from flashtap.learners import models

        eng2 = scratch_engine(db_url_v2)
        try:
            learner_db.PROJECT.upgrade(eng2)
            ts = TemplateStore(eng2, models.TEMPLATES)
            v2_spec = specs[Mode.COUNTING.value]
            ts.save_version(v2_spec, author="human", note="v1")
            ts.save_version(v2_spec, author="human", note="v2")
            # Delete v1 row so `_lookup_in_store` takes the `live_version`/`latest_version` fallback.
            from sqlalchemy import delete

            with eng2.begin() as conn:
                conn.execute(
                    delete(models.TEMPLATES.versions).where(
                        models.TEMPLATES.versions.c.template_id == "counting",
                        models.TEMPLATES.versions.c.version == 1,
                    )
                )
            with native_body.use_engine_if_unscoped(lambda: eng2):
                assert native_body.native_template(Mode.COUNTING) is not None
            native_body.clear_template_cache()
        finally:
            eng2.dispose()
    with scratch_database(False) as empty_url:
        empty_eng = scratch_engine(empty_url)
        try:
            with native_body.use_engine_if_unscoped(lambda: empty_eng):
                assert native_body.native_template(Mode.COUNTING) is None
                assert native_body.available_template_ids(empty_eng) == frozenset()
                assert native_body.load_active_runtime_templates() == {}
        finally:
            empty_eng.dispose()

    assert native_body._restore_tokens("") == ""  # pyright: ignore[reportPrivateUsage]

    from strata_python.templates import Step

    from flashtap.templates import registry as tpl_reg

    pp = tpl_reg.PoolPickGenerator()
    step = Step(label="s", scaffolding="supported", choices=3)
    assert (
        pp.expected_cardinality(tpl_reg.PoolPickParams(pool="all_shapes", distractor="random"), pp.DataModel(), step)
        == 3
    )
    assert pp.expected_cardinality(tpl_reg.PoolPickParams(pool="letters"), pp.DataModel(), step) is None
    with native_body.use_template_specs(specs):
        from flashtap import rounds

        mr = rounds.at_level(Mode.MIX_COLOURS, 0, 1)
        stim = tpl_reg.legacy_stimulus(Mode.MIX_COLOURS, mr)
        assert "mixer" in stim
        assert "mixes" not in stim["mixer"]
        qr = rounds.at_level(Mode.QUICK_LOOK, 0, 1)
        qstim = tpl_reg.legacy_stimulus(Mode.QUICK_LOOK, qr)
        assert "exposure_ms" in qstim
        assert "peeks" in qstim
        assert "show" in qstim
        or_ = rounds.at_level(Mode.MISSING, 0, 1)
        assert "run" in tpl_reg.legacy_stimulus(Mode.MISSING, or_)

    frac = Fraction(shape="circle", parts=2, shaded=[0], cut="strips")
    assert (
        native_body._restore_option_picture(  # pyright: ignore[reportPrivateUsage]
            "other_id",
            None,
            "one half",
            Mechanic.SELECT_ONE,
            {},
            opt_clock=None,
            opt_fraction=frac,
        )
        == "one half"
    )

    horiz_stamp = StampPicture(
        title="Mirror",
        rows=4,
        columns=2,
        stamp="noto:star",
        label="star",
        mirror="horizontal",
        start=["..", "..", "..", ".."],
    )
    horiz_built = BuiltRound(
        prompt="Match.",
        stimulus={"stamps": horiz_stamp.model_dump(mode="json")},
        key={"target_grid": [[False, False], [False, False], [False, False], [False, False]]},
    )
    opts = native_body._enumerate_interactive_options(Mode.MAKE_MIRROR, Mechanic.STAMP_GRID, horiz_built)  # pyright: ignore[reportPrivateUsage]
    assert len(opts) == 16

    empty_built = BuiltRound(prompt="None.", stimulus={}, key={})
    assert (
        native_body._enumerate_interactive_options(Mode.COUNTING, Mechanic.SELECT_ONE, empty_built)  # pyright: ignore[reportPrivateUsage]
        == []
    )

    red = PaintSwatch(id="red", label="Red", css="#f00")
    blue = PaintSwatch(id="blue", label="Blue", css="#00f")
    purple = PaintSwatch(id="purple", label="Purple", css="#808")
    mixer = MixerPicture(title="Mix", paints=[red, blue], mixes=[PaintMixPicture(a="blue", b="red", result=purple)])
    parsed = native_body._parse_mixer(mixer.model_dump(mode="json"))  # pyright: ignore[reportPrivateUsage]
    assert parsed == mixer

    with pytest.raises(KeyError, match="is not loaded in the database"):
        native_body.build_native_round(
            Mode.LESSON_DETAIL_SCIENCE_BIOLOGY_ANIMAL_FOOD_WATER,
            version=1,
            content_versions={},
            choices=2,
            seed=0,
            level=0,
            mechanic=Mechanic.SELECT_ONE,
            skills=[],
            tpl_read_aloud=False,
            tpl_hover=False,
        )


def test_cue_helpers_and_native_sentinel() -> None:
    day_body = Body(
        prompt="Which day?",
        options=[Option(id="d_monday", picture="Monday", word="Monday", correct=True, feedback="Yes!")],
        pieces=[Piece(id="m_january", picture="January", word="January")],
        answer="d_monday",
    )
    pictured = dates.cue(day_body, None)
    assert pictured.options[0].caption == "1"
    assert pictured.pieces[0].caption == "1 January"
    numbered = dates.cue(day_body, dates.CUE_NUMBER)
    assert numbered.pieces[0].caption == "1"
    bare = dates.cue(day_body, dates.CUE_NONE)
    assert bare.options[0].caption == ""

    no_clock = Body(prompt="Set.", answer="t_0100")
    assert tk.set_cue(no_clock, None) is no_clock
    clock_body = Body(
        prompt="Set.",
        clock=Clock(hours=1, minutes=0, step=tk.STEPS["fives"]),
        answer="t_0100",
    )
    with_digits = tk.set_cue(clock_body, None)
    assert with_digits.clock is not None
    assert with_digits.clock.digits is True
    assert with_digits.clock.minute_numbers is True
    quarters = tk.set_cue(clock_body, tk.SET_QUARTERS)
    assert quarters.clock is not None
    assert quarters.clock.numbers == "quarters"
    assert quarters.clock.digits is False
    bare_clock = tk.set_cue(clock_body, tk.SET_BARE)
    assert bare_clock.clock is not None
    assert bare_clock.clock.numbers == "none"

    with pytest.raises(AssertionError, match=r"native_body\.build_native_round"):
        rounds._native_build(random.Random(0), 2)  # pyright: ignore[reportPrivateUsage]


def test_default_db_slot_error_and_cache_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    from strata_python.db import config as db_config

    from flashtap.learners import db as learner_db

    native_body.clear_template_cache()
    native_body._dispose_default_db()  # pyright: ignore[reportPrivateUsage]

    monkeypatch.setattr(db_config, "url_for", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("no cfg")))
    assert native_body._default_db_slot() is None  # pyright: ignore[reportPrivateUsage]

    monkeypatch.setattr(db_config, "url_for", lambda *_a, **_kw: "sqlite:///:memory:")
    monkeypatch.setattr(learner_db, "open_engine", lambda: (_ for _ in ()).throw(RuntimeError("no db")))
    assert native_body._default_db_slot() is None  # pyright: ignore[reportPrivateUsage]
    native_body._dispose_default_db()  # pyright: ignore[reportPrivateUsage]


def test_prepared_spec_missing_raises_key_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(native_body, "native_template", lambda _mode: None)
    with pytest.raises(KeyError, match="is not loaded in the database"):
        native_body._prepared_spec(Mode.COUNTING, "missing-hash", 0, 4, True, False, True)  # pyright: ignore[reportPrivateUsage]


def test_native_body_unavailable_db_and_pool_pick_registry_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    from strata_python.templates import Step, Wording

    from flashtap.templates import registry as tpl_reg
    from tests import _synthetic as syn

    # `native_template`, `available_template_ids`, `load_active_runtime_templates` when DB is unavailable.
    monkeypatch.setattr(native_body, "_default_db_slot", lambda: None)
    assert native_body.native_template(Mode.COUNTING) is None
    assert native_body.available_template_ids() == frozenset()
    assert native_body.load_active_runtime_templates() == {}

    # Default DB slot cache hit on second `native_template` lookup.
    from strata_python.db.scratch import scratch_database
    from strata_python.db.testing import scratch_engine

    from flashtap.learners import db as learner_db

    specs = syn.synthetic_legacy_mode_templates()
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            syn.seed_synthetic_db(eng, templates=[specs[Mode.COUNTING.value]], live_ids=["counting"])
            monkeypatch.setattr(native_body, "_default_db_slot", lambda: (eng, {}))
            first = native_body.native_template(Mode.COUNTING)
            second = native_body.native_template(Mode.COUNTING)
            assert first is not None
            assert second is not None
        finally:
            eng.dispose()

    # `PoolPickGenerator` placeholder & generate guards.
    pp = tpl_reg.PoolPickGenerator()
    step = Step(label="s", scaffolding="supported", choices=3)
    w = Wording(prompt="p", success="ok")
    assert "answer_word" in pp.placeholders(tpl_reg.PoolPickParams(pool="no_such_pool"), pp.DataModel())
    ctx = native_body._cached_context()  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(ValueError, match="Unknown pool"):
        pp.generate(ctx, tpl_reg.PoolPickParams(pool="no_such_pool"), pp.DataModel(), w, step, random.Random(0))
    with pytest.raises(ValueError, match="Unknown distractor"):
        pp.generate(
            ctx,
            tpl_reg.PoolPickParams(pool="one_category", distractor="no_such_dist"),
            pp.DataModel(),
            w,
            step,
            random.Random(0),
        )
    with pytest.raises(ValueError, match="requires a distractor"):
        pp.generate(ctx, tpl_reg.PoolPickParams(pool="one_category"), pp.DataModel(), w, step, random.Random(0))
