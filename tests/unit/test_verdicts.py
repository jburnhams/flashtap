"""What a person decides about strata-agent's drafts, told to strata-agent (flashtap.verdicts): which decisions say what,
and the job that sends them, against a scripted strata-agent on loopback (`http_server`: the true external edge) and the
real queue on SQLite."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from strata_python.db.web import database
from strata_python.http_server import ScriptedServer
from strata_python.tasks.queue import Queue

from flashtap import jobs, verdicts, voice
from flashtap.server.app import create_app, job_queue
from flashtap.templates import api as templates_api
from tests import _synthetic as syn

TPL = "/api/v1/templates/matching"


@pytest.fixture
def app(http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FastAPI]:
    monkeypatch.setattr(voice, "home", lambda: tmp_path / "voice")
    monkeypatch.setenv(verdicts.URL_VAR, http_server.url + "/")
    app = create_app()
    yield app
    database(app).close()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def spec(title: str = "Matching") -> dict[str, Any]:
    return {**syn.synthetic_legacy_mode_templates()["matching"].model_dump(mode="json"), "title": title}


def save(client: TestClient, run: str | None, title: str = "Matching") -> None:
    author = {"author": "human"} if run is None else {"author": "strata-agent", "author_run_id": run}
    got = client.post(f"{TPL}/versions", json={"spec": spec(title), "seeds": 5, **author})
    assert got.status_code == 201, got.text


def publish(client: TestClient, version: int, **body: Any) -> None:
    got = client.post(f"{TPL}/publish", json={"version": version, "seeds": 5, **body})
    assert got.status_code == 200, got.text


def keep_another_live(client: TestClient) -> None:
    """The last live template may not be withdrawn, so a test that withdraws one needs a second."""
    other = syn.synthetic_legacy_mode_templates()["colours"].model_dump(mode="json")
    client.post("/api/v1/templates/colours/versions", json={"spec": other, "seeds": 5})
    got = client.post("/api/v1/templates/colours/publish", json={"version": 1, "seeds": 5})
    assert got.status_code == 200, got.text


def queued(app: FastAPI) -> list[dict[str, Any]]:
    """The verdicts waiting, oldest first."""
    q = job_queue(app)
    found = [q.get(int(t.id)) for t in reversed(q.page(kind=verdicts.JOB).items)]
    return [j.options for j in found if j is not None]


def run_next(q: Queue) -> tuple[str, Any]:
    """Run the next job; its state and result as the queue kept them."""
    done = q.step(jobs.HANDLERS)
    assert done is not None
    kept = q.get(done.id)
    assert kept is not None
    return kept.state, kept.result


def said(app: FastAPI) -> list[tuple[Any, ...]]:
    return [(o["run_id"], o["verdict"], o["reason"], o["note"]) for o in queued(app)]


def test_publishing_a_draft_approves_it_and_the_job_tells_strata_agent(app, client, http_server):
    http_server.route("POST", "/api/authoring/42/verdicts", {"id": 1})
    save(client, "42")
    publish(client, 1, note=" ship it ", sync_legacy=True)
    assert run_next(job_queue(app)) == ("done", {"sent": "approved", "run": 42})
    body = http_server.requests[0].json()
    assert len(body.pop("request_id")) == 32
    assert body == {
        "verdict": "approved",
        "reason": "",
        "note": "ship it",
        "final_text": "",
        "source": "flashtap",
    }


def test_publishing_a_persons_version_saved_over_a_draft_says_it_was_edited(app, client):
    save(client, "42")
    save(client, None, "Matching, plainer")
    publish(client, 2, verdict_reason="unclear", note="shorter title")
    assert said(app) == [(42, "edited", "unclear", "shorter title")]
    assert json.loads(queued(app)[0]["final_text"])["title"] == "Matching, plainer"


def test_retiring_rejects_and_going_back_to_draft_rejects_only_with_a_reason(app, client):
    keep_another_live(client)
    save(client, "42")
    save(client, "43", "Matching again")
    publish(client, 1)
    client.post(f"{TPL}/status", json={"status": "draft"}).raise_for_status()
    assert said(app) == [(42, "approved", "", "")]
    publish(client, 1)
    # What learners were given is what is judged, not the newer draft behind it.
    client.post(f"{TPL}/status", json={"status": "draft", "verdict_reason": "too_hard"}).raise_for_status()
    client.post(f"{TPL}/status", json={"status": "retired", "note": "no use"}).raise_for_status()
    assert said(app)[2:] == [(42, "rejected", "too_hard", ""), (43, "rejected", "other", "no use")]


def test_a_rollback_is_a_decision_too(app, client):
    save(client, "42")
    save(client, "43", "Matching again")
    publish(client, 1)
    publish(client, 2)
    client.post(f"{TPL}/rollback", json={"version": 1, "seeds": 5, "note": "v1 was better"}).raise_for_status()
    assert said(app) == [(42, "approved", "", ""), (43, "approved", "", ""), (43, "rejected", "other", "v1 was better")]


def test_a_rollback_with_no_version_goes_to_the_one_live_before_and_is_refused_where_there_was_none(app, client):
    """Publishing records what was live before, which the retired trial's promotion used to do."""
    assert client.post("/api/v1/templates/absent/rollback", json={"version": 1}).status_code == 404
    save(client, None)
    publish(client, 1)
    first = client.post(f"{TPL}/rollback", json={})
    assert first.status_code == 400
    assert "no prior_live_version" in first.json()["detail"]
    assert client.post(f"{TPL}/rollback", json={"version": 9}).status_code == 404
    save(client, None, "Matching again")
    publish(client, 2, sync_legacy=True)
    got = client.post(f"{TPL}/rollback", json={"seeds": 5})
    assert got.status_code == 200, got.text
    assert got.json()["template"]["live_version"] == 1


def test_a_withdrawal_that_another_decision_overtook_changes_nothing(app, client):
    keep_another_live(client)
    save(client, "42")
    save(client, "43", "Matching again")
    publish(client, 1)
    eng = database(app).engine()
    seen = templates_api.stored_template(eng, "matching")
    publish(client, 2)
    with pytest.raises(ValueError, match="changed while"):
        templates_api.set_template_status(eng, "matching", templates_api.StatusIn(status="retired"), seen=seen)
    now = templates_api.stored_template(eng, "matching")
    assert now is not None
    assert (now.status, now.live_version) == ("live", 2)


def test_a_story_published_with_its_clips_is_approved_and_with_new_words_edited_without_its_text(app, client, tmp_path):
    """The version published is a person's either way: the clips are added to the draft and saved over it."""
    overlay = syn.synthetic_story_overlays()[0].model_dump(mode="json")
    path = f"/api/v1/overlays/{overlay['id']}"
    draft = {"spec": overlay, "author": "strata-agent", "author_run_id": "7"}
    client.post(f"{path}/versions", json=draft).raise_for_status()
    clips: dict[str, voice.Clip] = {}
    for sentences in (overlay["sentences"], overlay["content"]["sentences"]):
        for s in sentences:
            s["clips"] = [f"clip-{s['id']}"]
            clips[s["clips"][0]] = voice.Clip(
                file=f"{s['id']}.wav", source="generated", voice="test", seconds=1.0, made="2026-12-22"
            )
    store = voice.Store(tmp_path / "voice")
    store.manifest_path.parent.mkdir(parents=True, exist_ok=True)
    store.manifest_path.write_text(voice.Manifest(version=1, clips=clips).model_dump_json(), encoding="utf-8")
    client.post(f"{path}/versions", json={"spec": overlay}).raise_for_status()
    got = client.post(f"{path}/publish", json={"version": 2})
    assert got.status_code == 200, got.text
    overlay["content"]["title"] = overlay["title"] = "The still pond"
    client.post(f"{path}/versions", json={"spec": overlay}).raise_for_status()
    got = client.post(f"{path}/publish", json={"version": 3, "verdict_reason": "unclear"})
    assert got.status_code == 200, got.text
    assert said(app) == [(7, "approved", "", ""), (7, "edited", "unclear", "")]
    assert queued(app)[1]["final_text"] == ""


def test_nothing_is_said_of_work_that_is_not_a_known_run_or_with_nobody_to_tell(app, client, monkeypatch):
    keep_another_live(client)
    save(client, None)
    publish(client, 1)
    save(client, "mine", "Named by its brief")
    publish(client, 2)
    save(client, "42", "Matching again")
    monkeypatch.delenv(verdicts.URL_VAR)
    publish(client, 3)
    client.post(f"{TPL}/status", json={"status": "retired"}).raise_for_status()
    assert said(app) == []


class V:
    def __init__(self, version: int, author: str = "human", run: str | None = None, content: str = "") -> None:
        self.version, self.author, self.author_run_id = version, author, run
        self.content_hash = content or str(version)


def test_which_draft_a_persons_version_judges():
    drafts = [V(1, "strata-agent", "42", "a"), V(2), V(3, "strata-agent", "43"), V(4, content="a"), V(5, "migration")]
    assert verdicts.used(drafts, 2) == verdicts.Judged(42, "edited", "other")
    assert verdicts.used(drafts, 4, reason="unclear") == verdicts.Judged(43, "edited", "unclear")
    assert verdicts.used([drafts[0], V(2, content="a")], 2) == verdicts.Judged(42, "approved")  # saved again unchanged
    assert verdicts.used(drafts, 5) is None
    assert verdicts.used(drafts, 9) is None
    assert verdicts.used(drafts, 2, text="x" * (verdicts.TEXT_CHARS + 1)) == verdicts.Judged(42, "edited", "other")
    assert verdicts.turned_down(drafts, 2) is None  # a person's own version
    assert verdicts.turned_down(drafts, None) is None
    assert verdicts.turned_down([V(1, "strata-agent", "4" * 5000)], 1) is None  # more digits than int() reads


def queue_one(app: FastAPI, verdict: verdicts.Verdict = "approved") -> Queue:
    assert verdicts.tell(job_queue(app), verdicts.Judged(42, verdict)) is not None
    return job_queue(app)


@pytest.mark.parametrize("status", [404, 429, 401, 503])
def test_strata_agent_away_or_older_than_the_route_is_asked_again_with_the_same_request_id(app, http_server, status):
    path = "/api/authoring/42/verdicts"
    http_server.route("POST", path, {"detail": "Not Found"}, status=status, once=True)
    http_server.route("POST", path, {"id": 1})
    q = queue_one(app)
    first = q.step(jobs.HANDLERS)
    assert first is not None
    assert first.state == "queued"
    row = q.get(first.id)
    assert row is not None
    assert row.run_after is not None
    q.clock = lambda: row.run_after + 1
    again = q.step(jobs.HANDLERS)
    assert again is not None
    assert again.state == "done"
    ids = {r.json()["request_id"] for r in http_server.requests}
    assert len(http_server.requests) == 2
    assert len(ids) == 1


def test_a_refusal_is_kept_as_the_answer_and_not_repeated(app, http_server, caplog):
    path = "/api/authoring/42/verdicts"
    http_server.route("POST", path, {"detail": "no authoring run 42"}, status=404)
    with caplog.at_level(logging.WARNING):
        state, result = run_next(queue_one(app))
    assert state == "done"
    assert "no authoring run 42" in result["refused"]
    assert "refused" in caplog.text


def test_a_verdict_that_waited_never_overrules_a_newer_one(app, http_server):
    http_server.route("POST", "/api/authoring/42/verdicts", {"id": 1})
    queue_one(app)
    q = queue_one(app, "rejected")
    assert [run_next(q)[1], run_next(q)[1]] == [
        {"skipped": "a newer decision was made on this run"},
        {"sent": "rejected", "run": 42},
    ]
    assert [r.json()["verdict"] for r in http_server.requests] == ["rejected"]


def test_a_verdict_is_dropped_when_the_address_is_taken_away(app, monkeypatch):
    q = queue_one(app)
    monkeypatch.delenv(verdicts.URL_VAR)
    assert run_next(q) == ("done", {"skipped": "FLASHTAP_AGENT_URL is not set"})


def test_a_queue_that_cannot_take_the_verdict_does_not_undo_the_decision(app, caplog):
    q = job_queue(app)
    q.t.drop(q.engine)
    assert verdicts.tell(q, verdicts.Judged(42, "approved")) is None
    assert "could not queue the verdict" in caplog.text
