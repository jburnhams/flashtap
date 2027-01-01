"""End-to-end tests for native `template-overlay` stories & spoken lessons (zero templates/packs in Git)."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.stories.model import Entity, Sentence, Story
from strata_python.stories.rounds import CannotBuild, Card, Item
from strata_python.templates import verify_template
from strata_python.templates.overlay import bind_overlay, check_overlay_eligibility, verify_overlay
from strata_python.templates.store import OverlayStore, TemplateStore

from flashtap import lessonmodes
from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.mechanics import Mode
from flashtap.templates import (
    OVERLAY_SOURCE_LESSON,
    OVERLAY_SOURCE_STORY,
    build_template_round,
    build_verification_context,
    check_template_response,
    copy_overlays,
    default_registry,
    expand_candidates,
    export_release_bundle,
    import_release_bundle,
    load_db_overlays,
    load_runtime_templates,
)
from flashtap.templates import api as templates_api
from flashtap.templates.families import overlays as ov_fam
from flashtap.templates.families.overlays import (
    LessonOverlayParams,
    StoryOverlayParams,
    lesson_skills,
    use_overlay_pool,
)
from flashtap.templates.overlays import (
    manifest_snapshot,
    normalize_overlay_id,
    overlay_source_for,
    overlay_to_lesson,
    overlay_to_story,
    pack_id_of,
)
from flashtap.templates.runtime import templates_from_specs
from tests import _synthetic as syn

STORIES = syn.synthetic_story_overlays()
LESSONS = syn.synthetic_lesson_overlays()
STORY_TPLS = syn.synthetic_story_templates_all_kinds()
LESSON_TPLS = syn.synthetic_lesson_templates_all_kinds()


def test_default_registry_has_zero_legacy_generator() -> None:
    refs = {cap["ref"] for cap in default_registry().capabilities()}
    assert "flashtap.legacy" not in refs
    assert {"flashtap.story_overlay", "flashtap.lesson_overlay", "flashtap.pool_pick"} <= refs


def test_synthetic_overlays_verify_and_unchecked_source_blocks_publish() -> None:
    ctx = build_verification_context()
    assert len(STORIES) == 2
    assert len(LESSONS) == 2
    assert len(lesson_skills(LESSONS)) == 2

    for ov in (*STORIES, *LESSONS):
        rep = verify_overlay(ov, ctx, mode="draft")
        assert rep.ok, f"{ov.id} failed verify_overlay: {[i.model_dump() for i in rep.issues if i.severity == 'error']}"

    unchecked_ov = next(ov for ov in LESSONS if ov.id == "synth-lesson-materials")
    draft_rep = verify_overlay(unchecked_ov, ctx, mode="draft")
    assert any(i.code == "OVERLAY_UNCHECKED_SOURCE" and i.severity == "warning" for i in draft_rep.issues)
    pub_rep = verify_overlay(unchecked_ov, ctx, mode="publish")
    assert not pub_rep.ok
    assert any(i.code == "OVERLAY_UNCHECKED_SOURCE" and i.severity == "error" for i in pub_rep.issues)

    assert normalize_overlay_id("change-sky-R") == "change-sky-r"
    pond = next(ov for ov in STORIES if ov.id == "synth-pond")
    assert pack_id_of(pond) == "synth-Pond"
    assert overlay_to_story(pond).id == "synth-pond"
    assert overlay_to_lesson(unchecked_ov).id == "synth-lesson-materials"


def test_all_22_story_and_4_lesson_templates_verify_and_emit_clean_text_options() -> None:
    reg = default_registry()
    ctx = build_verification_context()

    with use_overlay_pool(stories=STORIES, lessons=LESSONS):
        for _mode, tpl in sorted(STORY_TPLS.items(), key=lambda kv: kv[0].value):
            rep = verify_template(tpl, reg, ctx, mode="draft", seeds=20, overlays=STORIES)
            assert rep.ok, f"{tpl.id} failed verify_template: {[i.model_dump() for i in rep.issues]}"
            gen = reg.get(tpl.generator.ref, tpl.generator.version)
            params = gen.ParamsModel.model_validate({**tpl.generator.params, **tpl.steps[0].params})
            built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, tpl.steps[0], random.Random(3))
            assert all(opt.picture is None for opt in built.options)
            assert all(pc.picture is None for pc in built.pieces)
            assert all(plc.picture is None for plc in built.places)

        for tid, tpl in sorted(LESSON_TPLS.items()):
            rep = verify_template(tpl, reg, ctx, mode="draft", seeds=20, overlays=LESSONS)
            assert rep.ok, f"{tid} failed verify_template: {[i.model_dump() for i in rep.issues]}"
            assert tpl.curriculum.dynamic_skills is True
            bound = [bind_overlay(tpl, ov) for ov in LESSONS]
            assert len(bound) == 2
            assert len({b.target_skill for b in bound}) == 2
            if tid == "lesson_new":
                assert all(b.transfer_for == (b.target_skill,) for b in bound)
            else:
                assert all(b.transfer_for == () for b in bound)
            gen = reg.get(tpl.generator.ref, tpl.generator.version)
            params = gen.ParamsModel.model_validate({**tpl.generator.params, **tpl.steps[0].params})
            built = gen.generate(ctx, params, gen.DataModel(), tpl.wording, tpl.steps[0], random.Random(5))
            assert all(opt.picture is None for opt in built.options)


def test_story_and_lesson_generators_pin_overlay_and_expand_candidates() -> None:
    reg = default_registry()
    ctx = build_verification_context()

    with use_overlay_pool(stories=STORIES, lessons=LESSONS):
        heard_gen = reg.get("flashtap.story_overlay", 1)
        heard_tpl = STORY_TPLS[Mode.STORY_HEARD]
        built = heard_gen.generate(
            ctx,
            StoryOverlayParams(round_kind="heard", overlay_id=STORIES[0].id),
            heard_gen.DataModel(),
            heard_tpl.wording,
            heard_tpl.steps[0],
            random.Random(2),
        )
        assert built.key["overlay_id"] == STORIES[0].id
        allowed_text = " ".join(s.text for ov in STORIES for s in ov.sentences)
        assert all(opt.word in allowed_text for opt in built.options)

        lgen = reg.get("flashtap.lesson_overlay", 1)
        ltpl = LESSON_TPLS["lesson_detail"]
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

    catalog = templates_from_specs(list(LESSON_TPLS.values()), status="live")
    expanded = expand_candidates(catalog, overlays=LESSONS)
    assert len(expanded) == 8
    assert len({e.key for e in expanded}) == 8
    assert {e.target_skill for e in expanded if e.id == "lesson_new"} == set(lesson_skills(LESSONS))
    assert all(check_overlay_eligibility(LESSON_TPLS["lesson_detail"], ov).eligible for ov in LESSONS)
    assert len(lessonmodes.members()) == 56


def test_empty_db_returns_empty_overlays_and_templates() -> None:
    assert load_db_overlays(None) == ()
    assert load_db_overlays(None, overlay_kind="story") == ()
    assert load_db_overlays(None, overlay_kind="spoken_lesson") == ()
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            assert load_db_overlays(eng) == ()
            assert load_runtime_templates(eng) == {}
        finally:
            eng.dispose()


def test_overlay_store_seeding_pinned_replay_and_release_bundle_roundtrip(db_backend: str, tmp_path: Path) -> None:
    del tmp_path
    with scratch_database(db_backend == "postgres") as src_url, scratch_database(db_backend == "postgres") as dst_url:
        src_eng = scratch_engine(src_url)
        dst_eng = scratch_engine(dst_url)
        try:
            learner_db.PROJECT.upgrade(src_eng)
            learner_db.PROJECT.upgrade(dst_eng)

            all_tpls = [*STORY_TPLS.values(), *LESSON_TPLS.values()]
            counts = syn.seed_synthetic_db(src_eng, templates=all_tpls, live_ids=["story_answer"])
            assert counts["overlays"] == 4
            assert counts["templates"] == len(all_tpls)

            tpl_store = TemplateStore(src_eng, models.TEMPLATES)
            ov_store = OverlayStore(src_eng, models.OVERLAYS)
            assert len(ov_store.list_overlays(overlay_kind="story")) == 2
            assert len(ov_store.list_overlays(overlay_kind="spoken_lesson")) == 2
            assert tpl_store.latest_snapshot(OVERLAY_SOURCE_STORY) is not None
            assert tpl_store.latest_snapshot(OVERLAY_SOURCE_LESSON) is not None

            catalog = load_runtime_templates(src_eng, include_drafts=True)
            assert "lesson_detail" in catalog
            built = build_template_round(
                src_eng,
                "lesson_detail:science.earth.seasonal_changes",
                level=0,
                seed=7,
            )
            assert built.target_skill == "science.earth.seasonal_changes"
            verdict, _ = check_template_response(
                src_eng,
                "lesson_detail:science.earth.seasonal_changes",
                level=0,
                seed=7,
                response={"option_id": built.built.answer},
            )
            assert verdict.correct is True

            story_snap = tpl_store.latest_snapshot(OVERLAY_SOURCE_STORY)
            lesson_snap = tpl_store.latest_snapshot(OVERLAY_SOURCE_LESSON)
            assert story_snap is not None
            assert lesson_snap is not None
            v_story = templates_api.verify_version(src_eng, "story_answer", 1, mode="draft", seeds=10)
            assert v_story is not None
            assert v_story.ok
            assert v_story.snapshots[OVERLAY_SOURCE_STORY] == story_snap.version_hash
            v_lesson = templates_api.verify_version(src_eng, "lesson_new", 1, mode="draft", seeds=10)
            assert v_lesson is not None
            assert v_lesson.ok
            assert v_lesson.snapshots[OVERLAY_SOURCE_LESSON] == lesson_snap.version_hash

            with pytest.raises(KeyError, match="Unknown overlays:story"):
                load_db_overlays(src_eng, overlay_kind="story", snapshot_hash="deadbeef")

            live_bundle = export_release_bundle(src_eng, release_id="rel-ov-live")
            assert [t["template_id"] for t in live_bundle["templates"]] == ["story_answer"]
            assert "overlays" not in live_bundle

            bundle = export_release_bundle(src_eng, release_id="rel-ov-1", include_drafts=True)
            assert len(bundle["overlays"]) == 4
            assert len(bundle["templates"]) == len(all_tpls)
            raw_bundle: dict[str, Any] = json.loads(json.dumps(bundle))
            imported = import_release_bundle(dst_eng, raw_bundle, seeds=10, publish=True)
            assert imported["published"] == 1
            assert imported["staged"] == len(all_tpls) - 1
            assert imported["failed"] == []
            assert imported["overlays"] == 4
            assert imported["overlays_published"] == 0
            assert imported["overlays_staged"] == 4
            dst_ov_store = OverlayStore(dst_eng, models.OVERLAYS)
            assert len(dst_ov_store.list_overlays()) == 4
            assert all(o.status == "draft" and o.live_version is None for o in dst_ov_store.list_overlays())
        finally:
            src_eng.dispose()
            dst_eng.dispose()


def test_copied_overlays_keep_their_version_numbers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A round pinned to version 2 must find version 2, though a newer one is live (a bundle numbered them again)."""
    from flashtap import cli

    first = STORIES[0]
    source = learner_db.open_engine()
    store = OverlayStore(source, models.OVERLAYS)
    texts = [first.model_copy(update={"title": f"Title {n}"}) for n in (1, 2, 3)]
    for spec in texts:
        store.save_version(spec)
    store.publish(first.id, 3)
    tpls = TemplateStore(source, models.TEMPLATES)
    manifest, pinned = manifest_snapshot([(texts[1], 2)])
    tpls.save_snapshot(OVERLAY_SOURCE_STORY, pinned, {}, manifest)
    newer, newest = manifest_snapshot([(texts[2], 3)])
    tpls.save_snapshot(OVERLAY_SOURCE_STORY, newest, {}, newer)
    for n in (1, 2):
        tpls.save_snapshot("wordlist:x", str(n), {}, [n])

    home = tmp_path / "other"
    assert cli.main(["templates", "copy-overlays", str(home)]) == 0
    target = learner_db.open_engine(f"sqlite:///{home / 'learners.db'}")
    try:
        (found,) = load_db_overlays(target, overlay_kind="story", snapshot_hash=pinned)
        assert found.title == "Title 2"
        row = OverlayStore(target, models.OVERLAYS).get_overlay(first.id)
        assert row is not None
        assert (row.status, row.live_version, row.latest_version) == ("live", 3, 3)
        copied = TemplateStore(target, models.TEMPLATES)
        latest = copied.latest_snapshot("wordlist:x")
        assert latest is not None
        assert latest.version_hash == "2"
        assert copied.get_snapshot("wordlist:x", "1") is None
        with pytest.raises(ValueError, match="overlays already"):
            copy_overlays(source, target)
    finally:
        source.dispose()
        target.dispose()
    assert cli.main(["templates", "copy-overlays", str(home)]) == 1
    assert "only into an empty one" in capsys.readouterr().err


def test_overlay_edge_cases_and_error_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    assert overlay_source_for("story") == OVERLAY_SOURCE_STORY
    assert overlay_source_for("spoken_lesson") == OVERLAY_SOURCE_LESSON
    manifest, mhash = manifest_snapshot(LESSONS)
    assert len(manifest) == 2
    assert len(mhash) == 64

    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            tpl_store = TemplateStore(eng, models.TEMPLATES)
            tpl_store.save_snapshot(OVERLAY_SOURCE_STORY, "bad-payload", {}, "not-a-dict")
            with pytest.raises(KeyError, match="Unknown overlays:story"):
                load_db_overlays(eng, overlay_kind="story", snapshot_hash="bad-payload")
            tpl_store.save_snapshot(OVERLAY_SOURCE_STORY, "ghost-ver", {}, {"ghost": {"version": 99}})
            with pytest.raises(KeyError, match="missing from template_overlay_versions"):
                load_db_overlays(eng, overlay_kind="story", snapshot_hash="ghost-ver")

            ov_store = OverlayStore(eng, models.OVERLAYS)
            ov_store.save_version(STORIES[0], author="migration")
            ov_store.publish(STORIES[0].id, 1)
            ov_store.save_version(STORIES[1], author="migration")
            ov_store.save_version(STORIES[1].model_copy(update={"id": "synth-retired"}), author="migration")
            ov_store.set_status("synth-retired", "retired")
            assert [o.id for o in load_db_overlays(eng, include_drafts=False)] == [STORIES[0].id]
            assert {o.id for o in load_db_overlays(eng, include_drafts=True)} == {STORIES[0].id, STORIES[1].id}
            live_only_ov = export_release_bundle(eng, release_id="rel-ov-live-only")
            assert [e["id"] for e in live_only_ov.get("overlays", [])] == [STORIES[0].id]
            bundle = export_release_bundle(eng, release_id="rel-ov-skip", include_drafts=True)
            assert {e["id"] for e in bundle.get("overlays", [])} == {STORIES[0].id, STORIES[1].id}
        finally:
            eng.dispose()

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
    with use_overlay_pool(stories=STORIES, lessons=LESSONS):
        story_built = gen.generate(
            build_verification_context(),
            StoryOverlayParams(round_kind="answer"),
            gen.DataModel(),
            STORY_TPLS[Mode.STORY_ANSWER].wording,
            STORY_TPLS[Mode.STORY_ANSWER].steps[0],
            random.Random(1),
        )
        story_samples = ov_fam._sample_overlay_responses(story_built, story_built.key)
        assert all(gen.check(story_built.key, resp).correct is True for resp in story_samples.valid)
        assert all(gen.check(story_built.key, resp).correct is False for resp in story_samples.invalid)

    bare_cache = ov_fam._StoryPoolCache(())
    with pytest.raises(CannotBuild, match="detail questions"):
        ov_fam._build_answer(bare_cache, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="no story overlay available"):
        ov_fam._build_heard(bare_cache, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="detail questions"):
        ov_fam._build_answer(ov_fam._StoryPoolCache(STORIES[:1]), random.Random(0), 2, overlay_id="missing")
    assert [ov.id for ov, _ in ov_fam._active_story_cache(STORIES[:1]).pool("first", overlay_id=STORIES[0].id)] == [
        STORIES[0].id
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
        ov_fam._lesson_built_from_item("detail", LESSONS[0], dup_item, random.Random(0), 2)
    with pytest.raises(CannotBuild, match="no lesson teaching"):
        ov_fam._build_lesson_built(
            "detail", random.Random(0), 2, target_skill="science.no.such.skill", overlays=LESSONS
        )
    monkeypatch.setattr(
        ov_fam, "_derive_lesson_item", lambda kind, lesson, rng: (_ for _ in ()).throw(CannotBuild("no"))
    )
    with pytest.raises(CannotBuild, match="no lesson teaching"):
        ov_fam._build_lesson_built("detail", random.Random(0), 2, overlays=LESSONS)

    two_chars = Story(
        id="two",
        title="Two",
        level="L0.1",
        sentences=(Sentence(id="s1", text="Pip and Dot ran.", paragraph="p1"),),
        entities=(Entity(id="pip", name="Pip", kind="character"), Entity(id="dot", name="Dot", kind="character")),
    )
    with pytest.raises(CannotBuild, match="no other story"):
        ov_fam._notin(two_chars, random.Random(0), 2, peers=(two_chars,))
    tiny_cache = ov_fam._StoryPoolCache((STORIES[0],))
    tiny_cache.sentences[STORIES[0].id] = ()
    with pytest.raises(CannotBuild, match="no sentences of 3"):
        ov_fam._build_heard(tiny_cache, random.Random(0), 2)
    monkeypatch.undo()

    with use_overlay_pool(stories=STORIES, lessons=LESSONS):
        lgen = default_registry().get("flashtap.lesson_overlay", 1)
        ltpl = LESSON_TPLS["lesson_detail"]
        lesson_built = lgen.generate(
            build_verification_context(),
            LessonOverlayParams(round_kind="detail"),
            lgen.DataModel(),
            ltpl.wording,
            ltpl.steps[0],
            random.Random(1),
        )
        lesson_samples = lgen.sample_responses(lesson_built, lesson_built.key)
        assert all(lgen.check(lesson_built.key, resp).correct is True for resp in lesson_samples.valid)
        assert all(lgen.check(lesson_built.key, resp).correct is False for resp in lesson_samples.invalid)
    monkeypatch.setattr(
        ov_fam,
        "_lesson_built_from_item",
        lambda kind, ov, item, rng, choices: (_ for _ in ()).throw(CannotBuild("dup")),
    )
    with pytest.raises(CannotBuild, match="no lesson could build a clean"):
        ov_fam._build_lesson_built("detail", random.Random(0), 2, overlays=LESSONS)
    monkeypatch.undo()
    ov_bad = LESSONS[0].model_copy(update={"affordances": ()})
    assert ov_fam._LessonPoolCache((ov_bad,)).pool("detail") == ()
    ov_story_bad = STORIES[0].model_copy(update={"overlay_kind": "spoken_lesson"})
    assert ov_fam._StoryPoolCache((ov_story_bad,)).pool("first") == ()


def test_pack_story_and_pack_lesson_convert_to_overlays() -> None:
    import json

    from flashtap.content.model import PackLesson, PackStory, StoryQuestion
    from flashtap.templates.overlays import pack_lesson_to_overlay, pack_story_to_overlay

    story = PackStory(
        id="synth-Pack-1",
        title="Pip by the pond",
        band="L0.1",
        paragraphs=("Pip saw a boat. It sailed fast.",),
        questions=(
            StoryQuestion(
                id="q1",
                kind="detail",
                skill="english.comprehension.literal",
                prompt="What did Pip see?",
                choices=("a boat", "a kite"),
                key="a boat",
                evidence=(1,),
            ),
            StoryQuestion(
                id="q2",
                kind="sequence",
                skill="english.comprehension.literal",
                prompt="Order it.",
                choices=("a boat", "a kite"),
                key="a boat > a kite",
                evidence=(1,),
            ),
        ),
        structure="{}",
    )
    ov_s = pack_story_to_overlay(story, source_version=2)
    assert ov_s.id == "synth-pack-1"
    assert pack_id_of(ov_s) == "synth-Pack-1"
    assert ov_s.provenance.source_version == 2
    assert len(overlay_to_story(ov_s).questions) == 2

    from strata_python import readaloud

    lesson_obj = overlay_to_lesson(LESSONS[0])
    lesson = PackLesson(
        id="synth-Lesson-1",
        title=lesson_obj.title,
        skill=lesson_obj.skill,
        band="L0.1",
        lesson=json.dumps(readaloud.encode(lesson_obj)),
    )
    ov_l = pack_lesson_to_overlay(lesson, source_version=3)
    assert ov_l.id == "synth-lesson-seasons"
    assert ov_l.provenance.source_version == 3


def test_db_overlay_caches_load_filter_and_miss_cleanly() -> None:
    from strata_python.db.scratch import scratch_database
    from strata_python.db.testing import scratch_engine

    from flashtap.learners import db as learner_db
    from flashtap.templates import native_body

    ov_fam.clear_overlay_caches()
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            with native_body.use_engine_if_unscoped(lambda: eng):
                assert ov_fam._active_story_cache().overlays == ()
                assert ov_fam._active_lesson_cache().overlays == ()
                syn.seed_synthetic_db(eng, templates=[], include_overlays=True)
                sc1 = ov_fam._active_story_cache()
                sc2 = ov_fam._active_story_cache()
                assert sc1 is sc2
                assert sc1.pool("first", overlay_id=STORIES[0].id)
                assert sc1.pool("first", overlay_id="no-such-story") == ()
                key_before = ov_fam._overlay_cache_key("story")
                OverlayStore(eng, models.OVERLAYS).publish(STORIES[0].id, 1)
                key_after = ov_fam._overlay_cache_key("story")
                assert key_after != key_before
                sc3 = ov_fam._active_story_cache()
                assert sc3 is not sc1
                lc1 = ov_fam._active_lesson_cache()
                lc2 = ov_fam._active_lesson_cache()
                assert lc1 is lc2
                skill = overlay_to_lesson(LESSONS[0]).skill
                assert lc1.pool("detail", skill=skill, overlay_id=LESSONS[0].id)
                assert lc1.pool("detail", overlay_id="no-such-lesson") == ()
                ov_fam.clear_overlay_caches()
        finally:
            eng.dispose()
    with scratch_database(False) as empty_url:
        empty_eng = scratch_engine(empty_url)
        try:
            with native_body.use_engine_if_unscoped(lambda: empty_eng):
                assert ov_fam._overlay_cache_key("story") is None
        finally:
            empty_eng.dispose()


def test_overlay_builder_refuses_duplicate_or_insufficient_items(monkeypatch: pytest.MonkeyPatch) -> None:
    from strata_python.stories.rounds import Card, Item

    dup_order = Item(
        round="order",
        prompt="Order",
        cards=(Card(id="a", text="Same"), Card(id="b", text="same")),
        key=("a", "b"),
        evidence=(),
    )
    one_cause = Item(
        round="cause",
        prompt="Cause",
        cards=(Card(id="a", text="A"),),
        targets=(Card(id="b", text="B"),),
        key=(("a", "b"),),
        evidence=(),
    )
    ambig_scene = Item(
        round="scene",
        prompt="Scene",
        cards=(Card(id="a", text="Cup"), Card(id="b", text="Cup")),
        targets=(Card(id="p1", text="Table"), Card(id="p2", text="Shelf")),
        key={"a": "p1", "b": "p2"},
        evidence=(),
    )
    for item, fn in (
        (dup_order, lambda c, r, ch: ov_fam._build_in_order("order", c, r, ch)),
        (one_cause, ov_fam._build_cause),
        (ambig_scene, ov_fam._build_scene),
    ):
        monkeypatch.setattr(ov_fam, "_derive_story_item", lambda *_a, _it=item, **_kw: _it)
        with pytest.raises(CannotBuild):
            fn(ov_fam._StoryPoolCache(STORIES), random.Random(0), 4)


def test_overlay_pool_skips_unbuildable_and_who_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    from strata_python.stories.model import Entity, Event, Story

    sc = ov_fam._StoryPoolCache(STORIES)
    monkeypatch.setattr(ov_fam, "_derive_story_item", lambda *_a, **_kw: (_ for _ in ()).throw(CannotBuild("skip")))
    assert sc.pool("first") == ()
    lc = ov_fam._LessonPoolCache(LESSONS)
    monkeypatch.setattr(ov_fam, "_derive_lesson_item", lambda *_a, **_kw: (_ for _ in ()).throw(CannotBuild("skip")))
    assert lc.pool("detail") == ()

    one_char = Story(
        id="s1",
        title="One",
        level="reception",
        sentences=(),
        entities=(Entity(id="c1", name="Pip", kind="character"),),
    )
    with pytest.raises(CannotBuild, match="two characters"):
        ov_fam._who(one_char, random.Random(0), 4)
    two_chars_no_cap = Story(
        id="s2",
        title="Two",
        level="reception",
        sentences=(),
        entities=(Entity(id="c1", name="Pip", kind="character"), Entity(id="c2", name="Bo", kind="character")),
        events=(Event(id="e1", action="ran", sentence="s1", actor="c1", caption="Ran fast"),),
    )
    with pytest.raises(CannotBuild, match="caption begins with"):
        ov_fam._who(two_chars_no_cap, random.Random(0), 4)


def test_expand_candidates_reads_active_overlay_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from strata_python.templates import overlay as shared_overlay

    from flashtap.templates.runtime import expand_candidates, templates_from_specs

    base_lesson = syn.synthetic_lesson_templates_all_kinds()["lesson_detail"]
    lesson_tpl = base_lesson.model_copy(
        update={
            "id": "dyn_lesson",
            "curriculum": base_lesson.curriculum.model_copy(update={"skills": (), "dynamic_skills": True}),
        }
    )
    story_base = syn.synthetic_story_templates_all_kinds()[Mode.STORY_ANSWER]
    story_tpl = story_base.model_copy(
        update={
            "id": "dyn_story",
            "curriculum": story_base.curriculum.model_copy(update={"skills": (), "dynamic_skills": True}),
        }
    )
    other_tpl = story_tpl.model_copy(update={"id": "dyn_other"})
    catalog = templates_from_specs([lesson_tpl, story_tpl], status="live")
    with ov_fam.use_overlay_pool(stories=STORIES, lessons=LESSONS):
        expanded = expand_candidates(catalog)
    assert any(t.id == "dyn_lesson" for t in expanded)
    assert any(t.id == "dyn_story" for t in expanded)

    orig_extract = shared_overlay.extract_overlay_binding
    monkeypatch.setattr(
        shared_overlay,
        "extract_overlay_binding",
        lambda tpl: SimpleNamespace(overlay_kind="other") if tpl.id == "dyn_other" else orig_extract(tpl),
    )
    other_catalog = templates_from_specs([other_tpl], status="live")
    with ov_fam.use_overlay_pool(stories=STORIES, lessons=LESSONS):
        assert expand_candidates(other_catalog) == []


@pytest.mark.parametrize("kind", ["answer", "heard", "who", "first", "truefalse"])
def test_a_wrong_tap_on_a_story_asks_again_without_telling_the_answer_or_the_story(kind: str) -> None:
    with use_overlay_pool(stories=STORIES):
        for seed in range(8):
            body = ov_fam.build_story_body(kind, random.Random(seed), 3)  # type: ignore[arg-type]
            right = next(o for o in body.options if o.correct)
            for wrong in (o for o in body.options if not o.correct):
                assert wrong.feedback.startswith("Not that one. ")
                assert f"it was {right.word}" not in wrong.feedback
                assert len(wrong.feedback) < len(body.say) + 90
            if kind == "truefalse":
                assert "Is this true? " in body.say


@pytest.mark.parametrize("kind", ["order", "route"])
def test_a_story_put_in_order_has_as_many_places_as_the_step_asks(kind: str) -> None:
    with use_overlay_pool(stories=STORIES):
        for seed in range(8):
            body = ov_fam.build_story_body(kind, random.Random(seed), 3)  # type: ignore[arg-type]
            assert len(body.places) == 3
            assert {p.id for p in body.pieces} == {t for place in body.places for t in place.takes}


def test_story_tiles_are_drawn_only_when_every_one_names_a_picture_word() -> None:
    drawn = ov_fam._pictures(["a frog", "a duck"])  # pyright: ignore[reportPrivateUsage]
    assert all(drawn)
    assert len(set(drawn)) == 2
    assert ov_fam._pictures(["a frog", "happy"]) == [None, None]  # pyright: ignore[reportPrivateUsage]
    assert ov_fam._pictures(["a frog", "the frog"]) == [None, None]  # pyright: ignore[reportPrivateUsage]
    ref = ov_fam._drawn(drawn[0])  # pyright: ignore[reportPrivateUsage]
    assert ref.endswith(":frog")
    assert ov_fam._drawn(None) == ""  # pyright: ignore[reportPrivateUsage]
