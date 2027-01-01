"""What play decides about a template on watch (`engine/watch.py`)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from strata_python.db.web import database
from strata_python.templates.store import TemplateStore

from flashtap import cli, kindstatus, voice
from flashtap.engine import made, model, watch, weekly
from flashtap.engine.policy import Config
from flashtap.engine.watch import Standing
from flashtap.learners import store
from flashtap.learners.models import TEMPLATES, Attempt, MadeRound, Tombstone
from flashtap.mechanics import Mode
from tests.unit.test_picker import CLEAN, MODES, SHARES, _db, _learner, _play, _session, _watch_set
from tests.unit.test_picker import watched as watched  # the four live kinds and a ready draft, `colours_new`

NEW = "colours_new"


def test_clearly_above_chance_is_the_binomial_tail() -> None:
    assert watch.clearly_above(9, 15, 1 / 3)
    assert not watch.clearly_above(8, 15, 1 / 3)
    assert watch.clearly_above(12, 15, 0.5)
    assert not watch.clearly_above(11, 15, 0.5)
    assert not watch.clearly_above(0, 0, 0.25)
    assert not watch.clearly_above(0, 15, 0.25)
    assert watch.clearly_above(1, 15, 0.0)
    assert not watch.clearly_above(15, 15, 1.0)
    assert not watch.clearly_above(184, 1100, 1 / 6)  # a long undecided tally: no overflow
    assert watch.clearly_above(230, 1100, 1 / 6)


def test_the_verdict_on_a_standing() -> None:
    assert watch.verdict(Standing(NEW, 1, 5, 0, 0.25)) is None  # too few to pull
    assert watch.verdict(Standing(NEW, 1, 6, 1, 0.25)) == watch.PULLED
    assert watch.verdict(Standing(NEW, 1, 6, 2, 0.25)) is None
    assert watch.verdict(Standing(NEW, 1, 14, 14, 0.25)) is None  # too few to go live
    assert watch.verdict(Standing(NEW, 1, 15, 8, 0.25)) == watch.LIVE
    assert watch.verdict(Standing(NEW, 1, 15, 6, 0.25)) is None  # above chance, not clearly
    assert watch.verdict(Standing(NEW, 1, 15, 3, 0.25)) == watch.PULLED
    assert watch.verdict(Standing(NEW, 1, 15, 5, sum([1 / 3] * 15) / 15)) == watch.PULLED  # at chance, as floats sum


def _engine(client: TestClient):
    return database(client.app).engine()  # pyright: ignore[reportArgumentType]


def _status(client: TestClient, tid: str = NEW) -> str:
    row = TemplateStore(_engine(client), TEMPLATES).get_template(tid)
    assert row is not None
    return row.status


def _played_on_watch(client: TestClient) -> str:
    """A learner who has played a whole set, its three rounds on watch answered right."""
    learner = _learner(client)
    _watch_set(client, learner)
    with _db(client) as db:  # making the set started the three weeks
        assert [(e.event, e.template_id) for e in watch.events(db)] == [(watch.ENTERED, NEW)]
        assert watch.note_entered(db, store.now()) == []
    _play(client, learner, _session(client, learner), range(20))
    return learner


def test_a_template_on_watch_is_made_live_by_its_first_answers(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _played_on_watch(watched)
    engine = _engine(watched)
    with _db(watched) as db:
        assert watch.on_watch(db, engine) == {NEW: 1}
        (s,) = watch.standings(db, {NEW: 1}).values()
        assert (s.answers, s.right, s.chance, s.left_out) == (3, 3, 0.5, 0)
        marked = select(MadeRound.id).where(MadeRound.template_id == NEW, MadeRound.watch)
        assert db.scalars(marked).all()  # the rounds already in the set carry the watch mark
        assert watch.standings(db, {}) == {}
        assert watch.standings(db, {"shapes": 1})["shapes"].answers == 0  # never made on watch
        assert watch.settle(engine, db, store.now()) == {
            watch.LIVE: [],
            watch.PULLED: [],
            watch.WAITS: [],
        }  # three answers decide nothing
    assert cli.main(["rounds", "watch"]) == 0
    assert f"{NEW}@1: 3 of 3 right" in capsys.readouterr().out
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)  # three of three at two tiles is one run of guessing in eight
    assert cli.main(["rounds", "watch", "--settle"]) == 0
    out = capsys.readouterr().out
    assert f"live: {NEW}" in out
    assert "Nothing is on watch." in out
    assert _status(watched) == "live"
    with _db(watched) as db:
        assert watch.on_watch(db, engine) == {}
        assert not db.scalars(marked).all()  # cleared on the same rows, or play would refuse them now it is live
        (event,) = [e for e in watch.events(db) if e.event == watch.LIVE]
        assert event.counts == {"answers": 3, "right": 3, "chance": 0.5, "left_out": 0}
        w = weekly.report(db, store.now() + timedelta(minutes=1))
        assert (w.made_live, w.pulled, w.not_this, w.watch_overdue) == ([NEW], {}, 0, [])
        assert f"made live by play: {NEW}" in "\n".join(weekly.lines(w))


def test_a_template_doing_no_better_than_chance_is_pulled_and_not_made_again(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = _played_on_watch(watched)
    other = _learner(watched, "Owl")
    _watch_set(watched, other)  # rounds of the template still waiting in another learner's set
    engine = _engine(watched)
    monkeypatch.setattr(watch, "PULL_ANSWERS", 3)
    with _db(watched) as db:
        db.execute(update(Attempt).where(Attempt.mode.like(f"{NEW}%")).values(first_correct=False))
        db.commit()
        assert watch.settle(engine, db, store.now()) == {watch.LIVE: [], watch.PULLED: [NEW], watch.WAITS: []}
        assert watch.pulled_at(db) == {NEW: 1}
        waiting = db.scalars(select(MadeRound.state).where(MadeRound.template_id == NEW, MadeRound.learner_id == other))
        assert set(waiting) == {made.WITHDRAWN}
        w = weekly.report(db, store.now() + timedelta(minutes=1))
        assert w.pulled == {NEW: watch.AT_CHANCE}
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        again = made.make(
            db, learner, model.graph(), config, store.now() + timedelta(days=1), factor=2, floor=20, shares=SHARES,
            pictures=lambda _: True,
        )  # fmt: skip
        assert (again.status, again.watch) == (made.GOOD, 0)
    assert _status(watched) == "draft"
    with _db(watched) as db:
        assert not watch.pull(engine, db, "colours", store.now(), reason="x")  # a live template is not pulled


def test_not_this_withdraws_the_rounds_and_pulls_a_template_on_watch(
    watched: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    engine = _engine(watched)
    TemplateStore(engine, TEMPLATES).set_status(NEW, "reviewed")
    with _db(watched) as db:
        done = watch.not_this(engine, db, NEW, store.now(), note="the picture is wrong")
        assert done == {"template_id": NEW, "pulled": True, "withdrawn": 0, "version": 1}
        kinds = [(e.event, e.reason, e.note) for e in watch.events(db)]
        assert (watch.PULLED, watch.BY_A_GROWN_UP, "the picture is wrong") in kinds
        assert weekly.report(db, store.now() + timedelta(minutes=1)).not_this == 1
        with pytest.raises(KeyError, match="no template"):
            watch.not_this(engine, db, "nothing", store.now())
    assert _status(watched) == "draft"
    played = _play(watched, learner, _session(watched, learner), range(17))
    assert not any("on_watch" in d["rationale"] for d in played)
    assert cli.main(["rounds", "not-this", "nothing"]) == 1
    assert "no template" in capsys.readouterr().err
    assert cli.main(["rounds", "not-this", "shapes", "--note", "x" * 501]) == 1  # refused before anything is changed
    assert "at most 500 characters" in capsys.readouterr().err
    assert cli.main(["rounds", "not-this", "shapes", "--note", "too easy"]) == 0
    assert "shapes: " in capsys.readouterr().out
    assert _status(watched, "shapes") == "live"


def test_three_weeks_on_watch_lifts_the_limit_of_three_a_night(watched: TestClient) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    engine = _engine(watched)
    with _db(watched) as db:
        assert watch.overdue(db, engine, store.now() + timedelta(days=20)) == {}
        later = store.now() + timedelta(days=22)
        assert list(watch.overdue(db, engine, later)) == [NEW]
        ((s, since, late),) = watch.rows(db, _engine(watched), later)
        assert (s.template_id, since is not None, late) == (NEW, True, True)
        assert weekly.report(db, later).watch_overdue == [NEW]
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        out = made.make(
            db, learner, model.graph(), config, later, factor=2, floor=20, shares=SHARES, pictures=lambda _: True
        )
        assert out.watch > made.WATCH_PER


def _break_spec(client: TestClient, pool: str | None = None, audio: bool = False, **changed: object) -> None:
    with _engine(client).begin() as c:
        (raw,) = c.execute(select(TEMPLATES.versions.c.spec).where(TEMPLATES.versions.c.template_id == NEW)).one()
        spec = json.loads(raw) if isinstance(raw, str) else dict(raw)
        if pool is not None:
            spec["generator"]["params"]["pool"] = pool
        if audio:
            spec["scheduling"]["requires_audio_clips"] = True
        c.execute(
            update(TEMPLATES.versions)
            .where(TEMPLATES.versions.c.template_id == NEW)
            .values(spec=json.dumps(spec | changed))
        )


def test_a_template_that_no_longer_passes_the_publish_checks_is_pulled_not_made_live(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _played_on_watch(watched)
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)
    _break_spec(watched, pool="no_such_pool")
    with _db(watched) as db:
        assert watch.settle(_engine(watched), db, store.now()) == {watch.LIVE: [], watch.PULLED: [NEW], watch.WAITS: []}
        assert [e.reason for e in watch.events(db) if e.event == watch.PULLED] == [watch.NOT_VERIFIED]


def test_a_template_that_cannot_be_settled_stays_on_watch(watched: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _played_on_watch(watched)
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)
    _break_spec(watched, params={})  # a spec the store cannot read
    with _db(watched) as db:
        assert watch.settle(_engine(watched), db, store.now()) == {watch.LIVE: [], watch.PULLED: [], watch.WAITS: []}
        assert watch.on_watch(db, _engine(watched)) == {NEW: 1}


def test_a_struck_answer_is_left_out_and_an_open_board_is_held_to_a_fifth(watched: TestClient) -> None:
    _played_on_watch(watched)
    with _db(watched) as db:
        first = db.scalars(select(Attempt).where(Attempt.mode.like(f"{NEW}%"))).first()
        assert first is not None
        db.add(Tombstone(event_id=first.event_id, reason="someone else was playing", at=store.now()))
        first_options = first.options
        db.execute(update(Attempt).where(Attempt.mode.like(f"{NEW}%")).values(options=0))
        db.commit()
        (s,) = watch.standings(db, {NEW: 1}).values()
        assert (s.answers, s.left_out, s.chance, first_options) == (2, 1, watch.OPEN_CHANCE, 2)


def test_a_template_whose_clips_are_not_made_yet_waits_on_watch(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _played_on_watch(watched)
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)
    _break_spec(watched, audio=True)
    engine = _engine(watched)
    with _db(watched) as db:
        waits = watch.settle(engine, db, store.now(), voice_store=voice.Store(tmp_path))
        assert waits == {watch.LIVE: [], watch.PULLED: [], watch.WAITS: [NEW]}
        assert watch.on_watch(db, engine) == {NEW: 1}
        # without a voice store the clips are not asked for, as for a publish with none
        assert watch.settle(engine, db, store.now())[watch.LIVE] == [NEW]
    assert _status(watched) == "live"


def test_answers_to_an_older_version_decide_nothing_about_a_newer_one(watched: TestClient) -> None:
    _played_on_watch(watched)
    engine = _engine(watched)
    with _db(watched) as db:
        assert not watch.pull(engine, db, NEW, store.now(), reason=watch.AT_CHANCE, version=7)
        assert watch.pulled_at(db) == {}


def test_not_this_leaves_a_draft_that_was_never_made_ready_to_go_on_watch(watched: TestClient) -> None:
    engine = _engine(watched)
    with _db(watched) as db:
        done = watch.not_this(engine, db, NEW, store.now())
        assert done == {"template_id": NEW, "pulled": False, "withdrawn": 0, "version": None}
        assert watch.pulled_at(db) == {}
    assert _status(watched) == "draft"
    _watch_set(watched, _learner(watched))  # still made on watch


def test_a_pulled_template_s_played_rounds_do_not_come_back(watched: TestClient) -> None:
    learner = _played_on_watch(watched)
    with _db(watched) as db:
        assert watch.not_this(_engine(watched), db, NEW, store.now())["pulled"]
    again = _play(watched, learner, _session(watched, learner), range(6))  # the set goes round
    assert not any("on_watch" in d["rationale"] for d in again)


def test_the_night_job_settles_the_templates_on_watch_before_it_makes_the_sets(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flashtap import jobs
    from flashtap.server.app import job_queue

    learner = _played_on_watch(watched)
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)
    monkeypatch.setenv("FLASHTAP_MADE_FLOOR", "20")
    q = job_queue(watched.app)  # pyright: ignore[reportArgumentType]
    asked = q.enqueue(jobs.ROUNDS_MAKE, {})
    # Only this kind is run: the other jobs a server start queues (the voice build, the sync) are not this test's,
    # and run in the test's own process they took its worker down on Windows.
    only = {jobs.ROUNDS_MAKE: jobs.HANDLERS[jobs.ROUNDS_MAKE]}
    while (step := q.step(only)) is not None and step.id != asked:
        pass  # a night job queued beside it runs first
    job = q.get(asked)
    assert job is not None
    assert (job.state, job.error) == ("done", None), job.error
    assert job.result["watch"] == {watch.LIVE: [NEW], watch.PULLED: [], watch.WAITS: []}
    assert _status(watched) == "live"
    with _db(watched) as db:  # tonight's set weighs it as a live template: none of its rounds is on watch
        current = made.current(db, learner)
        assert current is not None
        rows = made.rounds_of(db, current.id)
        assert not any(r.watch for r in rows)


def test_a_template_published_by_hand_meanwhile_is_not_published_over(watched: TestClient) -> None:
    _played_on_watch(watched)
    engine = _engine(watched)
    TemplateStore(engine, TEMPLATES).publish(NEW, 1)
    with _db(watched) as db:
        assert watch._go_live(engine, db, Standing(NEW, 1, 15, 15, 0.5), store.now(), None) is None  # pyright: ignore[reportPrivateUsage]
        assert [e.event for e in watch.events(db)] == [watch.ENTERED]
        assert watch.overdue(db, engine, store.now() + timedelta(days=30)) == {}  # live: no longer on watch


def test_the_record_of_a_step_is_written_again_when_its_commit_fails(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _played_on_watch(watched)
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)
    engine = _engine(watched)
    failed: list[int] = []
    with _db(watched) as db:
        commit, note = db.commit, watch._note  # pyright: ignore[reportPrivateUsage]
        noted: list[str] = []

        def noting(*args: object, **more: object) -> None:
            noted.append(str(args[3]))
            note(*args, **more)  # pyright: ignore[reportArgumentType]

        def once() -> None:  # the commit of the record itself fails the first time, after the store has published
            if not failed and watch.LIVE in noted:
                failed.append(1)
                raise RuntimeError("the connection dropped")
            commit()

        monkeypatch.setattr(watch, "_note", noting)
        monkeypatch.setattr(db, "commit", once)
        assert watch.settle(engine, db, store.now())[watch.LIVE] == [NEW]
        assert failed == [1]
        assert [e.event for e in watch.events(db)] == [watch.ENTERED, watch.LIVE]
        assert not db.scalars(select(MadeRound.id).where(MadeRound.template_id == NEW, MadeRound.watch)).all()
    assert _status(watched) == "live"


def test_a_round_kept_for_a_reload_is_not_shown_again_once_its_template_is_pulled(watched: TestClient) -> None:
    from flashtap.engine import sessions
    from flashtap.learners.models import Decision

    learner = _learner(watched)
    _watch_set(watched, learner)
    played = _play(watched, learner, _session(watched, learner), range(20))
    shown = next(d["id"] for d in played if "on_watch" in d["rationale"])
    other = next(d["id"] for d in played if "on_watch" not in d["rationale"])
    engine = _engine(watched)
    with _db(watched) as db:
        rows = {i: db.get(Decision, i) for i in (shown, other)}
        assert not any(sessions._pulled_since(db, r) for r in rows.values() if r is not None)  # pyright: ignore[reportPrivateUsage]
        assert watch.not_this(engine, db, NEW, store.now())["pulled"]
        assert sessions._pulled_since(db, rows[shown])  # pyright: ignore[reportPrivateUsage, reportArgumentType]
        assert not sessions._pulled_since(db, rows[other])  # pyright: ignore[reportPrivateUsage, reportArgumentType]
        assert not sessions.playable(db, shown, Config(choices=3, tries=2), None)


def test_not_this_in_the_middle_of_a_check_keeps_the_template_from_going_live(watched: TestClient) -> None:
    _played_on_watch(watched)
    engine = _engine(watched)
    with _db(watched) as db:
        # The grown-up's pull lands after the night job read what is on watch and before it publishes.
        assert watch.pull(engine, db, NEW, store.now(), reason=watch.BY_A_GROWN_UP)
        assert watch._go_live(engine, db, Standing(NEW, 1, 15, 15, 0.5), store.now(), None) is None  # pyright: ignore[reportPrivateUsage]
    assert _status(watched) == "draft"


def test_settling_clears_the_watch_mark_of_a_template_published_by_hand(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    engine = _engine(watched)
    marked = select(MadeRound.id).where(MadeRound.template_id == NEW, MadeRound.watch)
    with _db(watched) as db:
        assert db.scalars(marked).all()
        assert watch.mend(db, engine) == 0  # still a draft: its rounds stay on watch
        TemplateStore(engine, TEMPLATES).publish(NEW, 1)

        def broken(_db: object, _engine: object) -> int:
            raise RuntimeError("no connection")

        with monkeypatch.context() as m:  # a failure to clear them does not stop the night's settling
            m.setattr(watch, "mend", broken)
            assert watch.settle(engine, db, store.now())[watch.LIVE] == []
        assert db.scalars(marked).all()
        watch.settle(engine, db, store.now())
        assert not db.scalars(marked).all()  # or play would refuse the rounds of a live template


# A built-in kind on watch.

KIND = "colours"


def _revised(client: TestClient) -> None:
    """`colours`, a built-in kind, as a never-live draft whose second version has a clean review."""
    saved = TemplateStore(_engine(client), TEMPLATES)
    first = saved.get_version(KIND, 1)
    assert first is not None
    changed = first.spec.model_copy(update={"title": "Colours, mended"})
    saved.save_version(changed)
    with _engine(client).begin() as c:
        t, v = TEMPLATES.templates, TEMPLATES.versions
        c.execute(update(t).where(t.c.id == KIND).values(status="draft", live_version=None))
        c.execute(update(t).where(t.c.id == NEW).values(status="retired"))
        c.execute(update(v).where(v.c.template_id == KIND, v.c.version == 2).values(review_summary=json.dumps(CLEAN)))


def test_a_built_in_kind_goes_on_watch_at_its_stored_version_and_live_by_play(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _revised(watched)
    engine = _engine(watched)
    with _db(watched) as db:
        kindstatus.set_status(db, [Mode(KIND)], "draft")
    learner = _learner(watched)
    _watch_set(watched, learner)
    with _db(watched) as db:
        rows = [r for r in made.rounds_of(db, made.current(db, learner).id) if r.mode == KIND]  # pyright: ignore[reportOptionalMemberAccess]
        assert rows
        # its second version, which the built-in road could not build: it only ever plays the first
        assert all(r.watch and r.version == 2 and "template_round" in r.payload for r in rows)
    played = _play(watched, learner, _session(watched, learner), range(20))
    mine = [d for d in played if d["template_round"] and d["template_round"]["template_id"] == KIND]
    assert len(mine) == made.WATCH_PER
    assert all({"on_watch", "as_stored"} <= set(d["rationale"]) for d in mine)
    again = watched.post(f"/api/v1/sessions/{mine[0]['session_id']}/next", json={"seq": mine[0]["seq"]}).json()
    assert again["template_round"] == mine[0]["template_round"]  # a reload builds the same round
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)
    with _db(watched) as db:
        assert watch.standings(db, {KIND: 2})[KIND].right == 3
        assert watch.settle(engine, db, store.now())[watch.LIVE] == [KIND]
        assert KIND in (kindstatus.live_modes(db) or [])  # its own status is kept in step
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        out = made.make(
            db, learner, model.graph(), config, store.now() + timedelta(days=1), factor=2, floor=20, shares=SHARES,
            pictures=lambda _: True,
        )  # fmt: skip
        rows = [r for r in made.rounds_of(db, out.set_id) if r.mode == KIND]
        assert rows
        assert all(not r.watch and r.version == 2 for r in rows)  # live, and still the version that was watched


def test_a_template_left_on_trial_is_taken_back_to_draft_and_is_on_watch_as_any_ready_draft(
    watched: TestClient,
) -> None:
    engine = _engine(watched)
    TemplateStore(engine, TEMPLATES).start_trial(NEW, 1)
    assert _status(watched) == "trial"
    with _db(watched) as db:
        assert watch.settle(engine, db, datetime(2027, 1, 2, 3, tzinfo=UTC)) == {
            watch.LIVE: [],
            watch.PULLED: [],
            watch.WAITS: [],
        }
    assert _status(watched) == "draft"
    assert watch.release_trials(engine) == []  # none left
    _watch_set(watched, _learner(watched))  # made on watch, with no slot and no draw
    with _db(watched) as db:
        assert watch.on_watch(db, engine) == {NEW: 1}
