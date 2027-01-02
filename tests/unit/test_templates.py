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
from sqlalchemy.exc import IntegrityError
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import RoundTemplate, Step, Wording, verify_template
from strata_python.templates.store import TemplateStore

from flashtap import cli, rounds, voice
from flashtap.learners import db as learner_db
from flashtap.learners import models, transfer
from flashtap.learners.evidence import Event, SkillUse, Use
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import (
    LEGACY_SKILL_ALIASES,
    PoolPickParams,
    build_verification_context,
    canonical_skill,
    default_registry,
    export_release_bundle,
    import_release_bundle,
    native_body,
    strip_icon_prefix,
)
from flashtap.templates import api as templates_api
from flashtap.templates.families.overlays import use_overlay_pool
from flashtap.templates.globe import PLACES
from flashtap.templates.registry import (
    PoolPickGenerator,
    _pick_lead,
    _pick_text,
    legacy_stimulus,
    normalize_show,
    picture_or_none,
)
from tests import _synthetic as syn

REPO_ROOT = Path(__file__).resolve().parents[2]
ALL_SYN_TEMPLATES = syn.synthetic_templates_for_all_generators()
LEGACY_SPECS = syn.synthetic_legacy_mode_templates()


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


def test_all_registered_generators_covered_by_synthetic_templates() -> None:
    reg = default_registry()
    all_refs = {g.ref for g in reg.list()}
    assert len(all_refs) == 134
    assert {t.generator.ref for t in ALL_SYN_TEMPLATES} == all_refs


@pytest.mark.parametrize("tpl", ALL_SYN_TEMPLATES, ids=lambda t: t.id)
def test_every_registered_generator_synthetic_template_verifies(tpl: RoundTemplate) -> None:
    ctx = build_verification_context()
    stories = syn.synthetic_story_overlays()
    lessons = syn.synthetic_lesson_overlays()
    with use_overlay_pool(stories=stories, lessons=lessons):
        report = verify_template(tpl, default_registry(), ctx, mode="draft", seeds=10, overlays=(*stories, *lessons))
    assert report.ok, f"{tpl.id} ({tpl.generator.ref}) failed: {[i.model_dump() for i in report.issues]}"
    assert all(not link.skill.startswith("language.") for link in tpl.curriculum.skills)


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

    key: dict[str, Any] = {"option": "cat", "distractors": {"dog": "same_category"}}
    assert pp.check(key, {"option_id": "cat"}).correct is True
    assert pp.check(key, {"option": "cat"}).correct is True
    verdict = pp.check(key, {"option_id": "dog"})
    assert verdict.correct is False
    assert verdict.reason == "same_category"
    assert pp.check(key, {}).correct is False

    with native_body.use_template_specs(LEGACY_SPECS):
        missing_num = rounds.at_level(Mode.MISSING, 0, 1)
    assert "run" in legacy_stimulus(Mode.MISSING, missing_num)
    flash_like = missing_num.model_copy(update={"exposure_ms": 800, "peeks": 2})
    flash_stim = legacy_stimulus(Mode.MISSING, flash_like)
    assert flash_stim["exposure_ms"] == 800
    assert flash_stim["peeks"] == 2

    sp_tpl = LEGACY_SPECS[Mode.SAME_PICTURE.value]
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
            matching_tpl = LEGACY_SPECS[Mode.MATCHING.value]
            colours_tpl = LEGACY_SPECS[Mode.COLOURS.value]
            map_raw = colours_tpl.model_dump(mode="json")
            map_raw["id"] = "colours_with_pic"
            map_raw["inputs"]["map"] = {"source": "etch", "picture": "map:uk", "look": "early"}
            colours_pic_tpl = RoundTemplate.model_validate(map_raw)

            counts = syn.seed_synthetic_db(
                src_eng,
                templates=[matching_tpl, colours_pic_tpl, colours_tpl],
                live_ids=["matching", "colours_with_pic"],
            )
            assert counts == {"templates": 3, "published": 2, "overlays": 4}

            vs = voice.Store(tmp_path / "voice")
            ctx = build_verification_context(src_eng, voice_store=vs)
            assert ctx.available_clips == frozenset()
            assert "etch_manifest" in ctx.snapshots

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
            assert {"star", "map:uk"} <= asset_names

            # Snapshot validation guards.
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
            with dst_eng.begin() as conn:
                conn.execute(models.TEMPLATES.snapshots.delete())

            dst_store = TemplateStore(dst_eng, models.TEMPLATES)
            dst_store.save_version(matching_tpl, author="migration")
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

            dst_store.save_snapshot("etch_manifest", "only-one", {}, {"only-pic": {"look": "early", "regions": []}})
            restored_ctx = build_verification_context(dst_eng)
            assert restored_ctx.etch_assets is not None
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
            with dst_eng.begin() as conn:
                conn.execute(models.TEMPLATES.snapshots.delete())
            with pytest.raises(ValueError, match="at least 1"):
                import_release_bundle(dst_eng, exported, seeds=0)

            reimported = import_release_bundle(dst_eng, exported, seeds=5)
            assert reimported["templates"] == 0
            assert reimported["skipped"] == 2
            assert reimported["published"] == 0

            draft_b = matching_tpl.model_dump(mode="json")
            draft_b["title"] = "Matching Draft B"
            draft_ver = dst_store.save_version(RoundTemplate.model_validate(draft_b), author="human")
            reimport_a = import_release_bundle(dst_eng, exported, seeds=5)
            assert reimport_a["templates"] == 0
            assert reimport_a["skipped"] == 2
            after_a = dst_store.get_template("matching")
            assert after_a is not None
            assert after_a.live_version == 1
            assert after_a.latest_version == draft_ver.version

            # Include-drafts export preserves live vs draft status without auto-publishing drafts.
            full_bundle = export_release_bundle(src_eng, release_id="rel-full-status", include_drafts=True)
            assert len(full_bundle["templates"]) == 3
            assert len(full_bundle["overlays"]) == 4
            by_id = {t["template_id"]: t for t in full_bundle["templates"]}
            assert (by_id["matching"]["status"], by_id["matching"]["live_version"]) == ("live", 1)
            assert (by_id["colours"]["status"], by_id["colours"]["live_version"]) == ("draft", None)

            with scratch_database(db_backend == "postgres") as fresh_url:
                fresh_eng = scratch_engine(fresh_url)
                try:
                    learner_db.PROJECT.upgrade(fresh_eng)
                    fresh_res = import_release_bundle(fresh_eng, full_bundle, voice_store=None, seeds=5, publish=True)
                    assert fresh_res["published"] == 2
                    assert fresh_res["staged"] == 1
                    assert fresh_res["overlays"] == 4
                    assert fresh_res["overlays_published"] == 0
                    fstore = TemplateStore(fresh_eng, models.TEMPLATES)
                    assert fstore.get_template("colours").status == "draft"  # type: ignore[union-attr]
                finally:
                    fresh_eng.dispose()

            stage_spec = colours_tpl.model_dump(mode="json")
            stage_spec["id"] = "staged_only"
            stage_bundle = {
                "input_snapshots": exported["input_snapshots"],
                "templates": [{"spec": stage_spec, "content_hash": "stage-hash"}],
            }
            staged_res = import_release_bundle(dst_eng, stage_bundle, publish=False)
            assert staged_res["staged"] == 1
            assert staged_res["published"] == 0

            needs_clips = matching_tpl.model_dump(mode="json")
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

            spoofed_bundle = {**exported, "templates": [{**exported["templates"][0], "content_hash": "changed"}]}
            assert import_release_bundle(dst_eng, spoofed_bundle, seeds=5)["skipped"] == 1
            updated_spec = {**exported["templates"][0]["spec"], "title": "Updated title"}
            updated_bundle = {**exported, "templates": [{**exported["templates"][0], "spec": updated_spec}]}
            assert import_release_bundle(dst_eng, updated_bundle, seeds=5)["templates"] == 1
        finally:
            src_eng.dispose()
            dst_eng.dispose()


def test_templates_api_and_routes_unit() -> None:
    app = create_app()
    matching_tpl = LEGACY_SPECS[Mode.MATCHING.value]
    with TestClient(app) as client:
        caps = client.get("/api/v1/templates/capabilities")
        assert caps.status_code == 200
        assert "flashtap.pool_pick" in {g["ref"] for g in caps.json()["generators"]}

        tpl = matching_tpl.model_dump(mode="json")
        v_resp = client.post("/api/v1/templates/verify", json={"spec": tpl, "mode": "draft", "seeds": 5})
        assert v_resp.status_code == 200
        assert v_resp.json()["ok"] is True

        bad = {**tpl, "wording": {**tpl["wording"], "prompt": "Where is the {nope}?"}}
        assert client.post("/api/v1/templates/matching/versions", json={"spec": bad, "seeds": 5}).status_code == 400
        assert client.post("/api/v1/templates/other_id/versions", json={"spec": tpl, "seeds": 5}).status_code == 400

        saved = client.post("/api/v1/templates/matching/versions", json={"spec": tpl, "seeds": 5})
        assert saved.status_code == 201
        assert saved.json()["version"]["version"] == 1
        assert len(client.get("/api/v1/templates?status=draft").json()) == 1
        assert client.get("/api/v1/templates/matching").status_code == 200
        assert client.get("/api/v1/templates/nope").status_code == 404
        assert client.post("/api/v1/templates/matching/versions/1/verify", json={"seeds": 5}).status_code == 200
        assert client.post("/api/v1/templates/matching/versions/99/verify", json={"seeds": 5}).status_code == 404
        assert client.post("/api/v1/templates/matching/publish", json={"version": 99, "seeds": 5}).status_code == 404
        assert client.post("/api/v1/templates/matching/versions", json={"spec": tpl, "seeds": 0}).status_code == 422
        assert client.post("/api/v1/templates/matching/publish", json={"version": 1, "seeds": 0}).status_code == 422

        from unittest.mock import patch

        err = IntegrityError("insert", {}, Exception("dup"))
        with patch.object(TemplateStore, "save_version", side_effect=err):
            assert client.post("/api/v1/templates/matching/versions", json={"spec": tpl, "seeds": 5}).status_code == 409

        unpublishable = matching_tpl.model_dump(mode="json")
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
    matching_tpl = LEGACY_SPECS[Mode.MATCHING.value]
    colours_tpl = LEGACY_SPECS[Mode.COLOURS.value]
    tpl_path = tmp_path / "matching.json"
    bad_path = tmp_path / "bad.json"
    bundle_path = tmp_path / "bundle.json"
    valid_spec = matching_tpl.model_dump(mode="json")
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

    eng = learner_db.open_engine()
    try:
        syn.seed_synthetic_db(eng, templates=[matching_tpl, colours_tpl], live_ids=["matching"])
    finally:
        eng.dispose()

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
    assert len(full_data["templates"]) == 2
    assert len(full_data["overlays"]) == 4

    assert cli.main(["templates", "import", str(full_bundle_path), "--skip-voice-check"]) == 0
    assert "overlays" in capsys.readouterr().out
    assert cli.main(["templates", "import", str(bundle_path), "--skip-voice-check"]) == 0
    assert "imported" in capsys.readouterr().out
    assert cli.main(["templates", "import", str(bundle_path), "--skip-voice-check", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["snapshots"] == 5

    fail_bundle_path = tmp_path / "fail_bundle.json"
    bad_clip_spec = matching_tpl.model_dump(mode="json")
    bad_clip_spec["id"] = "cli_needs_clips"
    bad_clip_spec["scheduling"]["requires_audio_clips"] = True
    fail_bundle_path.write_text(
        json.dumps({"input_snapshots": {}, "templates": [{"spec": bad_clip_spec, "content_hash": "ch"}]}),
        encoding="utf-8",
    )
    assert cli.main(["templates", "import", str(fail_bundle_path), "--seeds", "5"]) == 1
    assert "failed publish verification" in capsys.readouterr().out


def test_default_registry_contains_all_generators() -> None:
    refs = {g["ref"] for g in default_registry().capabilities()}
    assert "flashtap.legacy" not in refs
    assert len(refs) == 134


def test_array_count_offers_the_product_among_the_slips_an_array_invites() -> None:
    reg = default_registry()
    gen = reg.get("flashtap.array_count", 1)
    params = gen.ParamsModel(max_rows=5, max_columns=5)
    ctx = build_verification_context()

    def build(choices: int, seed: int) -> Any:
        step = Step(label="s", scaffolding="supported", choices=choices)
        return gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed))

    for seed in range(60):
        built = build(4, seed)
        rows, columns = built.stimulus["drawing"]["rows"], built.stimulus["drawing"]["columns"]
        n = rows * columns
        near = {n - columns, n + columns, n - rows, n + rows, n - 1, n + 1}
        assert built.answer == f"n{n}"
        assert len({o.label for o in built.options}) == 4
        assert [o.label for o in built.options if o.correct] == [str(n)]
        for o in built.options:
            if not o.correct:
                k = int(o.label)
                assert o.distractor == ("wrong_operation" if k == rows + columns else "near_number")
                assert k == rows + columns or k in near
                assert gen.check(built.key, {"option_id": o.id}).reason == o.distractor
        assert gen.check(built.key, {"option_id": None, "option": f"n{n}"}).correct

        full = build(8, seed)
        assert len({o.label for o in full.options}) == 8
        assert all(int(o.label) > 0 for o in full.options)


def test_sentence_build_takes_the_capital_first_and_the_stop_last() -> None:
    gen = default_registry().get("flashtap.sentence_build", 1)
    params = gen.ParamsModel(words=("the", "dog", "saw", "the", "cat"))
    ctx = build_verification_context()
    for seed in range(30):
        step = Step(label="s", scaffolding="supported", choices=3)
        built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed))
        assert built.say == "Build this sentence. The dog saw the cat."
        assert [p.id for p in built.pieces[-2:]] == ["capital", "stop"]
        assert [p.word for p in built.pieces[:5]] != ["the", "dog", "saw", "the", "cat"]
        right = ["capital", "t0", "t1", "t2", "t3", "t4", "stop"]
        assert gen.check(built.key, {"order": right}).correct
        swapped = ["capital", "t3", "t1", "t2", "t0", "t4", "stop"]  # the two "the"s change places
        assert gen.check(built.key, {"placement": {k: f"slot-{i}" for i, k in enumerate(swapped)}}).correct
        assert not gen.check(built.key, {"order": ["t0", "capital", "t1", "t2", "t3", "t4", "stop"]}).correct
    for bad in (("a dog", "ran"), ("ran.", "dog"), ("no", "no")):
        with pytest.raises(ValueError, match="word"):
            gen.ParamsModel(words=bad)


def test_sentence_build_without_a_capital_or_stop_shows_its_picture_and_hint() -> None:
    gen = default_registry().get("flashtap.sentence_build", 1)
    params = gen.ParamsModel(words=("dogs", "run"), capital=False, stop=False, picture="noto:dog", hint="Who runs?")
    ctx = build_verification_context()
    step = Step(label="s", scaffolding="supported", choices=3)
    wording = Wording(prompt="Now: {prompt}", say="{say}")
    built = gen.generate(ctx, params, gen.DataModel(), wording, step, random.Random(1))
    assert built.prompt == "Now: Build the sentence you hear."
    assert built.say == "Build this sentence. dogs run"
    assert built.stimulus["builder"] == {"capital": False, "stop": False}
    assert built.stimulus["miss"] == "Who runs?"
    assert built.stimulus["show"]
    assert gen.check(built.key, {}).reason == "missing_placement"
    assert gen.expected_cardinality(params, gen.DataModel(), step) is None
    with pytest.raises(ValueError, match="picture"):
        gen.ParamsModel(words=("dogs", "run"), picture="a dog")


def test_particle_state_shows_the_picture_of_the_state_that_is_right() -> None:
    gen = default_registry().get("flashtap.particle_state", 1)
    params, ctx = gen.ParamsModel(), build_verification_context()
    seen = set()
    for seed in range(40):
        step = Step(label="s", scaffolding="supported", choices=3)
        built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed))
        drawing = built.stimulus["drawing"]
        state = {
            ("close", "pattern", "vibrate"): "solid",
            ("close", "jumbled", "slide"): "liquid",
            ("apart", "jumbled", "fly"): "gas",
        }
        assert built.answer == state[(drawing["spacing"], drawing["arrangement"], drawing["motion"])]
        assert sorted(o.id for o in built.options) == ["gas", "liquid", "solid"]
        assert gen.check(built.key, {"option_id": built.answer}).correct
        assert gen.check(built.key, {"option_id": "plasma"}).reason == "same_category"
        seen.add(built.answer)
    assert seen == {"solid", "liquid", "gas"}
    two = Step(label="s", scaffolding="supported", choices=2)
    built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), two, random.Random(1))
    assert len(built.options) == 2
    assert gen.expected_cardinality(params, gen.DataModel(), two) == 3


def test_food_web_asks_along_the_arrows_and_offers_the_arrow_read_backwards() -> None:
    gen = default_registry().get("flashtap.food_web", 1)
    arrows = (("grass", "rabbit"), ("rabbit", "fox"), ("grass", "snail"), ("snail", "bird"))
    params, ctx = gen.ParamsModel(arrows=arrows), build_verification_context()
    step = Step(label="s", scaffolding="supported", choices=3)
    seen: set[str] = set()
    for seed in range(60):
        built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed))
        subject = built.prompt.removeprefix("Which one eats the ").removeprefix("Which one does the ")
        subject = subject.removesuffix("?").removesuffix(" eat")
        asks_eater = built.prompt.startswith("Which one eats")
        right = {(e if asks_eater else f) for f, e in arrows if (f if asks_eater else e) == subject}
        backwards = {(f if asks_eater else e) for f, e in arrows if (e if asks_eater else f) == subject}
        ids = [o.id for o in built.options]
        drawing = built.stimulus["drawing"]
        assert drawing["organisms"] == ["grass", "rabbit", "fox", "snail", "bird"]
        assert [tuple(a) for a in drawing["arrows"]] == list(arrows)
        assert len(ids) == 3
        assert [i for i in ids if i in right] == [built.answer]
        assert not backwards or backwards & set(ids)
        for o in built.options:
            if not o.correct:
                assert o.distractor == ("other_side" if o.id in backwards else "same_category")
                assert gen.check(built.key, {"option_id": o.id}).reason == o.distractor
        assert gen.check(built.key, {"option_id": built.answer}).correct
        seen.add(built.prompt)
    assert any(p.startswith("Which one does") for p in seen)
    assert gen.expected_cardinality(params, gen.DataModel(), step) == len({name for arrow in arrows for name in arrow})
    chain = gen.ParamsModel(arrows=(("grass", "rabbit"), ("rabbit", "fox")))
    with pytest.raises(ValueError, match="different answers"):
        gen.generate(ctx, chain, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(1))
    with pytest.raises(ValueError, match="spare spaces"):
        gen.ParamsModel(arrows=(("grass", "rabbit"), ("rabbit ", "fox")))
    bad = [
        (("a", "a"), ("a", "b")),
        (("a", "b"), ("a", "b")),
        (("a", "b"), ("b", "a")),
        (("a", "b"), ("a", "b"), ("b", "c")),
    ]
    for web in bad:
        with pytest.raises(ValueError, match=r"arrow|eat"):
            gen.ParamsModel(arrows=web)
    with pytest.raises(ValueError, match="3 to 6"):
        gen.ParamsModel(arrows=(("a", "b"), ("c", "d"), ("e", "f"), ("g", "h")))


def test_globe_keys_what_the_dot_is_on() -> None:
    gen = default_registry().get("flashtap.globe", 1)
    ctx = build_verification_context()

    def build(seed: int, **params: Any) -> Any:
        step = Step(label="s", scaffolding="supported", choices=3)
        return gen.generate(
            ctx, gen.ParamsModel(**params), gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed)
        )

    for ask in ("surface", "continent", "ocean"):
        for seed in range(40):
            built = build(seed, ask=ask)
            drawing = built.stimulus["drawing"]
            assert (drawing["lat"], drawing["lon"]) in PLACES[ask][built.answer]
            assert built.answer in [o.id for o in built.options]
            assert len(built.options) == (2 if ask == "surface" else 3)
            assert gen.check(built.key, {"option_id": built.answer}).correct
            assert gen.check(built.key, {"option_id": "Narnia"}).reason == "same_category"
    assert {build(seed, names=("Africa", "Asia")).answer for seed in range(20)} == {"Africa", "Asia"}
    with pytest.raises(ValueError, match="Narnia"):
        build(0, names=("Africa", "Narnia"))
    with pytest.raises(ValueError, match="two names"):
        build(0, names=("Africa",))


def test_tempo_compare_keys_the_speed_asked_for() -> None:
    gen = default_registry().get("flashtap.tempo_compare", 1)
    ctx = build_verification_context()
    for ask, pick in (("faster", min), ("slower", max)):
        for choices, near in ((2, False), (3, False), (2, True), (3, True)):
            for seed in range(20):
                step = Step(label="s", scaffolding="supported", choices=choices)
                built = gen.generate(
                    ctx,
                    gen.ParamsModel(ask=ask, near=near),
                    gen.DataModel(),
                    Wording(prompt="", say=""),
                    step,
                    random.Random(seed),
                )
                tones = built.stimulus["ladder"]["tones"]
                assert len({t["gap"] for t in tones}) == len(tones) == choices
                assert [t["key"] for t in tones] == [o.id for o in built.options]
                assert len({(t["frequency"], t["volume"], t["ms"], t["beats"]) for t in tones}) == 1
                assert built.answer == pick(tones, key=lambda t: t["gap"])["key"]
                assert gen.check(built.key, {"option_id": built.answer}).correct
                assert gen.check(built.key, {"option_id": "9"}).reason == "same_category"


def test_daylight_keys_the_half_the_earth_leans_towards_the_lamp() -> None:
    gen = default_registry().get("flashtap.daylight", 1)
    params, ctx = gen.ParamsModel(), build_verification_context()
    seen = {}
    for seed in range(60):
        step = Step(label="s", scaffolding="supported", choices=3)
        built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed))
        seen[built.stimulus["drawing"]["position"]] = built.answer
        assert sorted(o.id for o in built.options) == ["north", "same", "south"]
        assert gen.check(built.key, {"option_id": built.answer}).correct
        assert gen.check(built.key, {"option_id": "east"}).reason == "same_category"
    assert seen == {0: "same", 90: "north", 180: "same", 270: "south"}
    two = Step(label="s", scaffolding="supported", choices=2)
    built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), two, random.Random(1))
    assert len(built.options) == 2
    assert gen.expected_cardinality(params, gen.DataModel(), two) == 3
    assert gen.ParamsModel(positions=(90,))
    for bad in ((45,), (90, 90)):
        with pytest.raises(ValueError, match="given once"):
            gen.ParamsModel(positions=bad)


def test_circuit_lights_only_with_a_whole_loop_and_the_switch_on() -> None:
    gen = default_registry().get("flashtap.circuit", 1)
    params, ctx = gen.ParamsModel(), build_verification_context()
    step = Step(label="s", scaffolding="supported", choices=2)
    seen = set()
    for seed in range(60):
        built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed))
        drawing = built.stimulus["drawing"]
        whole = len(drawing["wires"]) == 3 and drawing["on"]
        assert built.answer == ("yes" if whole else "no")
        assert gen.check(built.key, {"option_id": built.answer}).correct
        assert gen.check(built.key, {"option_id": "maybe"}).reason == "other_side"
        seen.add((len(drawing["wires"]), drawing["on"]))
    assert seen == {(3, True), (3, False), (2, True)}
    assert gen.expected_cardinality(params, gen.DataModel(), step) == 2


def test_sorting_key_says_the_way_to_the_name_that_is_right() -> None:
    gen = default_registry().get("flashtap.sorting_key", 1)
    ctx = build_verification_context()
    legs = {"ask": "Legs?", "yes_says": "It has legs.", "no_says": "It has no legs."}
    shell = {"ask": "Shell?", "yes_says": "It has a shell.", "no_says": "It has no shell."}
    tree = {**legs, "yes": {"name": "bee"}, "no": {**shell, "yes": {"name": "snail"}, "no": {"name": "worm"}}}
    params = gen.ParamsModel(key=tree)
    step = Step(label="s", scaffolding="supported", choices=3)
    said = {}
    for seed in range(40):
        built = gen.generate(ctx, params, gen.DataModel(), Wording(prompt="", say=""), step, random.Random(seed))
        said[built.answer] = built.prompt
        assert built.stimulus["drawing"]["key"]["no"]["ask"] == "Shell?"
        assert gen.check(built.key, {"option_id": built.answer}).correct
        assert gen.check(built.key, {"option_id": "cat"}).reason == "same_category"
    assert said["snail"] == "It has no legs. It has a shell. Which animal is it?"
    assert set(said) == {"bee", "snail", "worm"}
    assert gen.expected_cardinality(params, gen.DataModel(), step) == 3
    with pytest.raises(ValueError, match="3 to 6"):
        gen.ParamsModel(key={**legs, "yes": {"name": "bee"}, "no": {"name": "worm"}})
    alike = {**shell, "no_says": "It has a shell.", "yes": {"name": "snail"}, "no": {"name": "worm"}}
    with pytest.raises(ValueError, match="differently"):
        gen.ParamsModel(key={**legs, "yes": {"name": "bee"}, "no": alike})
    with pytest.raises(ValueError, match="once"):
        gen.ParamsModel(
            key={**legs, "yes": {"name": "bee"}, "no": {**shell, "yes": {"name": "bee"}, "no": {"name": "worm"}}}
        )
