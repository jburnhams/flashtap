"""The Stories routes (flashtap.server.stories_api) on the real app and a real SQLite store; strata-models' roles are
answered by the plugin's `fake_models` (the true external edge), and the queued run is stepped by hand."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from strata_python.db.web import database

from flashtap import jobs
from flashtap.server.app import create_app, job_queue

SPEC: dict[str, Any] = {
    "id": "red-hen",
    "title": "The Red Hen",
    "level": {"id": "start", "name": "listening only, short sentences, early words"},
    "language": "en-GB",
    "key_facts": [{"id": "k1", "text": "The hen has a seed.", "must_say": ["seed"]}],
}
DRAFT: dict[str, Any] = {
    "title": "The Red Hen",
    "paragraphs": ["The hen had a seed. She put it in a pot."],
    "questions": [
        {
            "id": "q1",
            "kind": "detail",
            "skill": "detail",
            "prompt": "What did the hen have?",
            "choices": ["a seed", "a bag"],
            "key": "a seed",
            "evidence": [1],
        }
    ],
}
READING: dict[str, Any] = {
    "answers": [{"id": "q1", "choice": "a seed", "needs_inference": False}],
    "scores": {"vocabulary": 5, "brief_fidelity": 5, "narrative": 4, "distractors": 4},
    "key_facts": [{"id": "k1", "stated": False}],
    "reading_level": {"fits": True},
}
EDIT: dict[str, Any] = {
    "changes": [
        {"where": "story", "before": "She put it in a pot.", "after": "She put it in a tin.", "because": "plainer"}
    ]
}


@pytest.fixture
def api(fake_models):
    fake_models.results["write-story"] = {"text": "", "json": DRAFT}
    fake_models.results["judge-story"] = {"text": "", "json": READING}
    fake_models.results["edit-story"] = {"text": "", "json": EDIT}
    app = create_app()
    yield TestClient(app), app
    database(app).close()


def _written(api) -> str:
    c, app = api
    r = c.post("/api/v1/stories", json={"spec": SPEC, "band": "first-words", "n": 1})
    assert r.status_code == 201
    done = job_queue(app).step(jobs.HANDLERS)
    assert done is not None
    return r.json()["id"]


def test_a_new_story_is_listed_as_a_draft_at_once_and_filled_in_by_its_run(api):
    c, _ = api
    r = c.post("/api/v1/stories", json={"spec": SPEC, "band": "first-words", "n": 1})
    body = r.json()
    assert (body["title"], body["status"], body["used"]) == ("The Red Hen", "draft", None)
    assert c.get(f"/api/v1/stories/{body['id']}").json()["candidates"] == []
    assert [s["id"] for s in c.get("/api/v1/stories").json()] == [body["id"]]
    assert job_queue(api[1]).step(jobs.HANDLERS) is not None
    detail = c.get(f"/api/v1/stories/{body['id']}").json()
    assert [x["source"] for x in detail["candidates"]] == ["draft", "edit"]
    assert detail["runs"][0]["n"] == 1
    assert detail["spec"]["title"] == "The Red Hen"
    scored = detail["candidates"][0]["score"]
    assert scored["judged"] is True and scored["total"] > 0


def test_a_person_chooses_a_candidate_and_clears_it_and_it_becomes_the_one_in_use(api):
    c, _ = api
    sid = _written(api)
    cands = c.get(f"/api/v1/stories/{sid}").json()["candidates"]
    picked = c.put(f"/api/v1/stories/{sid}/chosen", json={"candidate_id": cands[0]["id"]}).json()
    assert (picked["chosen"], picked["used"]) == (cands[0]["id"], cands[0]["id"])
    cleared = c.put(f"/api/v1/stories/{sid}/chosen", json={"candidate_id": None}).json()
    assert cleared["chosen"] is None
    assert c.put(f"/api/v1/stories/{sid}/chosen", json={"candidate_id": 9999}).status_code == 404


def test_the_status_is_set_filtered_on_and_refused_when_unknown(api):
    c, _ = api
    sid = _written(api)
    assert c.put(f"/api/v1/stories/{sid}/status", json={"status": "approved"}).json()["status"] == "approved"
    assert [s["id"] for s in c.get("/api/v1/stories?status=approved").json()] == [sid]
    assert c.get("/api/v1/stories?status=draft").json() == []
    assert c.get("/api/v1/stories?band=other").json() == []
    assert c.put(f"/api/v1/stories/{sid}/status", json={"status": "nonsense"}).status_code == 422
    assert c.get("/api/v1/stories?status=nonsense").status_code == 422


def test_a_hand_edit_is_a_scored_manual_candidate_and_a_missing_story_is_404(api):
    c, _ = api
    sid = _written(api)
    first = c.get(f"/api/v1/stories/{sid}").json()["candidates"][0]
    mine = {**DRAFT, "paragraphs": ["The hen had a seed. She put it in a tin."]}
    r = c.post(f"/api/v1/stories/{sid}/candidates", json={"story": mine, "parent": first["id"]})
    assert r.status_code == 201
    assert (r.json()["source"], r.json()["parent"]) == ("manual", first["id"])
    assert r.json()["score"]["judged"] is False  # the code half only, until a judge pass
    assert c.post(f"/api/v1/stories/{sid}/candidates", json={"story": mine, "parent": 9999}).status_code == 404
    assert c.get("/api/v1/stories/nope").status_code == 404
    assert c.put("/api/v1/stories/nope/chosen", json={"candidate_id": None}).status_code == 404
    assert c.post("/api/v1/stories/nope/candidates", json={"story": mine}).status_code == 404


def test_a_brief_asks_for_at_most_six_edit_rounds(api):
    c, _ = api
    assert c.post("/api/v1/stories", json={"spec": SPEC, "n": 7}).status_code == 422
