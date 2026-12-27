"""Stand-alone games as an activity (games.py), against a small app standing in for the games server over real HTTP, and
real learner records."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session
from test_engine import (  # its fixtures too: rounds to choose from in every database here
    COUNT,
    T0,
    TITLES,
    G,
    _seed_engine_db,  # noqa: F401
    _synthetic_specs,  # noqa: F401
    answer,
    started,
)
from test_server import client  # noqa: F401

from flashtap import games, settings
from flashtap.engine import sessions
from flashtap.engine.policy import Action, Config
from flashtap.games import GameOut, Played, next_level
from flashtap.learners import store
from flashtap.learners.models import GamePlay, Learner

GAME = "post-island"


class Shelf:
    """The games server: what it was asked for, and how each run has gone."""

    def __init__(self) -> None:
        self.version, self.levels = 5, 38
        self.asked: list[dict[str, Any]] = []
        self.scores: dict[int, list[float | None]] = {}

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.get("/api/games/{slug}/ladder")
        def ladder(slug: str) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            return {"game_slug": slug, "version": self.version, "levels": [str(n) for n in range(self.levels)]}

        @app.post("/api/games/{slug}/runs")
        def post(slug: str, body: dict[str, Any]) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            self.asked.append({"game": slug, **body})
            self.scores[len(self.asked)] = [None] * 5
            return run(len(self.asked))

        @app.get("/api/runs/{run_id}")
        def run(run_id: int) -> dict[str, Any]:
            if run_id not in self.scores:
                raise HTTPException(500, "It is broken.")
            tried = [x for x in self.scores[run_id] if x is not None]
            return {
                "id": run_id,
                "level": self.asked[run_id - 1]["level"],
                "levels": self.levels,
                "ladder_version": self.version,
                "score": round(sum(tried) / len(tried), 2) if tried else None,
                "puzzles": [{"score": x, "done": bool(x)} for x in self.scores[run_id]],
            }

        return app


@pytest.fixture
def shelf(live_app: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Shelf]:
    shelf = Shelf()
    with live_app(shelf.app()) as base:
        monkeypatch.setenv(games.URL_VAR, f"{base}/")
        yield shelf


@pytest.fixture
def owl(db_session: Session) -> str:
    """A learner past the first steps."""
    owl = store.add_learner(db_session, "Owl").id
    for t in started(COUNT):
        store.tell(db_session, owl, store.OverrideIn(skill=t.skill, says="can", observer="parent"), {t.skill}, at=t.at)
    return owl


def sitting(db: Session, learner: str, days: int = 0) -> str:
    config = Config(choices=4, tries=0, max_rounds=20, break_every=0)
    return sessions.start(db, learner, config, at=T0 + timedelta(days=days)).id


def invited(db: Session, session: str, seq: int = 6, played: int = 6, days: int = 0) -> GameOut | None:
    return games.invite(db, session, seq, Action.ROUND, played, G, at=T0 + timedelta(days=days, minutes=5))


def test_a_game_is_offered_once_in_a_session_some_way_in(db_session: Session, shelf: Shelf, owl: str) -> None:
    s = sitting(db_session, owl)
    assert invited(db_session, s, seq=5, played=5) is None
    assert games.invite(db_session, s, 6, Action.BREAK, 6, G) is None
    assert invited(db_session, s, seq=18, played=18) is None  # no room for one
    offer = invited(db_session, s)
    assert offer is not None
    assert (offer.game, offer.state, offer.url) == (GAME, "offered", None)
    assert invited(db_session, s) == offer  # the same decision, asked for again
    assert invited(db_session, s, seq=7, played=7) is None
    assert shelf.asked == []  # nothing is made until it is wanted


def test_a_game_waits_for_the_first_steps_the_setting_and_a_server(
    db_session: Session, shelf: Shelf, owl: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fox = store.add_learner(db_session, "Fox").id
    assert invited(db_session, sitting(db_session, fox)) is None
    s = sitting(db_session, owl)
    settings.SETTINGS.save({"games_every": "0"})
    assert invited(db_session, s) is None
    settings.SETTINGS.save({"games_every": "1"})
    with monkeypatch.context() as m:
        m.delenv(games.URL_VAR)
        assert invited(db_session, s) is None
        assert games.standings(db_session, owl) == []
        with pytest.raises(KeyError, match="no game"):
            games.open_for(db_session, owl, GAME)
    assert invited(db_session, "0" * 32) is None
    assert invited(db_session, s) is not None


def test_a_no_skips_the_next_session(db_session: Session, shelf: Shelf, owl: str) -> None:
    s = sitting(db_session, owl)
    offer = invited(db_session, s)
    assert offer is not None
    assert games.decline(db_session, offer.id).state == "declined"
    assert games.decline(db_session, offer.id).state == "declined"
    assert invited(db_session, s) is None  # a reload does not ask again
    with pytest.raises(store.Conflict, match="turned down"):
        games.start(db_session, offer.id)
    assert invited(db_session, sitting(db_session, owl, days=1), days=1) is None
    again = invited(db_session, sitting(db_session, owl, days=2), days=2)
    assert again is not None
    games.start(db_session, again.id)
    with pytest.raises(store.Conflict, match="has been started"):
        games.decline(db_session, again.id)
    assert invited(db_session, sitting(db_session, owl, days=3), days=3) is not None


def test_the_score_moves_the_level_and_the_player_is_not_the_learner(
    db_session: Session, shelf: Shelf, owl: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(games.PAGE_VAR, "/game/")

    def go(*scores: float | None) -> GameOut:
        play = games.start(db_session, games.open_for(db_session, owl, GAME).id)
        assert play.run is not None
        assert play.url == f"/game/games/{GAME}?run={play.run}&from=flashtap"
        assert games.start(db_session, play.id) == play  # the same run
        shelf.scores[play.run] = list(scores)
        over = games.end(db_session, play.id)
        assert games.end(db_session, play.id) == over
        return over

    assert games.standings(db_session, owl)[0].model_dump(include={"level", "levels", "plays", "last_score"}) == {
        "level": 1,
        "levels": None,
        "plays": 0,
        "last_score": None,
    }
    assert go(1, 1, 1, 0.8, 1).score == 0.96
    assert go(1, 1, None, None, None).level == 3  # two up; and too few tried here to say anything
    assert go(0.4, 0, 0.6, 0.4, 1).level == 3
    assert go(None, None, None, None, None).level == 2
    (at,) = games.standings(db_session, owl)
    assert (at.level, at.levels, at.plays, at.last_score) == (2, 38, 4, 0.48)
    assert at.last_played is not None
    (player,) = {x["player"] for x in shelf.asked}
    assert player != owl
    rows = store.games_of(db_session, owl)
    assert [(x.tried, x.finished) for x in rows] == [(5, True), (2, False), (5, False), (0, False)]
    db_session.execute(delete(Learner).where(Learner.id == owl))
    assert db_session.query(GamePlay).count() == 0


@pytest.mark.parametrize(
    ("played", "level"),
    [
        ([], 1),
        ([Played(5, 1, 38, 1.0)], 3),
        ([Played(5, 1, 38, 1.0), Played(5, 3, 38, 0.85)], 5),
        ([Played(5, 3, 38, 0.6)], 3),
        ([Played(5, 3, 38, 0.6), Played(5, 3, 38, 0.9)], 4),
        ([Played(5, 1, 38, 0.1)], 1),
        ([Played(5, 38, 38, 1.0)], 38),
        ([Played(4, 10, 19, 0.6)], 20),  # as far through the levels as before
    ],
)
def test_next_level(played: list[Played], level: int) -> None:
    assert next_level(played, 5, 38) == level


def test_one_left_open_is_read_before_the_next(db_session: Session, shelf: Shelf, owl: str) -> None:
    left = games.start(db_session, games.open_for(db_session, owl, GAME).id)
    assert left.run is not None
    shelf.scores[left.run] = [1, 1, 1, 1, None]
    assert games.start(db_session, games.open_for(db_session, owl, GAME).id).level == 3


def test_a_games_server_that_fails_leaves_the_offer_as_it_was(db_session: Session, shelf: Shelf, owl: str) -> None:
    offer = games.open_for(db_session, owl, GAME)
    with pytest.raises(store.Conflict, match="not been started"):
        games.end(db_session, offer.id)
    play = games.start(db_session, offer.id)
    shelf.scores.clear()
    with pytest.raises(games.Unreachable, match="500"):
        games.end(db_session, play.id)
    assert store.games_of(db_session, owl)[0].ended_at is None
    with pytest.raises(KeyError, match="was offered"):
        games.start(db_session, "0" * 32)


def test_a_game_takes_the_place_of_two_rounds_and_the_session_still_replays(
    db_session: Session, shelf: Shelf, owl: str
) -> None:
    config = Config(choices=4, tries=0, max_rounds=9, break_every=0)
    s = sessions.start(db_session, owl, config, at=T0).id
    at, played = T0, 0
    for seq in range(20):
        n = sessions.next_decision(db_session, s, seq, G, TITLES, at=at)
        if n.action is Action.END:
            break
        offer = games.invite(db_session, s, seq, n.action, n.rounds_played, G, at=at)
        assert (offer is not None) == (seq == 3)
        if offer is not None:
            games.start(db_session, offer.id, at=at)
        answer(db_session, n, owl, right=seq % 2 == 0, at=at)
        played += 1
        at += timedelta(seconds=30)
    assert played == 7
    out = sessions.evaluate(db_session, sessions.ReplayIn(learner_id=owl), G)
    assert (out.reproduced, out.differences) == (out.decisions, [])


def test_the_games_over_http(client: Any, shelf: Shelf, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    assert client.get(f"/api/v1/learners/{fox}/games").json()[0]["level"] == 1
    offer = client.post(f"/api/v1/learners/{fox}/games/{GAME}")
    assert (offer.status_code, offer.json()["state"]) == (201, "offered")
    assert client.post(f"/api/v1/learners/{fox}/games/chess").status_code == 404
    url = f"/api/v1/games/{offer.json()['id']}"
    assert client.post(f"{url}/start").json()["state"] == "playing"
    assert client.post(f"{url}/end").json()["state"] == "over"
    no = client.post(f"/api/v1/learners/{fox}/games/{GAME}").json()["id"]
    assert client.post(f"/api/v1/games/{no}/decline").json()["state"] == "declined"
    later = client.post(f"/api/v1/learners/{fox}/games/{GAME}").json()["id"]
    monkeypatch.setenv(games.URL_VAR, "http://127.0.0.1:9")
    assert client.post(f"/api/v1/games/{later}/start").status_code == 503
    export = client.get(f"/api/learners/{fox}/export").json()
    assert [g["score"] for g in export["games"]] == [None, None, None]
    # A browser that can draw a game says so; with too few rounds played there is none yet.
    s = client.post("/api/v1/sessions", json={"learner_id": fox}).json()["id"]
    assert client.post(f"/api/v1/sessions/{s}/next", json={"seq": 0, "games": True}).json()["game"] is None
