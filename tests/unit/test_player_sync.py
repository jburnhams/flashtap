"""The sync with the Flashtap player (player/sync.py), against a real HTTP server standing in for the Worker's admin
routes (the plugin's `http_server`: the Worker is a remote service, and its own tests run it in workerd), over real
learner records and a real voice store in the test's home."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import pytest
from sqlalchemy.orm import Session
from strata_python.http import Http, HttpError
from strata_python.http_server import ScriptedServer
from strata_python.tasks.queue import Job, Queue
from strata_python.testing import sine_wav
from test_player import T0, answer, move

from flashtap import cli, jobs, voice
from flashtap.learners import db as learner_db
from flashtap.learners import store
from flashtap.player import journey, sync
from flashtap.player.activity import Activity

WAV = sine_wav(0.2, rate=24000)
OWL: dict[str, Literal["none", "recorded only"]] = {"Well done, Owl!": "none"}
TOKEN = "a test token, not a real one"


@pytest.fixture
def player(http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch) -> ScriptedServer:
    monkeypatch.setenv(sync.URL_VAR, http_server.url + "/")
    monkeypatch.setenv(sync.TOKEN_VAR, TOKEN)
    return http_server


def page(a: Activity) -> dict[str, Any]:
    return a.model_dump(mode="json")


def voiced(j: journey.Journey) -> journey.Journey:
    """The journey with every line it says given a generated clip in the voice store, as a voice build would."""
    lines = [*j.clips.files, *j.clips.missing]
    s = voice.Store(voice.home())
    clip = s.put(lines[0], WAV, source="generated", voice="v")
    m = s.read()
    m.clips |= dict.fromkeys(lines, clip)
    s.manifest_path.write_text(m.model_dump_json(), encoding="utf-8")
    return j.model_copy(update={"clips": journey.clips(lines, s.read())})


def test_configured_from_the_environment_only() -> None:
    with pytest.raises(sync.NotConfigured, match=f"{sync.URL_VAR} and {sync.TOKEN_VAR}"):
        sync.configured({})
    with pytest.raises(sync.NotConfigured, match=sync.TOKEN_VAR):
        sync.configured({sync.URL_VAR: "https://player.example"})
    assert not sync.is_configured({})
    assert sync.configured({sync.URL_VAR: "https://player.example/", sync.TOKEN_VAR: "t"}).url == (
        "https://player.example"
    )


def test_a_pull_logs_the_players_answers_and_tells_it_what_was_taken(player: ScriptedServer, db_session: Session):
    fox = store.add_learner(db_session, "Fox", at=T0).id
    a = answer(fox)
    bad = answer(fox, n=1).model_copy(update={"learner_id": "0" * 32})  # no such learner: refused, left on the player
    m = move(fox, attempt=a.event_id)
    player.route("GET", "/admin/activity", page(Activity(attempts=[a, bad], events=[m])))
    player.route("POST", "/admin/activity/taken", {"dropped": 2})
    done = sync.sync(sync.configured(), db_session, T0, full=False)
    assert (done.pulled.attempts, done.pulled.events, done.pushed) == (1, 1, None)
    assert [r.event_id for r in done.pulled.refused] == [bad.event_id]
    assert not done.clean
    reads = [r for r in player.requests if r.path == "/admin/activity"]
    assert len(reads) == 1  # a page shorter than PAGE was all there was
    assert reads[0].query == {"limit": [str(sync.PAGE)], "attempts_after": ["0"], "events_after": ["0"]}
    assert all(r.headers["authorization"] == f"Bearer {TOKEN}" for r in player.requests)
    taken = [r.json()["taken"] for r in player.requests if r.path == "/admin/activity/taken"]
    assert taken == [[a.event_id, m.event_id]]  # not the refused one: the player keeps it for a person
    assert sync.describe(done)[1].startswith(f"refused {bad.event_id}: ")


def test_a_full_page_of_refused_records_does_not_hide_the_rest(
    player: ScriptedServer, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync, "PAGE", 1)
    fox = store.add_learner(db_session, "Fox", at=T0).id
    bad = answer(fox).model_copy(update={"learner_id": "0" * 32})
    a = answer(fox, n=1)
    for records, after in [([bad], 7), ([a], 9), ([], 9)]:
        body = {**page(Activity(attempts=records)), "after": {"attempts": after, "events": 0}}
        player.route("GET", "/admin/activity", body, once=True)
    player.route("POST", "/admin/activity/taken", {"dropped": 1})
    done = sync.pull(sync.configured(), db_session)
    assert (done.attempts, [r.event_id for r in done.refused]) == (1, [bad.event_id])
    starts = [r.query["attempts_after"] for r in player.requests if r.path == "/admin/activity"]
    assert starts == [["0"], ["7"], ["9"]]  # each page from where the last ended, past the refused record
    taken = [r.json()["taken"] for r in player.requests if r.path == "/admin/activity/taken"]
    assert taken == [[a.event_id]]  # the refused page took nothing, so nothing was posted


def test_an_empty_player_is_one_read(player: ScriptedServer, db_session: Session) -> None:
    player.route("GET", "/admin/activity", page(Activity()))
    done = sync.sync(sync.configured(), db_session, T0, full=False)
    assert done.clean
    assert [r.path for r in player.requests] == ["/admin/activity"]
    assert sync.describe(done) == ["pulled 0 answer(s) and 0 move(s), 0 already logged"]


def test_a_full_sync_sends_learners_the_clips_it_lacks_and_every_voiced_journey(
    player: ScriptedServer, db_session: Session
) -> None:
    fox = store.add_learner(db_session, "Fox", at=T0).id
    owl = store.add_learner(db_session, "Owl", at=T0).id
    name = hashlib.sha256(WAV).hexdigest()[:16] + ".wav"  # as the voice store names it
    for path, body in [
        ("/admin/learners", {"learners": 2}),
        (f"/admin/journeys/{fox}", {}),
        (f"/admin/clips/{name}", {}),
    ]:
        player.route("PUT", path, body)
    player.route("GET", "/admin/activity", page(Activity()))
    player.route("POST", "/admin/clips/missing", {"missing": [name]})

    def build(db: Session, learner: str, now: datetime) -> journey.Journey:
        j = sync.build_journey(db, learner, now, per_step=1)
        # Owl's name is not voiced yet: its talk line has no clip, so Owl keeps yesterday's journey
        return voiced(j) if learner == fox else j.model_copy(update={"clips": journey.Clips(files={}, missing=OWL)})

    done = sync.sync(sync.configured(), db_session, T0, full=True, build=build)
    assert done.pushed is not None
    assert (done.pushed.learners, done.pushed.journeys, done.pushed.clips) == (2, ["Fox"], 1)
    assert done.pushed.kept == {"Owl": "1 line(s) have no generated clip yet"}
    assert not done.clean
    by_path = {r.path: r for r in player.requests}
    assert sorted(r["id"] for r in by_path["/admin/learners"].json()) == sorted([fox, owl])
    assert by_path["/admin/clips/missing"].json() == {"files": [name]}
    sent = by_path[f"/admin/clips/{name}"]
    assert sent.headers["content-type"] == "audio/wav"
    assert sent.body == (voice.home() / "clips" / name).read_bytes()
    pushed = journey.Journey.model_validate(by_path[f"/admin/journeys/{fox}"].json())
    assert (pushed.learner_id, pushed.clips.ready) == (fox, True)
    order = [r.path for r in player.requests]
    assert order.index("/admin/learners") < order.index(f"/admin/clips/{name}") < order.index(f"/admin/journeys/{fox}")
    assert "kept Owl's journey: 1 line(s) have no generated clip yet" in sync.describe(done)


def test_clearing_a_password_tells_the_player(player: ScriptedServer, db_session: Session) -> None:
    fox = store.add_learner(db_session, "Fox", at=T0).id
    player.route("PUT", "/admin/learners", {"learners": 1})
    assert sync.clear_password(sync.configured(), db_session, " fox ").id == fox
    assert player.requests[0].json() == [{"id": fox, "nickname": "Fox", "clear_password": True}]
    with pytest.raises(KeyError, match="No learner is called Badger"):
        sync.clear_password(sync.configured(), db_session, "Badger")


def test_the_cli_syncs_and_says_what_needs_a_person(
    player: ScriptedServer, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = learner_db.open_engine()
    with Session(engine) as s:
        fox = store.add_learner(s, "Fox", at=T0).id
    engine.dispose()
    a = answer(fox)
    player.route("GET", "/admin/activity", page(Activity(attempts=[a])), once=True)
    player.route("GET", "/admin/activity", page(Activity()))
    player.route("POST", "/admin/activity/taken", {"dropped": 1})
    assert cli.main(["player", "sync", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["pulled"]["attempts"] == 1
    # a full sync with no clips made keeps Fox's journey back: exit 1, with the reason
    player.route("PUT", "/admin/learners", {"learners": 1})
    player.route("POST", "/admin/clips/missing", {"missing": []})
    assert cli.main(["player", "sync", "--full"]) == 1
    assert "kept Fox's journey: " in capsys.readouterr().out
    assert cli.main(["player", "clear-password", "fox"]) == 0
    assert "Fox chooses a new password" in capsys.readouterr().out
    assert cli.main(["player", "clear-password", "Badger"]) == 1
    player.route("PUT", "/admin/learners", "no", status=401, once=True)  # the player's token was changed
    player.routes[("PUT", "/admin/learners")].reverse()
    assert cli.main(["player", "clear-password", "Fox"]) == 2
    assert "answered 401" in capsys.readouterr().err
    monkeypatch.delenv(sync.TOKEN_VAR)
    assert cli.main(["player", "sync"]) == 2
    assert cli.main(["player", "clear-password", "Fox"]) == 2
    assert sync.TOKEN_VAR in capsys.readouterr().err


def test_the_full_sync_is_due_at_night_once_a_day() -> None:
    night = datetime(2026, 12, 1, 3, 0).astimezone()  # 3 am where the server is
    day = night.replace(hour=14)
    assert jobs.full_sync_due(night, None)
    assert jobs.full_sync_due(night, night - timedelta(hours=21))
    assert not jobs.full_sync_due(night, night - timedelta(hours=2))
    assert not jobs.full_sync_due(day, day - timedelta(hours=21))
    assert jobs.full_sync_due(day, day - timedelta(hours=37))  # the server was off all night


def ran(q: Queue) -> Job:
    step = q.step(jobs.HANDLERS)
    assert step is not None
    job = q.get(step.id)
    assert job is not None
    return job


def test_the_hourly_job_pulls_and_a_full_one_retries_until_every_journey_is_voiced(player: ScriptedServer) -> None:
    from flashtap.server.app import create_app, job_queue

    q = job_queue(create_app())
    assert jobs.last_full_sync() is None
    player.route("GET", "/admin/activity", page(Activity()))
    jobs.queue_player_sync(q, datetime(2026, 12, 1, 14, 0, tzinfo=UTC))  # never synced in full: due now
    done = ran(q)
    assert (done.state, done.error) == ("done", None)
    assert done.result["pushed"] == {"learners": 0, "journeys": [], "kept": {}, "clips": 0}
    last = jobs.last_full_sync()
    assert last is not None
    jobs.queue_player_sync(q, last + timedelta(hours=1))
    pulled = ran(q)
    assert (pulled.options, pulled.result["pushed"]) == ({"full": False}, None)
    # a learner whose lines are not voiced yet: the full sync sends the rest and runs again later
    engine = learner_db.open_engine()  # the job opens the configured records, as the server's does
    with Session(engine) as s:
        store.add_learner(s, "Fox", at=T0)
    engine.dispose()
    player.route("PUT", "/admin/learners", {"learners": 1})
    q.enqueue(jobs.PLAYER_SYNC, {"full": True})
    later = ran(q)
    assert later.state == "queued"
    assert "1 journey(s) kept back; Fox: " in (later.error or "")
    assert jobs.last_full_sync() == last


def test_answers_pulled_from_the_player_queue_a_voice_build_for_where_they_moved_the_learner(
    player: ScriptedServer,
) -> None:
    from flashtap.server.app import create_app, job_queue

    q = job_queue(create_app())
    engine = learner_db.open_engine()
    with Session(engine) as s:
        fox = store.add_learner(s, "Fox", at=T0).id
    engine.dispose()

    def builds() -> list[dict[str, Any]]:
        return [job.options for t in q.page(kind=jobs.VOICE_BUILD, state="queued").items if (job := q.get(t.id))]

    before = builds()  # the server's start-up build
    player.route("GET", "/admin/activity", page(Activity()), once=True)
    q.enqueue(jobs.PLAYER_SYNC, {"full": False})
    assert ran(q).state == "done"
    assert builds() == before  # nothing played: nobody moved, nothing more to voice
    player.route("GET", "/admin/activity", page(Activity(attempts=[answer(fox)])))
    player.route("POST", "/admin/activity/taken", {"dropped": 1})
    q.enqueue(jobs.PLAYER_SYNC, {"full": False})
    assert ran(q).state == "done"
    assert {"after": "learners"} in builds()


def test_a_player_that_cannot_be_reached_stops_the_sync(db_session: Session) -> None:
    http = Http("flashtap-test", min_interval=0, attempts=2, sleep=lambda _s: None)
    away = sync.Player("http://127.0.0.1:9", TOKEN, http=http)  # nothing listens there
    with pytest.raises(HttpError, match="could not be reached"):
        sync.pull(away, db_session)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.mechanics import Mode
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    scoped = [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]
    with (
        native_body.use_template_specs(syn.synthetic_templates_for_modes(scoped)),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        yield


@pytest.fixture(autouse=True)
def _seed_db() -> None:
    from flashtap.mechanics import Mode
    from tests import _synthetic as syn

    scoped = [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]
    specs = syn.synthetic_templates_for_modes(scoped)
    eng = learner_db.open_engine()
    try:
        syn.seed_synthetic_db(eng, templates=list(specs.values()), live_ids=list(specs))
    finally:
        eng.dispose()
