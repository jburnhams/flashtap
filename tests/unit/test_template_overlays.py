"""End-to-end tests for native `template-overlay` stories & spoken lessons (zero `flashtap.legacy@1`)."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import verify_template
from strata_python.templates.overlay import bind_overlay, check_overlay_eligibility, verify_overlay
from strata_python.templates.store import OverlayStore, TemplateStore

from flashtap import lessonmodes, rounds
from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.mechanics import Mode
from flashtap.templates import (
    OVERLAY_SOURCE_LESSON,
    OVERLAY_SOURCE_STORY,
    build_template_round,
    build_verification_context,
    check_template_response,
    default_registry,
    expand_candidates,
    export_release_bundle,
    fallback_runtime_templates,
    import_release_bundle,
    load_db_overlays,
    load_pack_overlays,
    load_runtime_templates,
    seed_database,
    seed_overlays,
)
from flashtap.templates import api as templates_api
from flashtap.templates.families.overlays import (
    LESSON_BUILDERS,
    LESSON_TEMPLATE_IDS,
    STORY_BUILDERS,
    LessonOverlayParams,
    StoryOverlayParams,
    lesson_skills,
    story_without_stories,
    use_overlay_pool,
)
from flashtap.templates.overlays import (
    normalize_overlay_id,
    overlay_to_lesson,
    overlay_to_story,
    pack_id_of,
)


def test_default_registry_has_zero_legacy_generator() -> None:
    refs = {cap["ref"] for cap in default_registry().capabilities()}
    assert "flashtap.legacy" not in refs
    assert {"flashtap.story_overlay", "flashtap.lesson_overlay", "flashtap.pool_pick"} <= refs


def test_all_pack_overlays_verify_with_zero_draft_errors() -> None:
    ctx = build_verification_context()
    stories, lessons = load_pack_overlays()
    assert len(stories) == 69
    assert len(lessons) == 14
    assert len(lesson_skills(lessons)) == 14

    for ov in (*stories, *lessons):
        rep = verify_overlay(ov, ctx, mode="draft")
        assert rep.ok, f"{ov.id} failed verify_overlay: {[i.model_dump() for i in rep.issues if i.severity == 'error']}"

    # Unchecked lesson sources are warnings in draft and errors in publish mode.
    unchecked_ov = next(ov for ov in lessons if ov.id == "lesson-plant-parts")
    draft_rep = verify_overlay(unchecked_ov, ctx, mode="draft")
    assert any(i.code == "OVERLAY_UNCHECKED_SOURCE" and i.severity == "warning" for i in draft_rep.issues)
    pub_rep = verify_overlay(unchecked_ov, ctx, mode="publish")
    assert not pub_rep.ok
    assert any(i.code == "OVERLAY_UNCHECKED_SOURCE" and i.severity == "error" for i in pub_rep.issues)

    # Normalisation preserves original case-sensitive pack IDs in extensions.
    assert normalize_overlay_id("change-sky-R") == "change-sky-r"
    sky = next(ov for ov in stories if ov.id == "change-sky-r")
    assert pack_id_of(sky) == "change-sky-R"
    assert overlay_to_story(sky).id == "change-sky-r"
    assert overlay_to_lesson(unchecked_ov).id == "lesson-plant-parts"
    assert story_without_stories() == frozenset()


def test_all_22_story_and_4_lesson_templates_verify_and_emit_clean_text_options() -> None:
    reg = default_registry()
    ctx = build_verification_context()
    stories, lessons = load_pack_overlays()

    with use_overlay_pool(stories=stories, lessons=lessons):
        for mode, builder in sorted(STORY_BUILDERS.items(), key=lambda kv: kv[0].value):
            tpl = builder(mode)
            rep = verify_template(tpl, reg, ctx, mode="draft", seeds=200, overlays=stories)
            assert rep.ok, f"{tpl.id} failed verify_template: {[i.model_dump() for i in rep.issues]}"
            assert all(not s.aids.read_aloud and s.aids.say_on_hover for s in tpl.steps)

            gen = reg.get(tpl.generator.ref, tpl.generator.version)
            params = gen.ParamsModel.model_validate({**tpl.generator.params, **tpl.steps[0].params})
            built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, tpl.steps[0], random.Random(3))
            for opt in built.options:
                assert opt.picture is None
            for pc in built.pieces:
                assert pc.picture is None
            for plc in built.places:
                assert plc.picture is None

        for tid, builder in sorted(LESSON_BUILDERS.items()):
            tpl = builder()
            rep = verify_template(tpl, reg, ctx, mode="draft", seeds=200, overlays=lessons)
            assert rep.ok, f"{tid} failed verify_template: {[i.model_dump() for i in rep.issues]}"
            assert tpl.curriculum.dynamic_skills is True
            assert all(not s.aids.read_aloud and s.aids.say_on_hover for s in tpl.steps)

            bound = [bind_overlay(tpl, ov) for ov in lessons]
            assert len(bound) == 14
            assert len({b.target_skill for b in bound}) == 14
            if tid == "lesson_new":
                assert all(b.transfer_for == (b.target_skill,) for b in bound)
            else:
                assert all(b.transfer_for == () for b in bound)

            gen = reg.get(tpl.generator.ref, tpl.generator.version)
            params = gen.ParamsModel.model_validate({**tpl.generator.params, **tpl.steps[0].params})
            built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, tpl.steps[0], random.Random(5))
            assert all(opt.picture is None for opt in built.options)


def test_story_and_lesson_generators_pin_overlay_and_peer_pool_and_parity() -> None:
    stories, lessons = load_pack_overlays()
    reg = default_registry()
    ctx = build_verification_context()

    # Peer-pool rounds (`story_heard`, `story_notin`) read strictly from the scoped overlay pool.
    small_pool = stories[:4]
    with use_overlay_pool(stories=small_pool):
        heard_gen = reg.get("flashtap.story_overlay", 1)
        heard_tpl = STORY_BUILDERS[Mode.STORY_HEARD](Mode.STORY_HEARD)
        built = heard_gen.generate(
            ctx,
            StoryOverlayParams(round_kind="heard", overlay_id=small_pool[0].id),
            heard_gen.DataModel(),
            heard_tpl.wording,
            heard_tpl.steps[1],
            random.Random(2),
        )
        assert built.key["overlay_id"] == small_pool[0].id
        allowed_text = " ".join(s.text for ov in small_pool for s in ov.sentences)
        assert all(opt.word in allowed_text for opt in built.options)

    # Lesson generator binds canonical target skills even when a legacy alias is passed.
    with use_overlay_pool(lessons=lessons):
        lgen = reg.get("flashtap.lesson_overlay", 1)
        ltpl = LESSON_BUILDERS["lesson_detail"]()
        built_season = lgen.generate(
            ctx,
            LessonOverlayParams(round_kind="detail", target_skill="science.earth.seasons"),
            lgen.DataModel(),
            ltpl.wording,
            ltpl.steps[0],
            random.Random(1),
        )
        assert built_season.key["target_skill"] == "science.earth.seasonal_changes"
        assert lgen.check(built_season.key, {"option_id": built_season.answer}).correct is True

    # Seed-for-seed parity on overlay-backed legacy `rounds.at_level` replay for stories and lessons.
    story_tpl = STORY_BUILDERS[Mode.STORY_ANSWER](Mode.STORY_ANSWER)
    sgen = reg.get(story_tpl.generator.ref, story_tpl.generator.version)
    with use_overlay_pool(stories=stories):
        for seed in range(25):
            leg = rounds.at_level(Mode.STORY_ANSWER, 1, seed)
            built = sgen.generate(
                ctx,
                StoryOverlayParams(round_kind="answer"),
                sgen.DataModel(),
                story_tpl.wording,
                story_tpl.steps[1],
                random.Random(seed),
            )
            assert built.say == leg.say
            assert built.prompt == leg.prompt
            assert [o.word for o in built.options] == [o.word for o in leg.options]
            assert built.answer == leg.answer

    # All 56 dynamic lesson pairs bind via `check_overlay_eligibility` and expand cleanly.
    fallback = fallback_runtime_templates()
    assert len(fallback) == 288
    expanded = expand_candidates({k: fallback[k] for k in LESSON_TEMPLATE_IDS}, overlays=lessons)
    assert len(expanded) == 56
    assert len({e.key for e in expanded}) == 56
    assert {e.target_skill for e in expanded if e.id == "lesson_new"} == set(lesson_skills(lessons))
    assert all(check_overlay_eligibility(LESSON_BUILDERS["lesson_detail"](), ov).eligible for ov in lessons)
    assert len(lessonmodes.members()) == 56


def test_overlay_store_seeding_pinned_replay_and_release_bundle_roundtrip(db_backend: str, tmp_path: Path) -> None:
    del tmp_path
    with scratch_database(db_backend == "postgres") as src_url, scratch_database(db_backend == "postgres") as dst_url:
        src_eng = scratch_engine(src_url)
        dst_eng = scratch_engine(dst_url)
        try:
            learner_db.PROJECT.upgrade(src_eng)
            learner_db.PROJECT.upgrade(dst_eng)

            ov_first = seed_overlays(src_eng)
            assert ov_first == {"seeded": 83, "skipped": 0, "snapshots": 2, "stories": 69, "lessons": 14}
            ov_second = seed_overlays(src_eng)
            assert ov_second["seeded"] == 0
            assert ov_second["skipped"] == 83

            counts = seed_database(src_eng)
            assert counts["legacy"] == 0
            assert counts["native"] == 288
            assert counts["snapshots"] == 5

            tpl_store = TemplateStore(src_eng, models.TEMPLATES)
            ov_store = OverlayStore(src_eng, models.OVERLAYS)
            assert len(ov_store.list_overlays(overlay_kind="story")) == 69
            assert len(ov_store.list_overlays(overlay_kind="spoken_lesson")) == 14
            assert tpl_store.latest_snapshot(OVERLAY_SOURCE_STORY) is not None
            assert tpl_store.latest_snapshot(OVERLAY_SOURCE_LESSON) is not None
            assert all(
                tpl_store.get_version(row.id, row.latest_version).spec.generator.ref != "flashtap.legacy"  # type: ignore[union-attr]
                for row in tpl_store.list_templates()
            )

            # Build & check dynamic lesson candidate through runtime & pinned overlay snapshot.
            catalog = load_runtime_templates(src_eng)
            assert len(catalog) == 288
            assert "lesson_detail" in catalog
            assert "lesson_detail_science_biology_plant_parts" not in catalog
            built = build_template_round(
                src_eng,
                "lesson_detail:science.biology.plant_parts",
                level=0,
                seed=7,
            )
            assert built.target_skill == "science.biology.plant_parts"
            assert built.built.key["target_skill"] == "science.biology.plant_parts"
            verdict = check_template_response(
                src_eng,
                "lesson_detail:science.biology.plant_parts",
                level=0,
                seed=7,
                response={"option_id": built.built.answer},
            )
            assert verdict.correct is True

            # Verify overlay-backed templates via templates API (`verify_version`) and assert `snapshot_pins`.
            story_snap = tpl_store.latest_snapshot(OVERLAY_SOURCE_STORY)
            lesson_snap = tpl_store.latest_snapshot(OVERLAY_SOURCE_LESSON)
            assert story_snap is not None
            assert lesson_snap is not None
            v_story = templates_api.verify_version(src_eng, "story_answer", 1, mode="draft", seeds=20)
            assert v_story is not None
            assert v_story.ok
            assert v_story.snapshots[OVERLAY_SOURCE_STORY] == story_snap.version_hash
            assert v_story.snapshot_pins[OVERLAY_SOURCE_STORY] == (story_snap.version_hash,)
            v_lesson = templates_api.verify_version(src_eng, "lesson_new", 1, mode="draft", seeds=20)
            assert v_lesson is not None
            assert v_lesson.ok
            assert v_lesson.snapshots[OVERLAY_SOURCE_LESSON] == lesson_snap.version_hash
            assert v_lesson.snapshot_pins[OVERLAY_SOURCE_LESSON] == (lesson_snap.version_hash,)

            # Pinned `load_db_overlays` rejects unknown snapshot hashes.
            with pytest.raises(KeyError, match="Unknown overlays:story"):
                load_db_overlays(src_eng, overlay_kind="story", snapshot_hash="deadbeef")

            # Default export (include_drafts=False) keeps only live templates and live overlays.
            tpl_store.publish("story_answer", 1, note="ready")
            live_bundle = export_release_bundle(src_eng, release_id="rel-ov-live")
            assert [t["template_id"] for t in live_bundle["templates"]] == ["story_answer"]
            assert "overlays" not in live_bundle

            # Full-inventory export (include_drafts=True) round-trips all 83 overlays and preserves live vs draft status.
            bundle = export_release_bundle(src_eng, release_id="rel-ov-1", include_drafts=True)
            assert len(bundle["overlays"]) == 83
            assert len(bundle["templates"]) == 288
            raw_bundle: dict[str, Any] = json.loads(json.dumps(bundle))
            imported = import_release_bundle(dst_eng, raw_bundle, seeds=20, publish=True)
            assert imported["published"] == 1
            assert imported["staged"] == 287
            assert imported["failed"] == []
            assert imported["overlays"] == 83
            assert imported["overlays_published"] == 0
            assert imported["overlays_staged"] == 83
            dst_tpl_store = TemplateStore(dst_eng, models.TEMPLATES)
            dst_story_answer = dst_tpl_store.get_template("story_answer")
            dst_matching = dst_tpl_store.get_template("matching")
            assert dst_story_answer is not None
            assert (dst_story_answer.status, dst_story_answer.live_version) == ("live", 1)
            assert dst_matching is not None
            assert (dst_matching.status, dst_matching.live_version) == ("draft", None)
            dst_ov_store = OverlayStore(dst_eng, models.OVERLAYS)
            assert len(dst_ov_store.list_overlays()) == 83
            assert all(o.status == "draft" and o.live_version is None for o in dst_ov_store.list_overlays())
        finally:
            src_eng.dispose()
            dst_eng.dispose()


def test_overlay_edge_cases_and_error_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    from strata_python.stories.model import Story
    from strata_python.stories.rounds import CannotBuild, Card, Item

    from flashtap.templates.families import overlays as ov_fam
    from flashtap.templates.overlays import manifest_snapshot, overlay_source_for

    stories, lessons = load_pack_overlays()
    assert overlay_source_for("story") == OVERLAY_SOURCE_STORY
    assert overlay_source_for("spoken_lesson") == OVERLAY_SOURCE_LESSON
    manifest, mhash = manifest_snapshot(lessons)
    assert len(manifest) == 14
    assert len(mhash) == 64

    # `load_db_overlays(None, ...)` returns packaged defaults cleanly for each kind filter.
    assert len(load_db_overlays(None, overlay_kind="story")) == 69
    assert len(load_db_overlays(None, overlay_kind="spoken_lesson")) == 14
    assert len(load_db_overlays(None)) == 83

    # DB edge cases: unseeded fallback, non-dict snapshot payload, missing pinned version, retired & live & draft-only.
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            assert len(load_db_overlays(eng)) == 83
            tpl_store = TemplateStore(eng, models.TEMPLATES)
            tpl_store.save_snapshot(OVERLAY_SOURCE_STORY, "bad-payload", {}, "not-a-dict")
            with pytest.raises(KeyError, match="Unknown overlays:story"):
                load_db_overlays(eng, overlay_kind="story", snapshot_hash="bad-payload")
            tpl_store.save_snapshot(OVERLAY_SOURCE_STORY, "ghost-ver", {}, {"ghost": {"version": 99}})
            with pytest.raises(KeyError, match="missing from template_overlay_versions"):
                load_db_overlays(eng, overlay_kind="story", snapshot_hash="ghost-ver")

            ov_store = OverlayStore(eng, models.OVERLAYS)
            ov_store.save_version(stories[0], author="migration")
            ov_store.publish(stories[0].id, 1)
            ov_store.save_version(stories[1], author="migration")
            ov_store.save_version(stories[2], author="migration")
            ov_store.set_status(stories[2].id, "retired")
            assert [o.id for o in load_db_overlays(eng, include_drafts=False)] == [stories[0].id]
            assert {o.id for o in load_db_overlays(eng, include_drafts=True)} == {stories[0].id, stories[1].id}
            # Default export includes only live overlays; include_drafts includes live + draft and skips retired.
            live_only_ov = export_release_bundle(eng, release_id="rel-ov-live-only")
            assert [e["id"] for e in live_only_ov.get("overlays", [])] == [stories[0].id]
            bundle = export_release_bundle(eng, release_id="rel-ov-skip", include_drafts=True)
            assert {e["id"] for e in bundle.get("overlays", [])} == {stories[0].id, stories[1].id}
        finally:
            eng.dispose()

    # Placement & option verdict edge branches on overlay generators.
    gen = default_registry().get("flashtap.story_overlay", 1)
    assert gen.check({"kind": "placement", "piece_ids": ["a"], "places": []}, {}).reason == "missing_placement"
    assert (
        gen.check(
            {"kind": "placement", "piece_ids": ["a"], "places": [{"id": "p", "takes": ["a"], "holds": 1}]},
            {"placement": {"x": "p"}},
        ).reason
        == "unknown_piece_or_place"
    )
    assert gen.check({"kind": "option", "option": "c0", "distractors": {}}, {"option": "c0"}).correct is True
    story_built = gen.generate(
        build_verification_context(),
        StoryOverlayParams(round_kind="answer"),
        gen.DataModel(),
        STORY_BUILDERS[Mode.STORY_ANSWER](Mode.STORY_ANSWER).wording,
        STORY_BUILDERS[Mode.STORY_ANSWER](Mode.STORY_ANSWER).steps[0],
        random.Random(1),
    )
    story_samples = ov_fam._sample_overlay_responses(story_built, story_built.key)
    assert story_samples.valid
    assert story_samples.invalid
    assert all(gen.check(story_built.key, resp).correct is True for resp in story_samples.valid)
    assert all(gen.check(story_built.key, resp).correct is False for resp in story_samples.invalid)

    # Empty / ineligible overlay guards for story and lesson builders.
    bare_cache = ov_fam._StoryPoolCache(())
    with pytest.raises(CannotBuild, match="detail questions"):
        ov_fam._build_answer(bare_cache, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="no story overlay available"):
        ov_fam._build_heard(bare_cache, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="detail questions"):
        ov_fam._build_answer(ov_fam._StoryPoolCache(stories[:1]), random.Random(0), 2, overlay_id="missing")
    assert [ov.id for ov, _ in ov_fam._active_story_cache(stories[:1]).pool("first", overlay_id=stories[0].id)] == [
        stories[0].id
    ]

    empty_story = Story(id="empty", title="Empty", level="L0.1", sentences=())
    with pytest.raises(CannotBuild, match="two characters"):
        ov_fam._who(empty_story, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="one feeling"):
        ov_fam._feelings(empty_story, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="two things"):
        ov_fam._notin(empty_story, random.Random(0), 2, peers=())
    with pytest.raises(CannotBuild, match="three different events"):
        ov_fam._next(empty_story, random.Random(0), 2)

    dup_item = Item("detail", "p", (Card("a", "same"), Card("b", "same")), ("a",), ())
    with pytest.raises(CannotBuild, match="two cards say the same"):
        ov_fam._lesson_built_from_item("detail", lessons[0], dup_item, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="no lesson teaching"):
        ov_fam._build_lesson_built(
            "detail", random.Random(0), 2, target_skill="science.no.such.skill", overlays=lessons
        )
    monkeypatch.setattr(
        ov_fam, "_derive_lesson_item", lambda kind, lesson, rng: (_ for _ in ()).throw(CannotBuild("no"))
    )
    with pytest.raises(CannotBuild, match="no lesson teaching"):
        ov_fam._build_lesson_built("detail", random.Random(0), 2, overlays=lessons)

    from strata_python.stories.model import Entity, Sentence

    from flashtap.templates.overlays import _pack_version

    assert _pack_version("no.such.pack") is None
    two_chars = Story(
        id="two",
        title="Two",
        level="L0.1",
        sentences=(Sentence(id="s1", text="Pip and Dot ran.", paragraph="p1"),),
        entities=(
            Entity(id="pip", name="Pip", kind="character"),
            Entity(id="dot", name="Dot", kind="character"),
        ),
    )
    with pytest.raises(CannotBuild, match="no other story"):
        ov_fam._notin(two_chars, random.Random(0), 2, peers=(two_chars,))
    tiny_cache = ov_fam._StoryPoolCache((stories[0],))
    tiny_cache.sentences[stories[0].id] = ()
    with pytest.raises(CannotBuild, match="no sentences of 3"):
        ov_fam._build_heard(tiny_cache, random.Random(0), 2)
    monkeypatch.undo()
    lgen = default_registry().get("flashtap.lesson_overlay", 1)
    ltpl = LESSON_BUILDERS["lesson_detail"]()
    lesson_built = lgen.generate(
        build_verification_context(),
        LessonOverlayParams(round_kind="detail"),
        lgen.DataModel(),
        ltpl.wording,
        ltpl.steps[0],
        random.Random(1),
    )
    lesson_samples = lgen.sample_responses(lesson_built, lesson_built.key)
    assert lesson_samples.valid
    assert lesson_samples.invalid
    assert all(lgen.check(lesson_built.key, resp).correct is True for resp in lesson_samples.valid)
    assert all(lgen.check(lesson_built.key, resp).correct is False for resp in lesson_samples.invalid)
    monkeypatch.setattr(
        ov_fam,
        "_lesson_built_from_item",
        lambda kind, ov, item, rng, choices: (_ for _ in ()).throw(CannotBuild("dup")),
    )
    with pytest.raises(CannotBuild, match="no lesson could build a clean"):
        ov_fam._build_lesson_built("detail", random.Random(0), 2, overlays=lessons)
    monkeypatch.undo()
    ov_bad = lessons[0].model_copy(update={"affordances": ()})
    assert ov_fam._LessonPoolCache((ov_bad,)).pool("detail") == ()
    ov_story_bad = stories[0].model_copy(update={"overlay_kind": "spoken_lesson"})
    assert ov_fam._StoryPoolCache((ov_story_bad,)).pool("first") == ()
    with scratch_database(False) as db_url2:
        eng2 = scratch_engine(db_url2)
        try:
            learner_db.PROJECT.upgrade(eng2)
            ov_store2 = OverlayStore(eng2, models.OVERLAYS)
            ov_store2.save_version(stories[0], author="migration")
            res = seed_overlays(eng2)
            assert res["skipped"] == 1
            assert res["seeded"] == 82
            ov_store2.save_version(stories[0].model_copy(update={"title": "Renamed Story"}), author="migration")
            res2 = seed_overlays(eng2)
            assert res2["seeded"] == 1
        finally:
            eng2.dispose()
