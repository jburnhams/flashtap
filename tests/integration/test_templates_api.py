"""Integration tests for `/api/v1/templates` HTTP endpoints and `flashtap templates` CLI commands."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from strata_python.templates import verify_template

from flashtap.learners import db as learner_db
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import build_verification_context, default_registry, export_release_bundle
from tests import _synthetic as syn


def _matching_template():
    return syn.synthetic_legacy_mode_templates()[Mode.MATCHING.value]


def test_templates_http_api_lifecycle(tmp_path: Path) -> None:
    del tmp_path
    app = create_app()
    with TestClient(app) as client:
        assert "cat" in client.get("/api/v1/templates/pictures").json()["pictures"]
        caps = client.get("/api/v1/templates/capabilities")
        assert caps.status_code == 200
        body = caps.json()
        refs = {g["ref"] for g in body["generators"]}
        assert {"flashtap.pool_pick", "flashtap.story_overlay", "flashtap.lesson_overlay"} <= refs
        assert "flashtap.legacy" not in refs
        assert "curriculum_bundle" in body["snapshots"]

        tpl = _matching_template().model_dump(mode="json")
        v_resp = client.post("/api/v1/templates/verify", json={"spec": tpl, "mode": "draft", "seeds": 10})
        assert v_resp.status_code == 200
        assert v_resp.json()["ok"] is True

        bad = dict(tpl)
        bad["wording"] = {**tpl["wording"], "prompt": "Where is the {nope}?"}
        bad_save = client.post("/api/v1/templates/matching/versions", json={"spec": bad, "seeds": 10})
        assert bad_save.status_code == 400
        assert bad_save.json()["ok"] is False
        assert any(i["code"] == "WORDING_UNKNOWN_PLACEHOLDER" for i in bad_save.json()["issues"])

        saved = client.post(
            "/api/v1/templates/matching/versions",
            json={"spec": tpl, "author": "strata-agent", "author_run_id": "run-1", "seeds": 10},
        )
        assert saved.status_code == 201
        assert saved.json()["version"]["version"] == 1
        assert saved.json()["report"]["ok"] is True

        listing = client.get("/api/v1/templates")
        assert listing.status_code == 200
        assert [row["id"] for row in listing.json()] == ["matching"]

        detail = client.get("/api/v1/templates/matching")
        assert detail.status_code == 200
        assert detail.json()["latest"]["version"] == 1
        assert detail.json()["live"] is None

        missing = client.get("/api/v1/templates/does_not_exist")
        assert missing.status_code == 404

        ver_check = client.post("/api/v1/templates/matching/versions/1/verify", json={"mode": "draft", "seeds": 10})
        assert ver_check.status_code == 200
        assert ver_check.json()["ok"] is True

        ver_missing = client.post("/api/v1/templates/matching/versions/99/verify", json={"mode": "draft", "seeds": 10})
        assert ver_missing.status_code == 404

        pub = client.post("/api/v1/templates/matching/publish", json={"version": 1, "note": "ship it", "seeds": 10})
        assert pub.status_code == 200
        assert pub.json()["template"]["status"] == "live"
        assert pub.json()["template"]["live_version"] == 1

        rnd = client.get("/api/v1/templates/matching/round?seed=1")
        assert rnd.status_code == 200
        assert rnd.json()["template_id"] == "matching"

        pub_missing = client.post("/api/v1/templates/matching/publish", json={"version": 99, "seeds": 10})
        assert pub_missing.status_code == 404


def test_templates_cli_end_to_end(tmp_path: Path) -> None:
    tpl = _matching_template()
    tpl_path = tmp_path / "matching.json"
    tpl_path.write_text(tpl.model_dump_json(indent=2), encoding="utf-8")
    bundle_path = tmp_path / "release.json"

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "flashtap", "templates", *args],
            capture_output=True,
            text=True,
            check=False,
        )

    caps = run("capabilities", "--json")
    assert caps.returncode == 0, caps.stderr
    assert "flashtap.pool_pick" in caps.stdout

    ver = run("verify", "--file", str(tpl_path), "--mode", "draft", "--seeds", "10", "--json")
    assert ver.returncode == 0, ver.stderr
    assert json.loads(ver.stdout)["ok"] is True

    rep = verify_template(tpl, default_registry(), build_verification_context(), mode="draft", seeds=5)
    assert rep.ok

    # Seed via synthetic helper, export with drafts, then re-import with --skip-voice-check.
    eng = learner_db.open_engine()
    try:
        syn.seed_synthetic_db(eng, templates=[tpl], live_ids=["matching"])
        bundle = export_release_bundle(eng, release_id="cli-rel", include_drafts=True)
    finally:
        eng.dispose()
    bundle_path.write_text(json.dumps(bundle), encoding="utf-8")

    exported = run(
        "export", "--out", str(tmp_path / "cli-export.json"), "--release-id", "cli-rel-2", "--include-drafts"
    )
    assert exported.returncode == 0, exported.stderr
    assert (tmp_path / "cli-export.json").is_file()

    imported = run("import", str(bundle_path), "--skip-voice-check", "--json")
    assert imported.returncode == 0, imported.stderr
    assert json.loads(imported.stdout)["snapshots"] == 5
