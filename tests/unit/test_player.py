"""flashtap.player.activity: the Flashtap player's answers and moves land in the one log, once, judged by Flashtap."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from flashtap import cli, rounds
from flashtap.learners import db as learner_db
from flashtap.learners import store
from flashtap.learners.models import Attempt, PlayerEvent
from flashtap.learners.store import Move
from flashtap.mechanics import Mode
from flashtap.player.activity import Activity, PathEvent, PlayerAttempt, import_activity

T0 = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
SESSION = "5e5510000000000000000000000000aa"
JOURNEY = "10a1e10000000000000000000000000b"
RULE = {"up_after": 1, "down_after": 2}


def answer(learner: str, *, seed: int = 1, right: bool = True, judged: bool | None = None, n: int = 0) -> PlayerAttempt:
    """A real round answered on the player: right first time, or wrong then right; `judged` is the player's verdict."""
    r = rounds.generate(Mode.COUNTING, 4, seed)
    option = r.answer if right else next(o.id for o in r.options if not o.correct)
    at = T0 + timedelta(minutes=n)
    return PlayerAttempt(
        event_id=uuid.uuid4().hex,
        learner_id=learner,
        session_id=SESSION,
        mode=r.mode,
        version=r.version,
        choices=4,
        seed=seed,
        content=r.content,
        asked="player",
        presented_at=at,
        answered_at=at + timedelta(seconds=3),
        first_answer=store.FirstAnswer(option=option),
        tries=1 if right else 2,
        outcome="right",
        player_correct=right if judged is None else judged,
    )


def move(learner: str, kind: Move = Move.STEP_UP, *, n: int = 0, attempt: str | None = None) -> PathEvent:
    return PathEvent(
        event_id=uuid.uuid4().hex,
        learner_id=learner,
        session_id=SESSION,
        journey_id=JOURNEY,
        kind=kind,
        mode=Mode.COUNTING,
        step_from=1,
        step_to=2,
        attempt_id=attempt,
        rule=RULE,
        at=T0 + timedelta(minutes=n, seconds=4),
    )


@pytest.fixture
def fox(db_session: Session) -> str:
    return store.add_learner(db_session, "Fox", at=T0).id


def count(db: Session, model: type[Attempt] | type[PlayerEvent]) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_answers_land_as_player_attempts_and_moves_as_path_events(db_session: Session, fox: str) -> None:
    a, b = answer(fox), answer(fox, seed=2, right=False, n=1)
    up = move(fox, attempt=a.event_id)
    done = import_activity(db_session, Activity(attempts=[b, a], events=[up]), at=T0 + timedelta(hours=1))
    assert (done.attempts, done.events, done.duplicates, done.refused, done.disagreed) == (2, 1, 0, [], [])
    assert done.taken == [a.event_id, b.event_id, up.event_id]  # answers in the order played, then the moves
    assert done.clean
    row = db_session.get(Attempt, b.event_id)
    assert row is not None
    assert (row.asked, row.first_correct, row.decision_id) == ("player", False, None)
    saved = store.export(db_session, fox, [])
    assert saved.format == "flashtap-learner@8"
    assert [e.event_id for e in saved.events] == [a.event_id, b.event_id]
    assert [(p.kind, p.attempt_id, p.rule, p.step_to) for p in saved.path] == [(Move.STEP_UP, a.event_id, RULE, 2)]
    assert saved.path[0].received_at == T0 + timedelta(hours=1)


def test_a_file_imported_twice_lands_once(db_session: Session, fox: str) -> None:
    activity = Activity(attempts=[answer(fox)], events=[move(fox), move(fox, Move.CLIP_MISSING, n=1)])
    first = import_activity(db_session, activity)
    again = import_activity(db_session, Activity.model_validate_json(activity.model_dump_json()))
    assert (again.attempts, again.events, again.duplicates) == (0, 0, 3)
    assert again.taken == first.taken
    assert (count(db_session, Attempt), count(db_session, PlayerEvent)) == (1, 2)


def test_flashtap_judges_again_and_names_where_the_player_differed(db_session: Session, fox: str) -> None:
    wrong_key = answer(fox, right=False, judged=True)  # the player cheered a wrong answer
    done = import_activity(db_session, Activity(attempts=[wrong_key, answer(fox, seed=3, n=1)]))
    assert done.disagreed == [wrong_key.event_id]
    assert not done.clean
    row = db_session.get(Attempt, wrong_key.event_id)
    assert row is not None
    assert row.first_correct is False


def test_a_bad_record_is_refused_alone_and_the_rest_land(db_session: Session, fox: str) -> None:
    stranger = uuid.uuid4().hex
    kept = move(fox)
    import_activity(db_session, Activity(events=[kept]))
    rewritten = kept.model_copy(update={"step_to": 3})
    not_player = answer(fox, seed=4).model_copy(update={"asked": "offline"})
    engine_round = answer(fox, seed=5).model_copy(update={"decision_id": uuid.uuid4().hex})
    no_such_option = answer(fox, seed=6).model_copy(update={"first_answer": store.FirstAnswer(option="nope")})
    good = answer(fox, seed=7, n=2)
    done = import_activity(
        db_session,
        Activity(
            attempts=[answer(stranger), not_player, engine_round, no_such_option, good],
            events=[move(stranger), rewritten, move(fox, Move.SKIP, n=3)],
        ),
    )
    reasons = {r.event_id: r.reason for r in done.refused}
    assert reasons == {
        done.refused[0].event_id: f"No learner {stranger}: removed, or never added.",
        not_player.event_id: "a player attempt is asked 'player'",
        engine_round.event_id: "a round chosen player, not by the engine, answers no engine decision",
        no_such_option.event_id: "the first answer is not one of this round's options",
        done.refused[4].event_id: f"No learner {stranger}",
        kept.event_id: f"Event {kept.event_id} is already logged with different contents; an event is never rewritten.",
    }
    assert (done.attempts, done.events) == (1, 1)
    assert good.event_id in done.taken
    assert (count(db_session, Attempt), count(db_session, PlayerEvent)) == (1, 2)
    unchanged = db_session.get(PlayerEvent, kept.event_id)
    assert unchanged is not None
    assert unchanged.step_to == 2


def test_deleting_a_learner_removes_their_moves(db_session: Session, fox: str) -> None:
    owl = store.add_learner(db_session, "Owl").id
    import_activity(db_session, Activity(attempts=[answer(fox)], events=[move(fox), move(owl)]))
    store.delete_learner(db_session, fox)
    assert (count(db_session, Attempt), count(db_session, PlayerEvent)) == (0, 1)
    assert store.export(db_session, owl, []).path[0].kind is Move.STEP_UP


def test_an_older_export_reads_with_no_path() -> None:
    saved = {
        "format": "flashtap-learner@7",
        "exported_at": T0.isoformat(),
        "app_version": "0.35.0",
        "learner": {
            "id": "f0f0f0f0",
            "nickname": "Fox",
            "created_at": T0.isoformat(),
            "attempts": 0,
            "last_played": None,
        },
        "sessions": [],
        "events": [],
        "models": [],
        "skills": [],
    }
    assert store.Export.model_validate(saved).path == []


def test_the_cli_imports_a_file_and_exits_1_on_anything_to_look_at(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    engine = learner_db.open_engine()  # the database the command opens, as `learners list` does
    with Session(engine) as s:
        fox = store.add_learner(s, "Fox", at=T0).id
    engine.dispose()
    file = tmp_path / "activity.json"
    good = Activity(attempts=[answer(fox)], events=[move(fox)])
    file.write_text(good.model_dump_json(), encoding="utf-8")
    assert cli.main(["player", "import", str(file)]) == 0
    assert capsys.readouterr().out == "1 answer(s) and 1 move(s) logged, 0 already logged\n"
    assert cli.main(["player", "import", str(file), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["duplicates"] == 2
    bad = answer(fox, seed=2, right=False, judged=True, n=1)
    stray = move(uuid.uuid4().hex, n=1)
    file.write_text(Activity(attempts=[bad], events=[stray]).model_dump_json(), encoding="utf-8")
    assert cli.main(["player", "import", str(file)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "1 answer(s) and 0 move(s) logged, 0 already logged",
        f"refused {stray.event_id}: No learner {stray.learner_id}",
        f"judged otherwise by the player: {bad.event_id} (Flashtap's judgement stands)",
    ]
