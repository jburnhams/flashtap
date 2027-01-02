"""The held round (engine/held.py): a reload shows the same round, an answer replaces it, a stuck one is left."""

from collections.abc import Iterator
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from strata_python.db.web import database

from flashtap import settings
from flashtap.engine import held, sessions
from flashtap.engine.policy import Action, Config
from flashtap.learners import store
from flashtap.learners.models import Decision, HeldRound, Sitting
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import native_body, split_candidate_key
from tests import _synthetic as syn


@pytest.fixture
def client(db_env: str) -> Iterator[TestClient]:
    specs = syn.synthetic_templates_for_modes([Mode.COUNTING, Mode.COLOURS, Mode.SHAPES])
    syn.seed_synthetic_db(
        create_engine(db_env), templates=list(specs.values()), live_ids=list(specs), include_overlays=False
    )
    with native_body.use_template_specs(specs), TestClient(create_app()) as c:
        yield c


def _learner(client: TestClient) -> str:
    return client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]


def _start(client: TestClient, learner: str) -> dict[str, Any]:
    return client.post("/api/v1/sessions", json={"learner_id": learner}).json()


def _next(client: TestClient, session: str, seq: int) -> dict[str, Any]:
    r = client.post(f"/api/v1/sessions/{session}/next", json={"seq": seq})
    assert r.status_code == 200, r.text
    return r.json()


def _answer(client: TestClient, learner: str, d: dict[str, Any]) -> None:
    r = d["round"]
    first = {"option": next(o["id"] for o in r["options"] if not o["correct"])}
    body = {k: r[k] for k in ("mode", "version", "content", "choices", "seed", "level")}
    now = store.now().isoformat()
    sent = client.post(
        "/api/attempts",
        json=body
        | {"event_id": f"e-{d['id']}"[:36], "learner_id": learner, "session_id": d["session_id"], "asked": "next"}
        | {"presented_at": now, "answered_at": now, "first_answer": first, "tries": 1, "outcome": "missed"}
        | {"decision_id": d["id"]},
    )
    assert sent.status_code == 200, sent.text


def test_reloads_show_the_same_round_until_it_is_answered(client: TestClient) -> None:
    learner = _learner(client)
    first = _start(client, learner)
    assert first["resume"] is None
    d = _next(client, first["id"], 0)
    for _ in range(2):
        again = _start(client, learner)
        assert again["id"] == first["id"]
        assert again["resume"]["seq"] == 0
        assert again["resume"]["next"]["round"] == d["round"]
        assert again["resume"]["last"] is False
    _answer(client, learner, d)
    assert _start(client, learner)["resume"] is None


def test_the_round_made_after_an_answer_is_held(client: TestClient) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    _answer(client, learner, _next(client, session, 0))
    after = _next(client, session, 1)
    resumed = _start(client, learner)["resume"]
    assert resumed["seq"] == 1
    assert resumed["next"]["id"] == after["id"]


def test_a_round_reloaded_five_times_is_left_on_the_sixth(client: TestClient) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)
    for _ in range(held.LOADS):
        assert _start(client, learner)["id"] == session
    fresh = _start(client, learner)
    assert fresh["id"] != session
    assert fresh["resume"] is None
    assert fresh["config"]["broken"] == [d["round"]["mode"]]
    assert _next(client, fresh["id"], 0)["round"]["mode"] != d["round"]["mode"]


def test_the_end_of_a_session_makes_the_next_ones_first_round(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASHTAP_SESSION_ROUNDS", "1")
    learner = _learner(client)
    session = _start(client, learner)["id"]
    _answer(client, learner, _next(client, session, 0))
    assert _next(client, session, 1)["action"] == "end"
    ahead = _start(client, learner)
    assert ahead["id"] != session
    assert ahead["resume"]["seq"] == 0


def test_a_held_round_from_an_old_session_is_its_last(client: TestClient, db_env: str) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    _next(client, session, 0)
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        info, broken = held.resume(db, learner, lambda _d, _c: True, at=store.now() + timedelta(days=1))
        assert broken == []
        assert info is not None
        assert info.resume is not None
        assert info.resume.last
        client.delete(f"/api/learners/{learner}")
        db.expire_all()
        assert db.scalar(select(HeldRound)) is None


def test_moving_on_before_the_answer_arrives_keeps_the_round_until_it_does(client: TestClient) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    first = _next(client, session, 0)
    second = _next(client, session, 1)  # the browser went on: its answer is still on the way
    assert _start(client, learner)["resume"]["next"]["id"] == first["id"]
    _answer(client, learner, first)
    assert _start(client, learner)["resume"]["next"]["id"] == second["id"]


def test_the_first_showing_of_a_round_made_ahead_is_not_a_reload(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASHTAP_SESSION_ROUNDS", "1")
    learner = _learner(client)
    session = _start(client, learner)["id"]
    _answer(client, learner, _next(client, session, 0))
    _next(client, session, 1)
    ahead = _start(client, learner)
    for _ in range(held.LOADS):
        assert _start(client, learner)["id"] == ahead["id"]
    assert _start(client, learner)["id"] != ahead["id"]


def test_a_round_made_ahead_has_its_whole_session_when_first_opened(client: TestClient) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    _next(client, session, 0)
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        held.ahead(db, learner)
        info, _ = held.resume(db, learner, lambda _d, _c: True, at=store.now() + timedelta(days=1))
        assert info is not None
        assert info.resume is not None
        assert not info.resume.last


def test_a_kind_taken_back_is_not_shown_again(client: TestClient) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        config = Config.model_validate(db.get_one(Sitting, session).config)
        mode = d["round"]["mode"]
        assert sessions.playable(db, d["id"], config, None)
        live = config.model_copy(update={"live": [mode]})
        assert not sessions.playable(db, d["id"], live, [])


def test_a_kind_put_on_hold_is_neither_shown_again_nor_chosen(client: TestClient) -> None:
    """The owner, 2027-01-01: "hold all with issues now and future until fixed". The list stopped only the night job, and
    a held kind was still played as the engine's own round."""
    learner = _learner(client)
    session = _start(client, learner)["id"]
    first = _next(client, session, 0)
    mode = first["round"]["mode"]
    settings.SETTINGS.save({"made_hold": f"stories,{mode}"})
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        config = Config.model_validate(db.get_one(Sitting, session).config)
        assert not sessions.playable(db, first["id"], config, None)  # a reload leaves it
    for seq in range(1, 7):  # and the session already begun stops choosing it
        d = _next(client, session, seq)
        shown = [d["round"]] if d["round"] else [o["round"] for o in d["offers"] or []]
        assert mode not in [r["mode"] for r in shown if r]
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        on_hold = db.get_one(Sitting, session).config["held"]
        assert mode in on_hold
        assert "story_order" in on_hold  # a group's built-in kinds
    assert on_hold[mode] == 1  # from the decision after, so the first replays with its own kind still open
    config = Config(choices=3, tries=1, held=on_hold)
    assert mode not in config.as_at(0).held
    assert config.as_at(1) is config


def test_a_session_that_offered_a_choice_of_two_is_not_resumed(client: TestClient) -> None:
    """Play no longer draws the choice (the owner, 2027-01-01: "neither is useful"), so a session planned with it,
    which could offer one at any decision, gives way to a new one when the page loads."""
    learner = _learner(client)
    session = _start(client, learner)["id"]
    _next(client, session, 0)
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        sitting = db.get_one(Sitting, session)
        sitting.config = {**(sitting.config or {}), "choice_every": 5}
        db.commit()
    again = _start(client, learner)
    assert again["id"] != session
    assert again["resume"] is None
    assert again["config"]["choice_every"] == 0
    assert again["config"]["broken"] == []  # the round held was not at fault


def test_mixed_says_so_when_everything_is_on_hold(client: TestClient) -> None:
    settings.SETTINGS.save({"made_hold": "*"})
    r = client.get("/api/round", params={"mode": "mixed"})
    assert r.status_code == 400
    assert "on hold" in r.json()["detail"]
    assert client.get("/api/round", params={"mode": "counting"}).status_code == 200  # by name, to see if it is mended


def test_a_round_that_moves_on_while_being_checked_is_checked_again(client: TestClient, db_env: str) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)
    checked: list[str] = []

    def playable(decision_id: str, _config: Config) -> bool:
        checked.append(decision_id)
        if len(checked) == 1:  # another request answers it and holds the next one meanwhile
            _answer(client, learner, d)
            _next(client, session, 1)
        return True

    with Session(create_engine(db_env)) as db:
        info, _ = held.resume(db, learner, playable)
    assert info is not None
    assert info.resume is not None
    assert info.resume.seq == 1
    assert checked == [d["id"], info.resume.next.id]


def test_an_answer_is_kept_when_the_hold_cannot_move_on(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> bool:
        raise RuntimeError("no")

    monkeypatch.setattr(held, "settle", broken)
    learner = _learner(client)
    _answer(client, learner, _next(client, _start(client, learner)["id"], 0))


def test_there_is_nothing_to_settle_mark_or_pick_without_a_held_round(client: TestClient, db_env: str) -> None:
    learner = _learner(client)
    with Session(create_engine(db_env)) as db:
        held.ahead(db, learner)
        held.picked(db, learner, "0" * 32, 0, 0)
        assert not held.settle(db, learner, lambda *_: pytest.fail("nothing to build"))
        assert db.scalar(select(HeldRound)) is None


def test_an_older_session_that_ends_leaves_a_newer_ones_round(client: TestClient, db_env: str) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)
    with Session(create_engine(db_env)) as db:
        other = SimpleNamespace(session_id="0" * 32, seq=5, action=Action.END)
        held.keep(db, learner, cast("sessions.Next", other))
        db.commit()
        row = db.get_one(HeldRound, learner)
        assert row.payload["id"] == d["id"]


def test_a_late_answer_after_the_session_ended_makes_the_next_ones_round(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASHTAP_SESSION_ROUNDS", "1")
    learner = _learner(client)
    session = _start(client, learner)["id"]
    first = _next(client, session, 0)
    assert _next(client, session, 1)["action"] == "end"
    _answer(client, learner, first)
    ahead = _start(client, learner)
    assert ahead["id"] != session
    assert ahead["resume"]["seq"] == 0


def test_a_failure_making_the_next_round_ahead_does_not_fail_the_request(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("no")

    monkeypatch.setenv("FLASHTAP_SESSION_ROUNDS", "1")
    monkeypatch.setattr(held, "ahead", broken)
    learner = _learner(client)
    session = _start(client, learner)["id"]
    _answer(client, learner, _next(client, session, 0))
    assert _next(client, session, 1)["action"] == "end"


def test_a_held_round_of_another_shape_is_dropped(client: TestClient, db_env: str) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)
    with Session(create_engine(db_env)) as db:
        db.get_one(HeldRound, learner).payload = {"id": d["id"]}
        db.commit()
        assert held.resume(db, learner, lambda _d, _c: True) == (None, [])
        assert db.scalar(select(HeldRound)) is None


def test_a_round_answered_while_being_checked_is_not_shown(client: TestClient, db_env: str) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)

    def playable(_decision_id: str, _config: Config) -> bool:
        _answer(client, learner, d)
        return True

    with Session(create_engine(db_env)) as db:
        assert held.resume(db, learner, playable) == (None, [])


def test_the_kinds_a_held_decision_shows() -> None:
    offers = [SimpleNamespace(mode="a"), SimpleNamespace(mode="b")]
    template = SimpleNamespace(candidate_key=None, template_id="t")
    made = [
        (SimpleNamespace(offers=offers, picked=None), ["a", "b"]),
        (SimpleNamespace(offers=offers, picked=1), ["b"]),
        (SimpleNamespace(offers=None, round=None, template_round=template), ["t"]),
        (SimpleNamespace(offers=None, round=None, template_round=None), []),
    ]
    for out, kinds in made:
        assert held._modes(cast("sessions.Next", out)) == kinds  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(
    ("status", "trial", "version_on_trial", "run", "can"),
    [
        ("retired", False, None, None, False),
        ("live", True, "other", 1, False),
        ("live", True, "same", 2, False),
        ("live", True, "same", 1, True),
    ],
)
def test_whether_an_earlier_decision_can_still_be_played(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    status: str,
    trial: bool,
    version_on_trial: str | None,
    run: int | None,
    can: bool,
) -> None:
    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        made = store.logged(db.get_one(Decision, d["id"]))
        assert made.mode is not None
        tid = made.template_id or split_candidate_key(made.mode)[0]
        version = made.version if version_on_trial == "same" else -1
        spec = SimpleNamespace(generator=SimpleNamespace(ref="flashtap.native@1"))  # what the hold list reads
        template = SimpleNamespace(
            id=tid,
            key=tid,
            dynamic_skills=False,
            status=status,
            trial_version=version,
            trial_meta={"run_id": run},
            spec=spec,
        )
        monkeypatch.setattr(sessions, "load_runtime_templates", lambda *_, **__: {tid: template})
        monkeypatch.setattr(sessions, "is_trial_rationale", lambda _: trial)
        monkeypatch.setattr(sessions, "_build_for", lambda *_, **__: None)
        slot = SimpleNamespace(template_id=tid, version=made.version, run_id=1)
        config = Config.model_validate(db.get_one(Sitting, session).config)
        config = config.model_copy(update={"trial_candidates": [slot]})
        assert sessions.playable(db, d["id"], config, None) is can


def test_a_decision_that_is_gone_or_will_not_build_cannot_be_played(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object, **__: object) -> None:
        raise ValueError("no such round")

    learner = _learner(client)
    session = _start(client, learner)["id"]
    d = _next(client, session, 0)
    with Session(database(client.app).engine()) as db:  # pyright: ignore[reportArgumentType]
        config = Config.model_validate(db.get_one(Sitting, session).config)
        assert not sessions.playable(db, "0" * 32, config, None)
        monkeypatch.setattr(sessions, "_build_for", broken)
        assert not sessions.playable(db, d["id"], config, None)
