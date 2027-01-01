"""Tomorrow's rounds to skim, and "Not this" on one (`engine/tomorrow.py`)."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from flashtap import jobs
from flashtap.engine import made, watch
from flashtap.learners import store
from flashtap.learners.models import MadeRound
from flashtap.server.app import job_queue
from tests.unit.test_picker import _db, _learner, _next, _session, _watch_set
from tests.unit.test_picker import watched as watched  # the four live kinds and a ready draft, `colours_new`
from tests.unit.test_watch import NEW, _engine, _status


def test_the_rounds_made_are_listed_once_each_with_the_newest_templates_first(watched: TestClient) -> None:
    assert watched.get("/api/v1/made/rounds").json() == []
    for name in ("Fox", "Owl"):
        _watch_set(watched, _learner(watched, name))
    with _db(watched) as db:
        watch.note_entered(db, store.now())
        one, other = db.scalars(select(MadeRound).order_by(MadeRound.learner_id, MadeRound.id)).all()[::20][:2]
        assert one.learner_id != other.learner_id
        # The same round in both sets: one row, counted twice. Its watch mark too: either copy may be listed first,
        # since made ids are random. And its payload, which says whether its version is the kind's own or the template's.
        other.mode, other.template_id, other.version = one.mode, one.template_id, one.version
        other.level, other.seed, other.watch = one.level, one.seed, one.watch
        other.payload = one.payload
        db.commit()
    rows = watched.get("/api/v1/made/rounds").json()
    assert len(rows) < 40  # two sets of twenty
    assert sum(r["sets"] for r in rows) == 40
    new = [r for r in rows if r["template_id"] == NEW]
    assert new  # the sets do hold some, or the next lines would say nothing
    assert rows[: len(new)] == new  # on watch since tonight: first
    assert all(r["watch"] and r["new_since"] for r in new)
    assert all(r["new_since"] is None for r in rows[len(new) :])
    assert "learner_id" not in rows[0]
    # Each opens at its template's stored version: a built-in kind's own version in the code is no version of it.
    assert {r["version"] for r in rows if r["template_id"]} == {1}


def test_not_this_on_a_made_round_pulls_a_template_on_watch(watched: TestClient) -> None:
    _watch_set(watched, _learner(watched))
    row = next(r for r in watched.get("/api/v1/made/rounds").json() if r["template_id"] == NEW)
    done = watched.post("/api/v1/made/not-this", json={"made": row["made"], "note": " the picture is wrong "})
    assert done.status_code == 200, done.text
    assert done.json() == {"template_id": NEW, "mode": row["mode"], "pulled": True, "withdrawn": 0, "version": 1}
    assert _status(watched) == "draft"
    assert not [r for r in watched.get("/api/v1/made/rounds").json() if r["template_id"] == NEW]
    with _db(watched) as db:
        assert [e.note for e in watch.events(db) if e.event == watch.PULLED] == ["the picture is wrong"]


def test_not_this_from_play_withdraws_a_live_kind_s_rounds_and_leaves_it_live(watched: TestClient) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    d = _next(watched, _session(watched, learner), 0)
    done = watched.post("/api/v1/made/not-this", json={"decision": d["id"]})
    assert done.status_code == 200, done.text
    out = done.json()
    assert (out["pulled"], out["withdrawn"] > 0) == (False, True)
    assert not [r for r in watched.get("/api/v1/made/rounds").json() if r["mode"] == out["mode"]]
    with _db(watched) as db:
        (used,) = [e for e in watch.events(db) if e.event == watch.NOT_THIS]
        assert (used.note, used.counts) == (None, {"pulled": False, "withdrawn": out["withdrawn"]})
        assert made.rounds_of(db, made.current(db, learner).id, made.WITHDRAWN)  # pyright: ignore[reportOptionalMemberAccess]


def test_not_this_needs_a_round_that_was_made(watched: TestClient) -> None:
    for body in ({}, {"made": "nothing"}, {"decision": "nothing"}):
        refused = watched.post("/api/v1/made/not-this", json=body)
        assert refused.status_code == 404
        assert "not one made ahead" in refused.json()["detail"]
    assert watched.post("/api/v1/made/not-this", json={"note": "x" * 501}).status_code == 422


def test_not_this_on_a_round_of_an_earlier_version_pulls_no_later_one(watched: TestClient) -> None:
    from sqlalchemy import update

    _watch_set(watched, _learner(watched))
    rows = [r for r in watched.get("/api/v1/made/rounds").json() if r["template_id"] == NEW]
    with _db(watched) as db:  # one of them as a round made from the version before the one on watch now
        db.execute(update(MadeRound).where(MadeRound.id == rows[0]["made"]).values(version=0))
        db.commit()
    done = watched.post("/api/v1/made/not-this", json={"made": rows[0]["made"]}).json()
    assert (done["pulled"], done["withdrawn"], done["version"]) == (False, 1, None)
    with _db(watched) as db:
        assert watch.on_watch(db, _engine(watched)) == {NEW: 1}
        assert not [e for e in watch.events(db) if e.event == watch.PULLED]
    left = [r for r in watched.get("/api/v1/made/rounds").json() if r["template_id"] == NEW]
    assert len(left) == len(rows) - 1  # the later version's rounds stay in the sets


def test_a_rebuild_is_queued_once_and_its_end_is_told_without_naming_a_learner(watched: TestClient) -> None:
    q = job_queue(watched.app)  # pyright: ignore[reportArgumentType]
    assert watched.get("/api/v1/made/rebuild").json() is None
    asked = watched.post("/api/v1/made/rebuild", json={"size": "quick", "template": "counting"})
    assert asked.status_code == 202
    first = asked.json()
    assert (first["state"], first["size"], first["failed"]) == ("queued", None, [])
    assert (
        watched.post("/api/v1/made/rebuild", json={"size": "quick", "template": "counting"}).json()["id"] == first["id"]
    )
    waiting = q.get(first["id"])
    assert waiting is not None
    assert waiting.options == {"size": "quick", "templates": ["counting"]}
    assert watched.post("/api/v1/made/rebuild", json={"size": "full"}).json()["id"] != first["id"]
    refused = watched.post("/api/v1/made/rebuild", json={"size": "full", "template": "counting"})
    assert refused.status_code == 400
    assert watched.post("/api/v1/made/rebuild", json={"size": "withdraw"}).status_code == 422  # that is "Not this"


def test_why_a_set_failed_is_told_without_the_errors_own_words() -> None:
    full = made.because("The set could not be made", ValueError("Fox: /home/ada/x"))
    assert full.endswith("ValueError: Fox: /home/ada/x")
    assert made.told(full) == "The set could not be made (ValueError)."
    # As the runs kept from before this was written say it.
    older = "The set could not be made: ValueError: Fox: /home/ada/x"
    assert made.told(older) == "The set could not be made (ValueError)."
    assert made.told(f"{older}. Raised: KeyError: y") == "The set could not be made (ValueError)."
    assert made.told("Only 12 of 40 rounds could be made.") == "Only 12 of 40 rounds could be made."


def test_how_the_last_rebuild_went_is_read_from_its_job(watched: TestClient) -> None:
    _watch_set(watched, _learner(watched, "Fox"))
    q = job_queue(watched.app)  # pyright: ignore[reportArgumentType]
    watched.post("/api/v1/made/rebuild", json={"size": "quick"})
    for _ in range(2):  # adding the learner queued their first set
        assert q.step({jobs.ROUNDS_MAKE: jobs.rounds_make}) is not None
    last = watched.get("/api/v1/made/rebuild").json()
    assert (last["state"], last["size"], last["learners"], last["failed"]) == ("done", "quick", 1, [])
    assert last["made"] + last["carried"] + last["dropped"] > 0
    assert "Fox" not in str(last)

    def stop(_: object) -> None:
        raise RuntimeError("/home/ada/secret went missing")

    watched.post("/api/v1/made/rebuild", json={"size": "quick"})
    for _ in range(5):
        if (job := q.step({jobs.ROUNDS_MAKE: stop})) is None or job.state == "failed":
            break
    last = watched.get("/api/v1/made/rebuild").json()
    assert "ada" not in str(last)  # the error itself is for the log
