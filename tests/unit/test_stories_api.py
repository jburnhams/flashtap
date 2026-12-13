"""The stories API (flashtap.stories_api, /api/v1/stories) on a real SQLite store: a run is a queued job stepped by the
test, the three story roles are answered by the plugin's `fake_models` stand-in (the true external edge)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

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
def roles(fake_models):
    fake_models.results["write-story"] = {"text": "", "json": DRAFT}
    fake_models.results["judge-story"] = {"text": "", "json": READING}
    fake_models.results["edit-story"] = {"text": "", "json": EDIT}
    return fake_models


BODY: dict[str, Any] = {"id": "red-hen", "spec": SPEC, "band": "first-words", "n": 1}


@pytest.fixture
def api():
    app = create_app()
    return TestClient(app), job_queue(app)


def run_one(q) -> None:
    done = q.step(jobs.HANDLERS)
    assert done is not None
    assert q.get(done.id).state == "done"


def test_a_story_is_queued_run_and_listed_with_its_candidates(roles, api):
    c, q = api
    r = c.post("/api/v1/stories", json=BODY)
    assert r.status_code == 202
    assert r.json()["story"] == "red-hen"
    run_one(q)
    rows = c.get("/api/v1/stories").json()
    assert [x["id"] for x in rows] == ["red-hen"]
    assert rows[0]["candidates"] == 2
    assert rows[0]["needs_review"] is True  # no person's pick yet
    assert rows[0]["title"] == "The Red Hen"  # the spec's title, so the list says what each story is
    one = c.get("/api/v1/stories/red-hen").json()
    assert one["spec"]["title"] == "The Red Hen"
    assert one["candidate_list"][0]["source"] == "draft"
    assert one["candidate_list"][0]["score"]["total"] > 0
    assert len(one["runs"]) == 1
    assert c.get("/api/v1/stories", params={"band": "other"}).json() == []


def test_a_changed_brief_is_a_conflict_and_a_missing_story_is_not_found(roles, api):
    c, _ = api
    c.post("/api/v1/stories", json=BODY)
    assert c.post("/api/v1/stories", json={**BODY, "band": "later"}).status_code == 409
    assert c.get("/api/v1/stories/nope").status_code == 404
    assert c.post("/api/v1/stories", json={**BODY, "id": "Bad Id"}).status_code == 422


def test_a_person_chooses_clears_and_sets_a_status(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    first = c.get("/api/v1/stories/red-hen").json()["candidate_list"][0]["id"]
    chosen = c.put("/api/v1/stories/red-hen/chosen", json={"candidate_id": first}).json()
    assert chosen["chosen"] == first
    assert c.put("/api/v1/stories/red-hen/chosen", json={"candidate_id": None}).json()["chosen"] is None
    assert c.put("/api/v1/stories/red-hen/chosen", json={"candidate_id": 9999}).status_code == 404
    assert c.put("/api/v1/stories/red-hen/status", json={"status": "approved"}).json()["status"] == "approved"
    assert c.put("/api/v1/stories/red-hen/status", json={"status": "nonsense"}).status_code == 400


def test_more_attempts_queue_another_run(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    r = c.post("/api/v1/stories/red-hen/runs", json={"n": 0})
    assert r.status_code == 202
    run_one(q)
    assert len(c.get("/api/v1/stories/red-hen").json()["runs"]) == 2


def test_a_hand_edit_is_kept_as_a_manual_candidate_and_judged_on_demand(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    parent = c.get("/api/v1/stories/red-hen").json()["candidate_list"][0]["id"]
    edited = {**DRAFT, "paragraphs": ["The hen had a seed. She put it in a bag."]}
    made = c.post("/api/v1/stories/red-hen/candidates", json={"story": edited, "parent": parent})
    assert made.status_code == 201
    cand = made.json()
    assert cand["source"] == "manual"
    assert cand["parent"] == parent
    assert cand["score"]["judged_ok"] is False  # the code checks score at once; the judge reads it on demand
    judged = c.post(f"/api/v1/stories/red-hen/candidates/{cand['id']}/judge")
    assert judged.status_code == 200
    assert judged.json()["score"]["judged_ok"] is True


def test_the_judge_being_away_is_a_503(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    first = c.get("/api/v1/stories/red-hen").json()["candidate_list"][0]["id"]
    roles.fail("no GPU", role="judge-story")
    assert c.post(f"/api/v1/stories/red-hen/candidates/{first}/judge").status_code == 503
    assert c.post("/api/v1/stories/red-hen/candidates/9999/judge").status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"paragraphs": "one string", "questions": []},
        {"paragraphs": ["ok"], "questions": None},
        {"paragraphs": ["ok"], "questions": ["not an object"]},
        {"paragraphs": ["ok"], "questions": [{"no": "id"}]},
        {"paragraphs": [1], "questions": []},
    ],
)
def test_a_hand_edit_with_the_wrong_shape_is_a_422_not_a_server_error(roles, api, bad):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    assert c.post("/api/v1/stories/red-hen/candidates", json={"story": bad}).status_code == 422


def test_a_story_kept_without_a_title_says_its_newest_attempts_title_then_its_id(api):
    from strata_python.db.web import database

    from flashtap import stories

    c, _ = api
    st = stories.store(database(c.app).engine())
    st.create("untitled", {"id": "untitled", "key_facts": []})  # the first import's shape: a brief with no title
    assert c.get("/api/v1/stories/untitled").json()["title"] == "untitled"  # nothing else to say yet
    story = {"title": "The Newest", "paragraphs": ["A hen."], "questions": []}
    st.add_manual("untitled", story, known=stories.known_words(), weights=stories.WEIGHTS)
    assert c.get("/api/v1/stories/untitled").json()["title"] == "The Newest"
    assert [r["title"] for r in c.get("/api/v1/stories").json()] == ["The Newest"]


def test_a_structure_reading_is_asked_for_and_read_back(roles, api):
    structure = {
        "entities": [{"id": "hen", "kind": "character", "name": "hen", "plural": None}],
        "events": [],
        "facts": [],
        "quantities": [],
        "relations": [],
        "seeds": [],
    }
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    assert c.get("/api/v1/stories/red-hen/structure").status_code == 404  # none yet: no describe-story result
    assert c.post("/api/v1/stories/red-hen/structure").status_code == 503  # the model gave none
    roles.results["describe-story"] = {"text": "", "json": structure}
    made = c.post("/api/v1/stories/red-hen/structure")
    assert made.status_code == 200
    got = c.get("/api/v1/stories/red-hen/structure").json()
    assert got["candidate"] == made.json()["candidate"]
    assert set(got["supports"]) == {"order", "scene", "feelings", "cause", "maths", "retell"}
    assert c.get("/api/v1/stories/nobody/structure").status_code == 404
    assert c.post("/api/v1/stories/red-hen/structure", params={"candidate": 9999}).status_code == 404


def test_a_suggested_edit_waits_as_review_then_comes_back_as_a_new_attempt(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    before = len(c.get("/api/v1/stories/red-hen").json()["candidate_list"])
    asked = len(roles.jobs)
    r = c.post("/api/v1/stories/red-hen/edit", json={"prompt": "make the pot a tin"})
    assert r.status_code == 202
    assert c.get("/api/v1/stories/red-hen").json()["status"] == "review"  # the Review queue skips it now
    assert c.post("/api/v1/stories/red-hen/edit", json={"prompt": "again please"}).status_code == 400  # one at a time
    run_one(q)
    after = c.get("/api/v1/stories/red-hen").json()
    assert after["status"] == "draft"  # back in the queue
    assert len(after["candidate_list"]) == before + 1
    new = max(after["candidate_list"], key=lambda x: x["id"])
    assert new["parent"] is not None
    # the editor was sent the request as an issue on the story, with the story
    sent = [j for j in roles.jobs[asked:] if "edit" in str(j.get("role", ""))]
    assert sent
    assert "make the pot a tin" in str(sent[0])


def test_a_suggestion_needs_words_and_an_open_story(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    assert c.post("/api/v1/stories/red-hen/edit", json={"prompt": "x"}).status_code == 422
    assert c.post("/api/v1/stories/nope/edit", json={"prompt": "make it shorter"}).status_code == 404
    c.put("/api/v1/stories/red-hen/status", json={"status": "approved"})
    assert c.post("/api/v1/stories/red-hen/edit", json={"prompt": "make it shorter"}).status_code == 400


def test_a_refused_edit_keeps_nothing_and_hands_the_story_back(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    before = len(c.get("/api/v1/stories/red-hen").json()["candidate_list"])
    roles.results["edit-story"] = {
        "text": "",
        "json": {"changes": [{"where": "story", "before": "no such words", "after": "x", "because": "y"}]},
    }
    c.post("/api/v1/stories/red-hen/edit", json={"prompt": "change the ending"})
    done = q.step(jobs.HANDLERS)
    assert done is not None
    finished = q.get(done.id)
    assert finished.state == "done"
    assert finished.result["candidate"] is None
    assert finished.result["problems"]
    after = c.get("/api/v1/stories/red-hen").json()
    assert after["status"] == "draft"
    assert len(after["candidate_list"]) == before


def test_an_editor_that_is_away_hands_the_story_back_too(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    roles.fail("no GPU", role="edit-story")
    c.post("/api/v1/stories/red-hen/edit", json={"prompt": "change the ending"})
    done = q.step(jobs.HANDLERS)
    assert done is not None
    assert q.get(done.id).result["problems"] == ["the editor gave no answer"]
    assert c.get("/api/v1/stories/red-hen").json()["status"] == "draft"


def test_spaces_are_not_words_in_a_suggestion(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    assert c.post("/api/v1/stories/red-hen/edit", json={"prompt": "     "}).status_code == 422
    assert c.get("/api/v1/stories/red-hen").json()["status"] == "draft"


def test_a_cancelled_edit_does_not_strand_the_story(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    job = c.post("/api/v1/stories/red-hen/edit", json={"prompt": "make the pot a tin"}).json()["job"]
    assert q.cancel(job) is not None  # cancelled before it ran: the job's own cleanup never happens
    assert c.get("/api/v1/stories/red-hen").json()["status"] == "review"
    assert (
        c.post("/api/v1/stories/red-hen/edit", json={"prompt": "make the pot a tin"}).status_code == 202
    )  # claimed again


def test_an_edit_the_judge_could_not_read_is_not_kept(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    before = len(c.get("/api/v1/stories/red-hen").json()["candidate_list"])
    roles.fail("no GPU", role="judge-story")
    c.post("/api/v1/stories/red-hen/edit", json={"prompt": "make the pot a tin"})
    done = q.step(jobs.HANDLERS)
    assert done is not None
    assert q.get(done.id).result["problems"] == ["the judge gave no reading of the edit"]
    after = c.get("/api/v1/stories/red-hen").json()
    assert after["status"] == "draft"
    assert len(after["candidate_list"]) == before


def test_edit_requested_is_not_a_status_to_set_by_hand(roles, api):
    c, q = api
    c.post("/api/v1/stories", json=BODY)
    run_one(q)
    assert c.put("/api/v1/stories/red-hen/status", json={"status": "review"}).status_code == 400
    assert c.get("/api/v1/stories/red-hen").json()["status"] == "draft"
