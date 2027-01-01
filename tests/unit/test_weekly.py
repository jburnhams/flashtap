"""The weekly report (engine/weekly.py): counted from the sets, the made rounds, the picker's log and the answers."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from flashtap import cli
from flashtap.engine import made, madereview, picker, weekly
from flashtap.learners import store
from tests.unit.test_picker import (  # pyright: ignore[reportPrivateUsage]
    _answer,
    _db,
    _learner,
    _next,
    _session,
    _set,
    client,  # noqa: F401 - the fixture
)


def _play(c: TestClient, learner: str, rights: list[bool]) -> None:
    session = _session(c, learner)
    for seq, right in enumerate(rights):
        _answer(c, learner, _next(c, session, seq), right)


def test_a_week_of_play_is_counted(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:  # noqa: F811
    learner = _learner(client)
    ids = _set(client, learner, floor=12)  # enough left to play once a kind is withdrawn
    with _db(client) as db:
        rows = made.rounds_of(db, made.current(db, learner).id)  # pyright: ignore[reportOptionalMemberAccess]
        for r in rows:
            r.review = madereview.DUE
        db.commit()
    with _db(client) as db:
        waiting = madereview.due(db)[0]
        review = madereview.Review(
            template_id=waiting.template_id,
            version=waiting.version,
            rounds=waiting.rounds[:1],
            findings=[madereview.Finding(round="kind", severity="major", title="Two right")],
        )
        withdrawn = madereview.record(db, store.now(), [review]).major
    _play(client, learner, [True, True, False, True])
    _play(client, learner, [True])  # a later sitting: a kind met again counts towards the next sitting
    with _db(client) as db:
        w = weekly.report(db, store.now() + timedelta(minutes=1))
    n = w.night
    assert (n.sets_good, n.sets_failed, n.made, n.carried) == (1, 0, len(ids), 0)
    assert n.wanted >= n.made
    assert (n.played, n.shown_unreviewed) == (5, 5)  # every round was still due when it was played
    assert n.dropped_by_review == withdrawn > 0
    assert n.reviewed == {"major": withdrawn}
    assert w.picked == 5
    assert sum(b.n for b in w.bands) == 5
    inside = [b for b in w.bands if b.n]
    assert all(b.predicted is not None and b.low <= b.predicted <= b.high for b in inside)
    assert sum(round((b.right or 0) * b.n) for b in inside) == 4
    with _db(client) as db:  # a review kept after the play does not take the round out of the count
        played = next(r for r in made.rounds_of(db, made.current(db, learner).id, made.PLAYED))  # pyright: ignore[reportOptionalMemberAccess]
        played.review, played.reviewed_at = madereview.CLEAN, store.now()
        db.commit()
        assert weekly.report(db, store.now() + timedelta(minutes=1)).night.shown_unreviewed == 5
    (fox,) = w.learners
    assert (fox.nickname, fox.answers) == ("Fox", 5)
    assert list(fox.days.values()) == [0.8]
    assert fox.days_near_target == 1
    assert len(fox.new_skills) >= 1
    assert fox.on_stuck == 0
    assert 0 <= fox.next_sitting_right <= fox.next_sitting <= 1
    assert w.share("on_stuck") == 0
    assert not w.not_built
    text = "\n".join(weekly.lines(w))
    assert f"made {len(ids)}" in text
    assert "Fox: " in text
    assert "shown unreviewed 5" in text
    assert cli.main(["rounds", "report", "--days", "1"]) == 0
    assert "The night job" in capsys.readouterr().out
    assert cli.main(["rounds", "report", "--json"]) == 0
    assert weekly.Weekly.model_validate_json(capsys.readouterr().out).picked == 5


def test_an_empty_week_and_the_bands(client: TestClient) -> None:  # noqa: F811
    _learner(client, "Owl")
    with _db(client) as db:
        w = weekly.report(db, store.now())
    assert (w.picked, w.night.played, w.share("on_known"), w.next_sitting()) == (0, 0, None, None)
    assert "no day to read" in "\n".join(weekly.lines(w))
    bands = weekly._bands([(0.2, False), (0.7, True), (0.7, False), (1.0, True)])  # pyright: ignore[reportPrivateUsage]
    assert [b.n for b in bands] == [1, 0, 2, 0, 1]
    assert (bands[2].predicted, bands[2].right) == (pytest.approx(0.7), 0.5)
    assert w.target == picker.TARGET


def test_a_failed_night_is_named(client: TestClient) -> None:  # noqa: F811
    learner = _learner(client)
    with _db(client) as db:
        from flashtap.engine import model
        from flashtap.engine.policy import Config

        out = made.make(
            db,
            learner,
            model.graph(),
            Config(choices=4, tries=0, live=[]),
            store.now(),
            factor=2,
            floor=6,
            shares=made.parse_shares(made.DEFAULT_SHARES),
        )
        assert out.status != made.GOOD
        w = weekly.report(db, store.now() + timedelta(minutes=1))
    assert (w.night.sets_good, w.night.sets_failed) == (0, 1)
    assert w.night.failed_reasons


@pytest.mark.parametrize("days", [0, -3, weekly.MAX_DAYS + 1, 1_000_000])
def test_days_out_of_range_are_refused_in_words(
    client: TestClient,  # noqa: F811
    capsys: pytest.CaptureFixture[str],
    days: int,
) -> None:
    assert cli.main(["rounds", "report", "--days", str(days)]) == 2
    assert f"not {days}" in capsys.readouterr().err
    with _db(client) as db, pytest.raises(ValueError, match="days must be between"):
        weekly.report(db, store.now(), days=days)


def test_the_longest_report_can_be_worked_out(client: TestClient) -> None:  # noqa: F811
    with _db(client) as db:
        assert weekly.report(db, store.now(), days=weekly.MAX_DAYS).night.made == 0
