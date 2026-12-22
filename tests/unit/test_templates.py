"""Unit tests for `flashtap.templates`, `TRANSFER` shadowing fix, and `web/src/api.ts:MODES` parity."""

from __future__ import annotations

import json
import random
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import Step, Wording, verify_template
from strata_python.templates.store import TemplateStore

from flashtap import cli, rounds, voice
from flashtap.learners import db as learner_db
from flashtap.learners import models, transfer
from flashtap.learners.evidence import Event, SkillUse
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import (
    LEGACY_SKILL_ALIASES,
    NATIVE_BUILDERS,
    PoolPickParams,
    build_verification_context,
    canonical_skill,
    default_registry,
    export_release_bundle,
    import_release_bundle,
    pool_pick,
    seed_database,
    spec_to_template,
    strip_icon_prefix,
)
from flashtap.templates import api as templates_api
from flashtap.templates.registry import (
    PoolPickGenerator,
    _pick_lead,
    _pick_text,
    picture_or_none,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_transfer_shadowing_fixed_and_nm_preserved() -> None:
    assert rounds.TRANSFER["science.earth.seasons"] is Mode.SEASON_AFTER
    assert rounds.TRANSFER["science.materials.properties"] is Mode.WHICH_FLOATS
    assert rounds.TRANSFERS["science.earth.seasons"] == (
        Mode.SEASON_AFTER,
        Mode.LESSON_NEW_SCIENCE_EARTH_SEASONS,
    )
    assert rounds.TRANSFERS["science.materials.properties"] == (
        Mode.WHICH_FLOATS,
        Mode.LESSON_NEW_SCIENCE_MATERIALS_PROPERTIES,
    )
    now = datetime(2026, 12, 21, tzinfo=UTC)
    for mode_val in ("season_after", "lesson_new_science_earth_seasons"):
        ev = Event(
            event_id="e1",
            session_id="s1",
            mode=mode_val,
            version=1,
            choices=2,
            seed=1,
            mechanic="select_one",
            options=2,
            skills=[SkillUse(skill="science.earth.seasons", role="primary")],
            asked="next",
            presented_at=now,
            answered_at=now,
            first_answer={"option": "a"},
            first_correct=True,
            tries=1,
            outcome="right",
        )
        assert transfer.is_transfer(ev, "science.earth.seasons", "primary") is True

    # Aggregated transfer labels reflect the modes that actually contributed attempts.
    from flashtap.learners.evidence import Use

    lesson_ev = Event(
        event_id="e2",
        session_id="s1",
        mode="lesson_new_science_earth_seasons",
        version=1,
        choices=2,
        seed=1,
        mechanic="select_one",
        options=2,
        skills=[SkillUse(skill="science.earth.seasons", role="primary")],
        asked="next",
        presented_at=now,
        answered_at=now,
        first_answer={"option": "a"},
        first_correct=True,
        tries=1,
        outcome="right",
    )
    dedicated_ev = lesson_ev.model_copy(update={"event_id": "e3", "mode": "season_after"})
    lesson_only = transfer.transfer(
        "science.earth.seasons",
        [Use(event=lesson_ev, skill="science.earth.seasons", role="primary", counted=True, why="")],
    )
    assert lesson_only is not None
    assert lesson_only.mode is Mode.LESSON_NEW_SCIENCE_EARTH_SEASONS
    assert lesson_only.name == rounds.TEMPLATES[Mode.LESSON_NEW_SCIENCE_EARTH_SEASONS].name
    both = transfer.transfer(
        "science.earth.seasons",
        [
            Use(event=dedicated_ev, skill="science.earth.seasons", role="primary", counted=True, why=""),
            Use(event=lesson_ev, skill="science.earth.seasons", role="primary", counted=True, why=""),
        ],
    )
    assert both is not None
    assert both.mode is Mode.SEASON_AFTER
    assert rounds.TEMPLATES[Mode.SEASON_AFTER].name in both.name
    assert rounds.TEMPLATES[Mode.LESSON_NEW_SCIENCE_EARTH_SEASONS].name in both.name
    none_tried = transfer.transfer("science.earth.seasons", [])
    assert none_tried is not None
    assert none_tried.mode is Mode.SEASON_AFTER
    assert none_tried.name == rounds.TEMPLATES[Mode.SEASON_AFTER].name


def test_web_modes_match_enabled_practice_plus_mixed() -> None:
    api_ts = (REPO_ROOT / "web" / "src" / "api.ts").read_text(encoding="utf-8")
    m = re.search(r"export const MODES = \[(.*?)\] as const", api_ts, re.S)
    assert m is not None
    web_modes = re.findall(r"'([^']+)'", m.group(1))
    assert len(web_modes) == len(set(web_modes))
    expected = {mode.value for mode in rounds.ENABLED_PRACTICE} | {Mode.MIXED.value}
    assert set(web_modes) == expected


def test_canonical_skill_and_icon_helpers() -> None:
    assert LEGACY_SKILL_ALIASES["language.vocabulary.receptive"] == "english.oral.vocabulary_receptive"
    assert canonical_skill("language.vocabulary.receptive") == "english.oral.vocabulary_receptive"
    assert canonical_skill("english.oral.vocabulary_receptive") == "english.oral.vocabulary_receptive"
    assert strip_icon_prefix("noto:dog-face") == "dog-face"
    assert strip_icon_prefix("lucide:clock") == "clock"
    assert strip_icon_prefix("map:uk-countries") == "map:uk-countries"
    from flashtap.templates.registry import normalize_show

    assert normalize_show("") == ""
    assert normalize_show("noto:cat noto:cat") == "cat cat"
    assert normalize_show("noto:cat and dog") == "cat and dog"
    assert normalize_show("3") == "3"
    assert picture_or_none("") is None
    assert picture_or_none("plain word") is None
    assert picture_or_none("noto:cat") == "cat"
    assert picture_or_none("map:uk") == "map:uk"
    assert _pick_text({"a": "alpha"}, "missing") == "alpha"
    assert _pick_lead({"a": ("one",)}, "a") == ("one",)
    assert _pick_lead({"a": ("one",)}, "missing") == ("one",)


@pytest.mark.parametrize("spec_mode", sorted(pool_pick.POOL_PICK_SPECS))
def test_every_native_pool_pick_spec_template_verifies(spec_mode: str) -> None:
    tpl = spec_to_template(Mode(spec_mode))
    ctx = build_verification_context()
    report = verify_template(tpl, default_registry(), ctx, mode="draft", seeds=20)
    assert report.ok, f"{spec_mode} failed verification: {[i.model_dump() for i in report.issues]}"
    assert tpl.generator.ref == "flashtap.pool_pick"
    assert all(not link.skill.startswith("language.") for link in tpl.curriculum.skills)


@pytest.mark.parametrize(
    "mode",
    [
        Mode.COUNTING,
        Mode.GIVE,
        Mode.ORDER,
        Mode.SET_HOURS,
        Mode.MAKE_TALLY,
        Mode.MAKE_PICTOGRAM,
        Mode.MAKE_MIRROR,
        Mode.MIX_COLOURS,
        Mode.COPY_RHYTHM,
        Mode.FIND_COUNTRY,
        Mode.ODD_EVEN,
        Mode.PREDICT_FLOAT,
    ],
)
def test_native_templates_verify_across_scoring_modes(mode: Mode) -> None:
    tpl = NATIVE_BUILDERS[mode](mode)
    ctx = build_verification_context()
    report = verify_template(tpl, default_registry(), ctx, mode="draft", seeds=10)
    assert report.ok, f"{mode.value} failed verification: {[i.model_dump() for i in report.issues]}"


def test_pool_pick_error_and_check_branches() -> None:
    pp = PoolPickGenerator()
    ctx = build_verification_context()
    step = Step(label="Two", scaffolding="supported", choices=2)
    wording = Wording(prompt="Where is {word}?", success="Yes!", wrong="No.")
    assert pp.placeholders(PoolPickParams(pool="no_such_pool"), pp.DataModel()) == pp.placeholders(
        PoolPickParams(pool="no_such_pool"), pp.DataModel()
    )
    with pytest.raises(ValueError, match="Unknown pool"):
        pp.generate(ctx, PoolPickParams(pool="nope"), pp.DataModel(), wording, step, random.Random(1))
    with pytest.raises(ValueError, match="Unknown distractor"):
        pp.generate(
            ctx,
            PoolPickParams(pool="one_category", distractor="nope"),
            pp.DataModel(),
            wording,
            step,
            random.Random(1),
        )
    with pytest.raises(ValueError, match="requires a distractor"):
        pp.generate(ctx, PoolPickParams(pool="one_category"), pp.DataModel(), wording, step, random.Random(1))

    # PoolPick check accepts both option_id and option.
    key: dict[str, Any] = {"option": "cat", "distractors": {"dog": "same_category"}}
    assert pp.check(key, {"option_id": "cat"}).correct is True
    assert pp.check(key, {"option": "cat"}).correct is True
    verdict = pp.check(key, {"option_id": "dog"})
    assert verdict.correct is False
    assert verdict.reason == "same_category"
    assert pp.check(key, {}).correct is False

    from flashtap.templates.registry import legacy_stimulus

    missing_num = rounds.at_level(Mode.MISSING, 0, 1)
    assert "run" in legacy_stimulus(Mode.MISSING, missing_num)
    flash_like = missing_num.model_copy(update={"exposure_ms": 800, "peeks": 2})
    flash_stim = legacy_stimulus(Mode.MISSING, flash_like)
    assert flash_stim["exposure_ms"] == 800
    assert flash_stim["peeks"] == 2
    # PoolPick preserves bare cue picture in BuiltRound.pictures (e.g. same_picture).
    sp_tpl = spec_to_template(Mode.SAME_PICTURE)
    sp_built = pp.generate(
        ctx,
        PoolPickParams.model_validate(sp_tpl.generator.params),
        pp.DataModel(),
        sp_tpl.wording,
        sp_tpl.steps[0],
        random.Random(0),
    )
    assert sp_built.pictures == (sp_built.stimulus["show"],)


def test_seed_export_import_and_snapshots(db_backend: str, tmp_path: Path) -> None:
    with scratch_database(db_backend == "postgres") as src_url, scratch_database(db_backend == "postgres") as dst_url:
        src_eng = scratch_engine(src_url)
        dst_eng = scratch_engine(dst_url)
        try:
            learner_db.PROJECT.upgrade(src_eng)
            learner_db.PROJECT.upgrade(dst_eng)
            counts = seed_database(src_eng)
            assert counts["native"] == len(NATIVE_BUILDERS) + 4
            assert counts["legacy"] == 0
            assert counts["snapshots"] == 5
            assert counts["overlays"] == 83
            again = seed_database(src_eng)
            assert again["native"] == 0
            assert again["skipped"] == len(NATIVE_BUILDERS) + 4

            # Build verification context using pinned DB snapshots + voice store.
            vs = voice.Store(tmp_path / "voice")
            ctx = build_verification_context(src_eng, voice_store=vs)
            assert ctx.available_clips == frozenset()
            assert "etch_manifest" in ctx.snapshots

            store = TemplateStore(src_eng, models.TEMPLATES)
            store.publish("matching", 1, note="ready")
            # Also publish a template with an input picture ref to cover export asset collection.
            map_tpl = spec_to_template(Mode.COLOURS).model_dump(mode="json")
            map_tpl["id"] = "colours_with_pic"
            map_tpl["inputs"]["map"] = {"source": "etch", "picture": "map:uk", "look": "early"}
            from strata_python.templates import RoundTemplate

            ver = store.save_version(RoundTemplate.model_validate(map_tpl), author="human")
            store.publish("colours_with_pic", ver.version)

            # Test export excludes personalized talk lines and includes only public lines.
            vs.root.mkdir(parents=True, exist_ok=True)
            vs.manifest_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "clips": {
                            "hi": {
                                "file": "clips/abc.wav",
                                "source": "generated",
                                "voice": "bf_emma",
                                "seconds": 0.5,
                                "made": "2026-12-21T00:00:00Z",
                            },
                            "Brilliant, Fox!": {
                                "file": "clips/priv.wav",
                                "source": "generated",
                                "voice": "bf_emma",
                                "seconds": 0.5,
                                "made": "2026-12-21T00:00:00Z",
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            # Without lines.json, nothing from the voice manifest is exported.
            assert (
                export_release_bundle(src_eng, release_id="test-rel-no-lines", voice_store=vs)["voice_manifest"] == {}
            )
            (vs.root / voice.LINES_FILE).write_text(
                json.dumps({"key": "k", "lines": ["hi"], "kinds": {}}),
                encoding="utf-8",
            )
            exported = export_release_bundle(src_eng, release_id="test-rel-1", voice_store=vs)
            assert export_release_bundle(src_eng, release_id="test-rel-no-voice")["voice_manifest"] == {}
            assert export_release_bundle(
                src_eng, release_id="test-rel-explicit", voice_store=vs, allowed_voice_lines=["hi"]
            )["voice_manifest"] == {"hi": "voice/clips/abc.wav"}
            assert len(exported["templates"]) == 2
            assert exported["voice_manifest"] == {"hi": "voice/clips/abc.wav"}
            asset_names = {a["name"] for a in exported["etch_assets"]}
            assert {"cow", "map:uk"} <= asset_names

            # Snapshot restoration binds strictly to DB payloads (replaces packaged assets, rejects bad payloads).
            bad_snap_url = src_url
            del bad_snap_url
            bad_store = TemplateStore(dst_eng, models.TEMPLATES)
            bad_store.save_snapshot("curriculum_bundle", "bad1", {}, {"skills": []})
            with pytest.raises(ValueError, match="skills, misconceptions, and scales"):
                build_verification_context(dst_eng)
            bad_store.save_snapshot("curriculum_bundle", "bad2", {}, "not-a-dict")
            with pytest.raises(ValueError, match="must be an object"):
                build_verification_context(dst_eng)
            bad_store.save_snapshot(
                "curriculum_bundle", "bad3", {}, {"skills": [], "misconceptions": [], "scales": {"s": "oops"}}
            )
            with pytest.raises(ValueError, match="must be a list"):
                build_verification_context(dst_eng)
            # Clear bad snapshots before real import.
            with dst_eng.begin() as conn:
                conn.execute(models.TEMPLATES.snapshots.delete())

            # Seed dst with a draft matching version so import promotes existing latest after publish verification.
            dst_store = TemplateStore(dst_eng, models.TEMPLATES)
            dst_store.save_version(spec_to_template(Mode.MATCHING), author="migration")
            imported = import_release_bundle(dst_eng, exported, seeds=5)
            assert imported["templates"] == 1
            assert imported["skipped"] == 1
            assert imported["published"] == 2
            assert imported["staged"] == 0
            assert imported["failed"] == []
            assert imported["snapshots"] == 5
            tpl = dst_store.get_template("matching")
            assert tpl is not None
            assert tpl.status == "live"
            assert tpl.live_version == 1

            # Restored context uses DB snapshots strictly (etch_manifest replaces packaged assets rather than merging).
            dst_store.save_snapshot("etch_manifest", "only-one", {}, {"only-pic": {"look": "early", "regions": []}})
            restored_ctx = build_verification_context(dst_eng)
            assert list(restored_ctx.etch_assets) == ["only-pic"]
            dst_store.save_snapshot("etch_manifest", "bad-etch", {}, "oops")
            with pytest.raises(ValueError, match="etch_manifest"):
                build_verification_context(dst_eng)
            dst_store.save_snapshot("etch_manifest", "bad-etch2", {}, {"a": "oops"})
            with pytest.raises(ValueError, match="entry 'a'"):
                build_verification_context(dst_eng)
            dst_store.save_snapshot("wordlist:picture-words", "bad-wl", {}, "oops")
            with pytest.raises(ValueError, match="wordlist:picture-words"):
                build_verification_context(dst_eng)
            dst_store.save_snapshot("wordlist:picture-words", "bad-wl2", {}, {"w": "oops"})
            with pytest.raises(ValueError, match="entry 'w'"):
                build_verification_context(dst_eng)
            # Re-import original snapshots cleanly (remove bad test snapshots so latest_snapshot sees the valid ones).
            with dst_eng.begin() as conn:
                conn.execute(models.TEMPLATES.snapshots.delete())
            with pytest.raises(ValueError, match="at least 1"):
                import_release_bundle(dst_eng, exported, seeds=0)

            reimported = import_release_bundle(dst_eng, exported, seeds=5)
            assert reimported["templates"] == 0
            assert reimported["skipped"] == 2
            assert reimported["published"] == 0

            # If a draft B is saved after live A, re-importing A skips without appending or moving either pointer.
            draft_b = spec_to_template(Mode.MATCHING).model_dump(mode="json")
            draft_b["title"] = "Matching Draft B"
            draft_ver = dst_store.save_version(RoundTemplate.model_validate(draft_b), author="human")
            reimport_a = import_release_bundle(dst_eng, exported, seeds=5)
            assert reimport_a["templates"] == 0
            assert reimport_a["skipped"] == 2
            after_a = dst_store.get_template("matching")
            assert after_a is not None
            assert after_a.live_version == 1
            assert after_a.latest_version == draft_ver.version

            # Stage-only import (publish=False) does not promote live.
            stage_spec = spec_to_template(Mode.COLOURS).model_dump(mode="json")
            stage_spec["id"] = "staged_only"
            stage_bundle = {
                "input_snapshots": exported["input_snapshots"],
                "templates": [{"spec": stage_spec, "content_hash": "stage-hash"}],
            }
            staged_res = import_release_bundle(dst_eng, stage_bundle, publish=False)
            assert staged_res["staged"] == 1
            assert staged_res["published"] == 0

            # Destination publish verification failure keeps imported version staged instead of promoting live.
            needs_clips = spec_to_template(Mode.MATCHING).model_dump(mode="json")
            needs_clips["id"] = "needs_clips"
            needs_clips["scheduling"]["requires_audio_clips"] = True
            fail_bundle = {
                "input_snapshots": exported["input_snapshots"],
                "templates": [{"spec": needs_clips, "content_hash": "clips-hash"}],
            }
            empty_vs = voice.Store(tmp_path / "empty_voice")
            failed_res = import_release_bundle(dst_eng, fail_bundle, voice_store=empty_vs, seeds=5)
            assert failed_res["staged"] == 1
            assert failed_res["published"] == 0
            assert failed_res["failed"] == ["needs_clips"]
            nc_tpl = dst_store.get_template("needs_clips")
            assert nc_tpl is not None
            assert nc_tpl.live_version is None

            # Spoofed content_hash alone is ignored (importer recomputes canonical SHA-256 from spec).
            spoofed_bundle = {
                **exported,
                "templates": [{**exported["templates"][0], "content_hash": "changed"}],
            }
            assert import_release_bundle(dst_eng, spoofed_bundle, seeds=5)["skipped"] == 1
            # Mutate spec to exercise re-importing a real new revision over an existing template.
            updated_spec = {**exported["templates"][0]["spec"], "title": "Updated title"}
            updated_bundle = {
                **exported,
                "templates": [{**exported["templates"][0], "spec": updated_spec}],
            }
            assert import_release_bundle(dst_eng, updated_bundle, seeds=5)["templates"] == 1
        finally:
            src_eng.dispose()
            dst_eng.dispose()


def test_seed_preserves_legacy_round_status_live_and_include_drafts_round_trip(db_backend: str) -> None:
    import datetime

    from sqlalchemy import insert

    with scratch_database(db_backend == "postgres") as src_url, scratch_database(db_backend == "postgres") as dst_url:
        src_eng = scratch_engine(src_url)
        dst_eng = scratch_engine(dst_url)
        try:
            learner_db.PROJECT.upgrade(src_eng)
            learner_db.PROJECT.upgrade(dst_eng)
            now = datetime.datetime.now(datetime.UTC)
            with src_eng.begin() as conn:
                conn.execute(
                    insert(models.RoundStatus),
                    [
                        {"mode": "matching", "status": "live", "note": "live before cutover", "changed_at": now},
                        {"mode": "colours", "status": "draft", "note": "draft before cutover", "changed_at": now},
                    ],
                )
            counts = seed_database(src_eng)
            assert counts["live_migrated"] == 1
            src_store = TemplateStore(src_eng, models.TEMPLATES)
            matching_row = src_store.get_template("matching")
            colours_row = src_store.get_template("colours")
            assert matching_row is not None
            assert (matching_row.status, matching_row.live_version) == ("live", 1)
            assert colours_row is not None
            assert (colours_row.status, colours_row.live_version) == ("draft", None)

            full_bundle = export_release_bundle(src_eng, release_id="rel-full-status", include_drafts=True)
            assert len(full_bundle["templates"]) == len(NATIVE_BUILDERS) + 4
            assert len(full_bundle["overlays"]) == 83
            by_id = {t["template_id"]: t for t in full_bundle["templates"]}
            assert (by_id["matching"]["status"], by_id["matching"]["live_version"]) == ("live", 1)
            assert (by_id["colours"]["status"], by_id["colours"]["live_version"]) == ("draft", None)

            # Import into clean destination DB preserves live vs draft without auto-publishing drafts.
            imported = import_release_bundle(dst_eng, full_bundle, seeds=5, publish=True)
            assert imported["published"] == 1
            assert imported["staged"] == len(NATIVE_BUILDERS) + 3
            assert imported["failed"] == []
            assert imported["overlays"] == 83
            assert imported["overlays_published"] == 0
            dst_store = TemplateStore(dst_eng, models.TEMPLATES)
            dst_matching = dst_store.get_template("matching")
            dst_colours = dst_store.get_template("colours")
            assert dst_matching is not None
            assert (dst_matching.status, dst_matching.live_version) == ("live", 1)
            assert dst_colours is not None
            assert (dst_colours.status, dst_colours.live_version) == ("draft", None)

            # Re-seeding promotes an existing never-published migration draft if round_status marks it live,
            # while leaving already-live or intentionally demoted rows untouched.
            with dst_eng.begin() as conn:
                conn.execute(
                    insert(models.RoundStatus),
                    [{"mode": "colours", "status": "live", "note": "live in legacy table", "changed_at": now}],
                )
            reseed = seed_database(dst_eng)
            assert reseed["live_migrated"] == 1
            colours_after = dst_store.get_template("colours")
            assert colours_after is not None
            assert (colours_after.status, colours_after.live_version) == ("live", 1)
        finally:
            src_eng.dispose()
            dst_eng.dispose()


def test_templates_api_and_routes_unit() -> None:
    app = create_app()
    with TestClient(app) as client:
        caps = client.get("/api/v1/templates/capabilities")
        assert caps.status_code == 200
        assert "flashtap.pool_pick" in {g["ref"] for g in caps.json()["generators"]}

        tpl = spec_to_template(Mode.MATCHING).model_dump(mode="json")
        v_resp = client.post("/api/v1/templates/verify", json={"spec": tpl, "mode": "draft", "seeds": 5})
        assert v_resp.status_code == 200
        assert v_resp.json()["ok"] is True

        bad = {**tpl, "wording": {**tpl["wording"], "prompt": "Where is the {nope}?"}}
        bad_save = client.post("/api/v1/templates/matching/versions", json={"spec": bad, "seeds": 5})
        assert bad_save.status_code == 400
        assert bad_save.json()["ok"] is False

        mismatch = client.post("/api/v1/templates/other_id/versions", json={"spec": tpl, "seeds": 5})
        assert mismatch.status_code == 400

        saved = client.post("/api/v1/templates/matching/versions", json={"spec": tpl, "seeds": 5})
        assert saved.status_code == 201
        assert saved.json()["version"]["version"] == 1

        assert len(client.get("/api/v1/templates?status=draft").json()) == 1
        assert client.get("/api/v1/templates/matching").status_code == 200
        assert client.get("/api/v1/templates/nope").status_code == 404
        assert client.post("/api/v1/templates/matching/versions/1/verify", json={"seeds": 5}).status_code == 200
        assert client.post("/api/v1/templates/matching/versions/99/verify", json={"seeds": 5}).status_code == 404
        assert client.post("/api/v1/templates/matching/publish", json={"version": 99, "seeds": 5}).status_code == 404
        # Zero seeds are rejected for save and publish so sweep/clip checks cannot be skipped.
        assert client.post("/api/v1/templates/matching/versions", json={"spec": tpl, "seeds": 0}).status_code == 422
        assert client.post("/api/v1/templates/matching/publish", json={"version": 1, "seeds": 0}).status_code == 422

        # Concurrent save IntegrityError retries and maps persistent conflicts to HTTP 409.
        from unittest.mock import patch

        from sqlalchemy.exc import IntegrityError

        err = IntegrityError("insert", {}, Exception("dup"))
        with patch.object(TemplateStore, "save_version", side_effect=err):
            conflict = client.post("/api/v1/templates/matching/versions", json={"spec": tpl, "seeds": 5})
        assert conflict.status_code == 409

        # Publishing a version whose publish-mode check fails returns 400 with the report.
        unpublishable = spec_to_template(Mode.MATCHING).model_dump(mode="json")
        unpublishable["id"] = "bad_pub"
        unpublishable["scheduling"]["requires_audio_clips"] = True
        assert (
            client.post("/api/v1/templates/bad_pub/versions", json={"spec": unpublishable, "seeds": 5}).status_code
            == 201
        )
        fail_pub = client.post("/api/v1/templates/bad_pub/publish", json={"version": 1, "seeds": 5})
        assert fail_pub.status_code == 400
        assert fail_pub.json()["ok"] is False

        pub = client.post("/api/v1/templates/matching/publish", json={"version": 1, "note": "live", "seeds": 5})
        assert pub.status_code == 200
        assert pub.json()["template"]["status"] == "live"
        eng = learner_db.open_engine()
        try:
            assert templates_api.get_template(eng, "matching") is not None
        finally:
            eng.dispose()


def test_templates_cli_in_process(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tpl_path = tmp_path / "matching.json"
    bad_path = tmp_path / "bad.json"
    bundle_path = tmp_path / "bundle.json"
    valid_spec = spec_to_template(Mode.MATCHING).model_dump(mode="json")
    bad_spec = {**valid_spec, "wording": {**valid_spec["wording"], "prompt": "Bad {oops}?"}}
    tpl_path.write_text(json.dumps(valid_spec), encoding="utf-8")
    bad_path.write_text(json.dumps(bad_spec), encoding="utf-8")

    assert cli.main(["templates", "capabilities"]) == 0
    assert "flashtap.pool_pick" in capsys.readouterr().out
    assert cli.main(["templates", "capabilities", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["input_sources"]

    assert cli.main(["templates", "verify", "--file", str(tpl_path), "--seeds", "5"]) == 0
    assert ": ok" in capsys.readouterr().out
    assert cli.main(["templates", "verify", "--file", str(bad_path), "--seeds", "5"]) == 1
    assert "WORDING_UNKNOWN_PLACEHOLDER" in capsys.readouterr().out
    assert cli.main(["templates", "verify", "--file", str(tpl_path), "--seeds", "5", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    for bad_seeds in ("0", "-1"):
        with pytest.raises(SystemExit) as exc_info:
            cli.main(["templates", "verify", "--file", str(tpl_path), "--seeds", bad_seeds])
        assert exc_info.value.code == 2

    assert cli.main(["templates", "seed", "--native-only"]) == 0
    assert "seeded" in capsys.readouterr().out
    assert cli.main(["templates", "seed", "--native-only", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["skipped"] == len(NATIVE_BUILDERS) + 4

    assert cli.main(["templates", "export", "--out", str(bundle_path), "--release-id", "r1"]) == 0
    assert "exported" in capsys.readouterr().out
    full_bundle_path = tmp_path / "full_bundle.json"
    assert (
        cli.main(["templates", "export", "--out", str(full_bundle_path), "--release-id", "r-full", "--include-drafts"])
        == 0
    )
    full_export_out = capsys.readouterr().out
    assert "including drafts" in full_export_out
    assert "overlay(s)" in full_export_out
    full_data = json.loads(full_bundle_path.read_text(encoding="utf-8"))
    assert len(full_data["templates"]) == len(NATIVE_BUILDERS) + 4
    assert len(full_data["overlays"]) == 83
    assert all(t["status"] == "draft" and t["live_version"] is None for t in full_data["templates"])
    assert cli.main(["templates", "import", str(full_bundle_path)]) == 0
    assert "overlays" in capsys.readouterr().out
    assert cli.main(["templates", "import", str(bundle_path)]) == 0
    assert "imported" in capsys.readouterr().out
    assert cli.main(["templates", "import", str(bundle_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["snapshots"] == 5
    fail_bundle_path = tmp_path / "fail_bundle.json"
    bad_clip_spec = spec_to_template(Mode.MATCHING).model_dump(mode="json")
    bad_clip_spec["id"] = "cli_needs_clips"
    bad_clip_spec["scheduling"]["requires_audio_clips"] = True
    fail_bundle_path.write_text(
        json.dumps({"input_snapshots": {}, "templates": [{"spec": bad_clip_spec, "content_hash": "ch"}]}),
        encoding="utf-8",
    )
    assert cli.main(["templates", "import", str(fail_bundle_path), "--seeds", "5"]) == 1
    assert "failed publish verification" in capsys.readouterr().out


def test_default_registry_contains_all_68_generators() -> None:
    assert len(NATIVE_BUILDERS) == 284
    refs = {g["ref"] for g in default_registry().capabilities()}
    assert "flashtap.legacy" not in refs
    assert {
        "flashtap.pool_pick",
        "flashtap.hotspot_map",
        "flashtap.cycle_wheel",
        "flashtap.clock_set",
        "flashtap.clock_read",
        "flashtap.experiment",
        "flashtap.colour_mix",
        "flashtap.chart_build",
        "flashtap.stamp_mirror",
        "flashtap.step_rhythm",
        "flashtap.robot_grid",
        "flashtap.beat_tap",
        "flashtap.steady_beat",
        "flashtap.tone_compare",
        "flashtap.tone_words",
        "flashtap.mirror_side",
        "flashtap.which_rhythm",
        "flashtap.charts",
        "flashtap.dates",
        "flashtap.timekeeping",
        "flashtap.fraction_shape",
        "flashtap.fraction_give",
        "flashtap.fair_share",
        "flashtap.measure_pick",
        "flashtap.money_pick",
        "flashtap.solid_pick",
        "flashtap.turn_pick",
        "flashtap.pattern_next",
        "flashtap.row_position",
        "flashtap.size_arrange",
        "flashtap.structured_maths",
        "flashtap.calculation",
        "flashtap.equations",
        "flashtap.counting_sequence",
        "flashtap.early_quantity",
        "flashtap.arrangement_maths",
        "flashtap.choose",
        "flashtap.er_words",
        "flashtap.opposites",
        "flashtap.print_concepts",
        "flashtap.spelling_build",
        "flashtap.spelling_choice",
        "flashtap.phonics_blend",
        "flashtap.phonics_letters",
        "flashtap.phonics_words",
        "flashtap.phonics_group",
        "flashtap.phonics_robot",
        "flashtap.phase4",
        "flashtap.digraph_pair",
        "flashtap.story_overlay",
        "flashtap.lesson_overlay",
        "flashtap.cluster_decode",
        "flashtap.sentence_read",
        "flashtap.mirror_letters",
        "flashtap.grapheme_sound",
        "flashtap.last_number_check",
        "flashtap.one_to_one_check",
        "flashtap.verbal_direction",
        "flashtap.science_classify",
        "strata.maths.number_pyramid",
        "strata.maths.bar_model",
        "strata.maths.fact_family",
        "strata.maths.column_addition",
        "strata.maths.missing_equation",
        "strata.maths.comparison_signs",
        "strata.maths.number_sequence",
        "strata.maths.operation_chain",
        "strata.maths.fraction_shading",
        "strata.maths.number_grid",
        "strata.maths.place_value",
        "strata.maths.number_order",
        "strata.maths.classification",
        "strata.maths.branching_arrows",
        "strata.maths.missing_digit",
        "strata.maths.measurement_conversion",
        "strata.maths.roman_numerals",
        "strata.maths.factor_list",
        "strata.maths.prime_list",
        "strata.maths.shape_properties",
        "strata.maths.fold_lines",
    } <= refs
