"""The held round (engine/held.py): a reload shows the same round, an answer replaces it, a stuck one is left."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from strata_python.db.web import database

from flashtap.engine import held, sessions
from flashtap.engine.policy import Config
from flashtap.learners import store
from flashtap.learners.models import HeldRound, Sitting
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import native_body
from tests import _synthetic as syn


@pytest.fixture
def client(db_env: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("FLASHTAP_CHOICE_EVERY", "0")  # a plain round each time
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
