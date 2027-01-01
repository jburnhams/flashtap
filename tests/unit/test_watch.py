"""What play decides about a template on watch (`engine/watch.py`)."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from strata_python.db.web import database
from strata_python.templates.store import TemplateStore

from flashtap import cli
from flashtap.engine import made, model, watch, weekly
from flashtap.engine.policy import Config
from flashtap.engine.watch import Standing
from flashtap.learners import store
from flashtap.learners.models import TEMPLATES, Attempt, MadeRound, Tombstone
from tests.unit.test_picker import MODES, SHARES, _db, _learner, _play, _session, _watch_set
from tests.unit.test_picker import watched as watched  # the four live kinds and a ready draft, `colours_new`

NEW = "colours_new"


def test_clearly_above_chance_is_the_binomial_tail() -> None:
    assert watch.clearly_above(9, 15, 1 / 3)
    assert not watch.clearly_above(8, 15, 1 / 3)
    assert watch.clearly_above(12, 15, 0.5)
    assert not watch.clearly_above(11, 15, 0.5)
    assert not watch.clearly_above(0, 0, 0.25)


def test_the_verdict_on_a_standing() -> None:
    assert watch.verdict(Standing(NEW, 1, 5, 0, 0.25)) is None  # too few to pull
    assert watch.verdict(Standing(NEW, 1, 6, 1, 0.25)) == watch.PULLED
    assert watch.verdict(Standing(NEW, 1, 6, 2, 0.25)) is None
    assert watch.verdict(Standing(NEW, 1, 14, 14, 0.25)) is None  # too few to go live
    assert watch.verdict(Standing(NEW, 1, 15, 8, 0.25)) == watch.LIVE
    assert watch.verdict(Standing(NEW, 1, 15, 6, 0.25)) is None  # above chance, not clearly
    assert watch.verdict(Standing(NEW, 1, 15, 3, 0.25)) == watch.PULLED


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
    with _db(client) as db:
        assert watch.note_entered(db, store.now()) == [NEW]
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
        assert watch.standings(db, {}) == {}
        assert watch.standings(db, {"shapes": 1})["shapes"].answers == 0  # never made on watch
        assert watch.settle(engine, db, store.now()) == {
            watch.LIVE: [],
            watch.PULLED: [],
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
        assert watch.settle(engine, db, store.now()) == {watch.LIVE: [], watch.PULLED: [NEW]}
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
        assert done == {"template_id": NEW, "pulled": True, "withdrawn": 0}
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
    assert cli.main(["rounds", "not-this", "shapes", "--note", "too easy"]) == 0
    assert "shapes: " in capsys.readouterr().out
    assert _status(watched, "shapes") == "live"


def test_three_weeks_on_watch_lifts_the_limit_of_three_a_night(watched: TestClient) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    with _db(watched) as db:
        watch.note_entered(db, store.now())
        assert watch.overdue(db, store.now() + timedelta(days=20)) == {}
        later = store.now() + timedelta(days=22)
        assert list(watch.overdue(db, later)) == [NEW]
        ((s, since, late),) = watch.rows(db, _engine(watched), later)
        assert (s.template_id, since is not None, late) == (NEW, True, True)
        assert weekly.report(db, later).watch_overdue == [NEW]
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        out = made.make(
            db, learner, model.graph(), config, later, factor=2, floor=20, shares=SHARES, pictures=lambda _: True
        )
        assert out.watch > made.WATCH_PER


def _break_spec(client: TestClient, pool: str | None = None, **changed: object) -> None:
    with _engine(client).begin() as c:
        (raw,) = c.execute(select(TEMPLATES.versions.c.spec).where(TEMPLATES.versions.c.template_id == NEW)).one()
        spec = json.loads(raw) if isinstance(raw, str) else dict(raw)
        if pool is not None:
            spec["generator"]["params"]["pool"] = pool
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
        assert watch.settle(_engine(watched), db, store.now()) == {watch.LIVE: [], watch.PULLED: [NEW]}
        assert [e.reason for e in watch.events(db) if e.event == watch.PULLED] == [watch.NOT_VERIFIED]


def test_a_template_that_cannot_be_settled_stays_on_watch(watched: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _played_on_watch(watched)
    monkeypatch.setattr(watch, "LIVE_ANSWERS", 3)
    monkeypatch.setattr(watch, "ALPHA", 0.2)
    _break_spec(watched, params={})  # a spec the store cannot read
    with _db(watched) as db:
        assert watch.settle(_engine(watched), db, store.now()) == {watch.LIVE: [], watch.PULLED: []}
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
