"""Unit and HTTP API tests for `/api/v1/overlays/*` (`flashtap.templates.overlays_api`)."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from strata_python.db.web import database
from strata_python.templates.store import OverlayStore, TemplateStore

from flashtap import voice
from flashtap.learners import models
from flashtap.server.app import create_app
from flashtap.templates import (
    OVERLAY_SOURCE_LESSON,
    OVERLAY_SOURCE_STORY,
    overlays_api,
)
from tests import _synthetic as syn


def _sample_story_overlay() -> dict[str, Any]:
    return syn.synthetic_story_overlays()[0].model_dump(mode="json")


def _sample_lesson_overlay() -> dict[str, Any]:
    return syn.synthetic_lesson_overlays()[0].model_dump(mode="json")


def _raw_story_payload() -> dict[str, Any]:
    return {
        "title": "The Red Fox",
        "reading_level_used": "L0.4",
        "theme": "animals",
        "paragraphs": [
            "A red fox sat by a big oak tree. The fox saw a brown nut on the grass.",
            "The fox picked up the nut because it was hungry. Then the fox ran home.",
        ],
        "questions": [
            {
                "id": "q1",
                "kind": "detail",
                "skill": "language.listening.story",
                "prompt": "What did the fox find on the grass?",
                "choices": ["a brown nut", "a blue hat", "a red ball"],
                "key": "a brown nut",
                "evidence": [2],
            }
        ],
    }


def _raw_lesson_payload() -> dict[str, Any]:
    ov = _sample_lesson_overlay()
    raw = copy.deepcopy(ov["content"])
    # Replace unchecked source strings so publish-mode verification can pass in tests.
    for claim in raw["claims"]:
        claim["source"] = "england-nc-science-ks1"
    return raw


def _attach_clips(spec: dict[str, Any], clips: dict[str, voice.Clip]) -> dict[str, Any]:
    out = copy.deepcopy(spec)
    oid = out["id"]
    for idx, sent in enumerate(out["sentences"]):
        cid = f"ov_{oid}_{idx}"
        sent["clips"] = [cid]
        out["content"]["sentences"][idx]["clips"] = [cid]
        clips[cid] = voice.Clip(file=f"{cid}.wav", source="generated", voice="test", seconds=1.0, made="2026-12-22")
    return out


def test_overlays_list_detail_verify_save_idempotency_and_publish(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    voice_dir = tmp_path / "voice"
    monkeypatch.setattr(voice, "home", lambda: voice_dir)
    app = create_app()
    with TestClient(app) as client:
        # Empty list initially, 404 on unknown overlay
        assert client.get("/api/v1/overlays").json() == []
        assert client.get("/api/v1/overlays/missing-overlay").status_code == 404

        # Verify full TemplateOverlay envelope (draft ok)
        story_spec = _sample_story_overlay()
        story_id = story_spec["id"]
        ver_resp = client.post("/api/v1/overlays/verify", json={"spec": story_spec, "mode": "draft"})
        assert ver_resp.status_code == 200
        assert ver_resp.json()["ok"] is True

        # Verify raw story payload & invalid raw story payload
        raw_ver = client.post(
            "/api/v1/overlays/verify",
            json={"spec": _raw_story_payload(), "overlay_kind": "story", "mode": "draft"},
        )
        assert raw_ver.status_code == 200
        assert raw_ver.json()["ok"] is True

        bad_raw = client.post(
            "/api/v1/overlays/verify",
            json={"spec": {"title": ""}, "overlay_kind": "story", "mode": "draft"},
        )
        assert bad_raw.status_code == 200
        assert bad_raw.json()["ok"] is False
        assert bad_raw.json()["issues"][0]["code"] == "OVERLAY_CONTENT_INVALID"

        # Invalid path id or spec id mismatch -> 400
        assert client.post("/api/v1/overlays/Bad-ID/versions", json={"spec": story_spec}).status_code == 400
        assert client.post("/api/v1/overlays/other-id/versions", json={"spec": story_spec}).status_code == 400

        # Save draft version of full TemplateOverlay; caller review_summary cannot overwrite server verification fields.
        save1 = client.post(
            f"/api/v1/overlays/{story_id}/versions",
            json={
                "spec": story_spec,
                "author": "strata-agent",
                "author_run_id": "run-10",
                "note": "initial draft",
                "review_summary": {"judge": {"ok": True}, "ok": False, "mode": "publish"},
                "idempotency_key": f"  story:{story_id}:run:10  ",
            },
        )
        assert save1.status_code == 201
        v1 = save1.json()["version"]
        assert v1["overlay_id"] == story_id
        assert v1["version"] == 1
        assert v1["author"] == "strata-agent"
        assert v1["author_run_id"] == "run-10"
        assert v1["review_summary"]["judge"] == {"ok": True}
        assert v1["review_summary"]["ok"] is True
        assert v1["review_summary"]["mode"] == "draft"
        assert v1["review_summary"]["idempotency_key"] == f"story:{story_id}:run:10"

        # Repeating the exact idempotent POST returns v1 without creating v2
        save1_dup = client.post(
            f"/api/v1/overlays/{story_id}/versions",
            json={
                "spec": story_spec,
                "author": "strata-agent",
                "author_run_id": "run-10",
                "idempotency_key": f"story:{story_id}:run:10",
            },
        )
        assert save1_dup.status_code == 201
        assert save1_dup.json()["version"]["version"] == 1

        # Reusing the same idempotency_key with different content -> 409 Conflict
        modified_story = copy.deepcopy(story_spec)
        modified_story["title"] = "A Different Title"
        conflict = client.post(
            f"/api/v1/overlays/{story_id}/versions",
            json={
                "spec": modified_story,
                "author": "strata-agent",
                "author_run_id": "run-10",
                "idempotency_key": f"story:{story_id}:run:10",
            },
        )
        assert conflict.status_code == 409

        # Saving without idempotency_key but matching (author, author_run_id, content_hash) also dedupes
        save1_run_dup = client.post(
            f"/api/v1/overlays/{story_id}/versions",
            json={"spec": story_spec, "author": "strata-agent", "author_run_id": "run-10"},
        )
        assert save1_run_dup.status_code == 201
        assert save1_run_dup.json()["version"]["version"] == 1

        # Saving a raw strata-agent story draft works directly
        raw_story_save = client.post(
            "/api/v1/overlays/red-fox-draft/versions",
            json={
                "overlay_kind": "story",
                "spec": _raw_story_payload(),
                "author": "strata-agent",
                "author_run_id": "run-11",
                "idempotency_key": "story:red-fox-draft:run:11",
            },
        )
        assert raw_story_save.status_code == 201
        assert raw_story_save.json()["version"]["overlay_id"] == "red-fox-draft"

        # Saving a raw strata-agent spoken_lesson draft works directly and can be published
        raw_lesson = _raw_lesson_payload()
        lesson_id = raw_lesson["id"]
        lesson_save = client.post(
            f"/api/v1/overlays/{lesson_id}/versions",
            json={
                "overlay_kind": "spoken_lesson",
                "spec": raw_lesson,
                "author": "strata-agent",
                "author_run_id": "run-12",
                "idempotency_key": f"spoken_lesson:{lesson_id}:run:12",
            },
        )
        assert lesson_save.status_code == 201
        assert lesson_save.json()["version"]["version"] == 1

        # Kind mismatch against existing overlay -> 400
        assert (
            client.post(
                f"/api/v1/overlays/{story_id}/versions",
                json={"overlay_kind": "spoken_lesson", "spec": {**raw_lesson, "id": story_id}},
            ).status_code
            == 400
        )

        # Invalid overlay draft (including non-list questions) returns 400 with VerificationReport
        bad_save = client.post(
            "/api/v1/overlays/bad-story/versions",
            json={"overlay_kind": "story", "spec": {"title": ""}},
        )
        assert bad_save.status_code == 400
        assert bad_save.json()["ok"] is False

        bad_questions = client.post(
            "/api/v1/overlays/bad-story-questions/versions",
            json={"overlay_kind": "story", "spec": {**_raw_story_payload(), "questions": "not-a-list"}},
        )
        assert bad_questions.status_code == 400
        assert bad_questions.json()["ok"] is False
        assert bad_questions.json()["issues"][0]["code"] == "OVERLAY_CONTENT_INVALID"

        # List with filters and detail view
        all_rows = client.get("/api/v1/overlays").json()
        assert len(all_rows) == 3
        assert len(client.get("/api/v1/overlays", params={"overlay_kind": "story"}).json()) == 2
        assert len(client.get("/api/v1/overlays", params={"overlay_kind": "spoken_lesson"}).json()) == 1
        assert len(client.get("/api/v1/overlays", params={"status": "draft"}).json()) == 3
        detail = client.get(f"/api/v1/overlays/{lesson_id}").json()
        assert detail["id"] == lesson_id
        assert detail["live"] is None
        assert detail["latest"]["version"] == 1
        primary = detail["latest"]["skills"][0]["skill"]
        assert len(client.get("/api/v1/overlays", params={"primary_skill": primary}).json()) == 1

        # Publish missing overlay/version -> 404
        assert client.post(f"/api/v1/overlays/{lesson_id}/publish", json={"version": 99}).status_code == 404
        assert client.post("/api/v1/overlays/missing/publish", json={"version": 1}).status_code == 404

        # Publish-mode verification blocks unchecked lesson sources (400 VerificationReport)
        unchecked = _sample_lesson_overlay()
        unchecked_id = "lesson-unchecked-test"
        unchecked["id"] = unchecked_id
        unchecked["content"]["id"] = unchecked_id
        unchecked["content"]["claims"][0]["source"] = "everyday-knowledge (unchecked)"
        assert client.post(f"/api/v1/overlays/{unchecked_id}/versions", json={"spec": unchecked}).status_code == 201
        blocked_pub = client.post(f"/api/v1/overlays/{unchecked_id}/publish", json={"version": 1})
        assert blocked_pub.status_code == 400
        assert blocked_pub.json()["ok"] is False
        assert any(i["code"] == "OVERLAY_UNCHECKED_SOURCE" for i in blocked_pub.json()["issues"])

        # Publish-mode verification blocks stories/lessons without built voice clips (`OVERLAY_CLIP_MISSING`)
        unvoiced_pub = client.post(f"/api/v1/overlays/{story_id}/publish", json={"version": 1})
        assert unvoiced_pub.status_code == 400
        assert unvoiced_pub.json()["ok"] is False
        assert any(i["code"] == "OVERLAY_CLIP_MISSING" for i in unvoiced_pub.json()["issues"])

        # Attach built clips to v2 of the story and lesson, write the voice manifest, and publish -> live + pinned snapshot
        clips: dict[str, voice.Clip] = {}
        voiced_story = _attach_clips(story_spec, clips)
        voiced_lesson = _attach_clips(client.get(f"/api/v1/overlays/{lesson_id}").json()["latest"]["spec"], clips)
        voice_store = voice.Store(voice_dir)
        voice_store.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        voice_store.manifest_path.write_text(
            voice.Manifest(version=1, clips=clips).model_dump_json(),
            encoding="utf-8",
        )
        assert client.post(f"/api/v1/overlays/{story_id}/versions", json={"spec": voiced_story}).status_code == 201
        assert client.post(f"/api/v1/overlays/{lesson_id}/versions", json={"spec": voiced_lesson}).status_code == 201

        pub_story = client.post(f"/api/v1/overlays/{story_id}/publish", json={"version": 2, "note": "approved"})
        assert pub_story.status_code == 200
        assert pub_story.json()["overlay"]["status"] == "live"
        assert pub_story.json()["overlay"]["live_version"] == 2

        pub_lesson = client.post(f"/api/v1/overlays/{lesson_id}/publish", json={"version": 2, "note": "approved"})
        assert pub_lesson.status_code == 200
        assert pub_lesson.json()["overlay"]["status"] == "live"
        assert pub_lesson.json()["overlay"]["live_version"] == 2

        eng = database(app).engine()
        tpl_store = TemplateStore(eng, models.TEMPLATES)
        ov_store = OverlayStore(eng, models.OVERLAYS)
        _, story_hash = ov_store.export_manifest("story", status="live")
        _, lesson_hash = ov_store.export_manifest("spoken_lesson", status="live")
        assert tpl_store.get_snapshot(OVERLAY_SOURCE_STORY, story_hash) is not None
        assert tpl_store.get_snapshot(OVERLAY_SOURCE_LESSON, lesson_hash) is not None

        # Detail now reflects both live and latest
        live_detail = client.get(f"/api/v1/overlays/{story_id}").json()
        assert live_detail["live"]["version"] == 2
        assert live_detail["status"] == "live"

        # Seeded synthetic overlays also list cleanly via GET /api/v1/overlays without dropping any overlay.
        syn.seed_synthetic_db(eng, templates=[], include_overlays=True)
        pack_stories = syn.synthetic_story_overlays()
        pack_lessons = syn.synthetic_lesson_overlays()
        expected_pack_ids = {ov.id for ov in (*pack_stories, *pack_lessons)}
        listed_ids = {row["id"] for row in client.get("/api/v1/overlays").json()}
        assert expected_pack_ids <= listed_ids
        assert len(listed_ids) == len(expected_pack_ids | {"red-fox-draft", "lesson-unchecked-test"})


def test_overlay_spoofed_idempotency_key_raw_mismatch_and_integrity_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app()
    with TestClient(app) as client:
        story_spec = _sample_story_overlay()
        story_id = story_spec["id"]

        # Caller review_summary cannot inject idempotency_key when body.idempotency_key is absent.
        r1 = client.post(
            f"/api/v1/overlays/{story_id}/versions",
            json={"spec": story_spec, "review_summary": {"idempotency_key": "spoofed-key"}},
        )
        assert r1.status_code == 201
        assert "idempotency_key" not in r1.json()["version"]["review_summary"]

        modified = copy.deepcopy(story_spec)
        modified["title"] = "Fresh Title"
        r2 = client.post(
            f"/api/v1/overlays/{story_id}/versions",
            json={"spec": modified, "idempotency_key": "spoofed-key"},
        )
        assert r2.status_code == 201
        assert r2.json()["version"]["version"] == 2

        # Raw lesson id mismatch returns 400 directly.
        raw_lesson = _raw_lesson_payload()
        assert (
            client.post(
                "/api/v1/overlays/different-lesson-id/versions",
                json={"overlay_kind": "spoken_lesson", "spec": raw_lesson},
            ).status_code
            == 400
        )

        # Transient IntegrityError retries and succeeds (201); persistent IntegrityError returns 409.
        orig_save = OverlayStore.save_version
        attempts = {"count": 0}

        def _flaky_save(self: OverlayStore, *args: Any, **kwargs: Any) -> Any:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise IntegrityError("INSERT", {}, Exception("dup"))
            return orig_save(self, *args, **kwargs)

        monkeypatch.setattr(OverlayStore, "save_version", _flaky_save)
        r3 = client.post(
            "/api/v1/overlays/retry-story-once/versions",
            json={"overlay_kind": "story", "spec": _raw_story_payload()},
        )
        assert r3.status_code == 201
        assert attempts["count"] == 2

        def _always_fail(self: OverlayStore, *args: Any, **kwargs: Any) -> Any:
            raise IntegrityError("INSERT", {}, Exception("dup"))

        monkeypatch.setattr(OverlayStore, "save_version", _always_fail)
        r4 = client.post(
            "/api/v1/overlays/retry-story-exhausted/versions",
            json={"overlay_kind": "story", "spec": _raw_story_payload()},
        )
        assert r4.status_code == 409


def test_coerce_overlay_edge_cases() -> None:
    story_spec = _sample_story_overlay()
    raw = _raw_story_payload()
    raw["questions"].append(
        {
            "id": "q2",
            "kind": "sequence",
            "skill": "language.listening.story",
            "prompt": "Order",
            "choices": ["first", "second"],
            "key": "first > second",
            "evidence": [1, "s2"],
        }
    )
    ov = overlays_api.coerce_overlay(raw, overlay_id="seq-story", overlay_kind="story")
    assert ov.id == "seq-story"
    assert ov.overlay_kind == "story"
    assert ov.content["level"] == raw["reading_level_used"]
    assert ov.content["questions"][1]["evidence"] == ["s1", "s2"]

    # Legacy skill aliases in raw lessons are canonicalized before decoding so content and skills agree.
    alias_lesson = _raw_lesson_payload()
    alias_lesson["id"] = "lesson-alias-seasons"
    alias_lesson["skill"] = "science.earth.seasons"
    alias_lesson["also"] = ["science.earth.seasons"]
    ov_lesson = overlays_api.coerce_overlay(
        alias_lesson,
        overlay_id="lesson-alias-seasons",
        overlay_kind="spoken_lesson",
    )
    assert ov_lesson.content["skill"] == "science.earth.seasonal_changes"
    assert ov_lesson.content["also"] == ["science.earth.seasonal_changes"]
    assert ov_lesson.skills[0].skill == "science.earth.seasonal_changes"

    with pytest.raises(ValueError, match="overlay_kind"):
        overlays_api.coerce_overlay(story_spec, overlay_kind="spoken_lesson")

    # Malformed question entry, unmatched key, and unmatched evidence raise ValueError instead of dropping data.
    bad_item = _raw_story_payload()
    bad_item["questions"] = ["not-an-object"]
    with pytest.raises(ValueError, match="must be objects"):
        overlays_api.coerce_overlay(bad_item, overlay_id="bad-item", overlay_kind="story")

    bad_key = _raw_story_payload()
    bad_key["questions"][0]["key"] = "nonexistent choice"
    with pytest.raises(ValueError, match="does not match any choice"):
        overlays_api.coerce_overlay(bad_key, overlay_id="bad-key", overlay_kind="story")

    bad_seq_key = _raw_story_payload()
    bad_seq_key["questions"][0]["kind"] = "sequence"
    bad_seq_key["questions"][0]["key"] = "a brown nut > missing"
    with pytest.raises(ValueError, match="sequence key parts"):
        overlays_api.coerce_overlay(bad_seq_key, overlay_id="bad-seq", overlay_kind="story")

    bad_ev = _raw_story_payload()
    bad_ev["questions"][0]["evidence"] = [99]
    with pytest.raises(ValueError, match="does not resolve to a sentence"):
        overlays_api.coerce_overlay(bad_ev, overlay_id="bad-ev", overlay_kind="story")
