"""Stand-alone games (strata-game) as an activity beside the rounds: offered, opened at a level Flashtap chooses, and
scored by the game (learning-research `games/flashtap-rounds.md`).

A game is not a round. It lasts a few minutes, touches several skills loosely and tests none, so it is never evidence of
a skill, and doing badly only makes the next one easier. It takes the place of `Game.rounds` rounds of a session.

- **The offer** comes with a decision of the engine (`invite`), before its round: once a session at most, some way in,
  and never for how the rounds went, since an expected reward lowers a young child's interest. The learner may say no;
  then the next session has none. The engine's own decision is untouched, so it replays as it did.
- **The level** is Flashtap's to choose (`next_level`), from the scores before. **The run** is the game's: it makes the
  puzzles, brings back what this player missed, and works out one score from 0 to 1, how much of the level they did by
  themselves. The game knows a learner only by an id made up for that game.
- **The end** is read from the game's server, never taken from the browser. One that is never said to be over (a closed
  tab) is read before the next is started.

Off until `FLASHTAP_GAMES_URL` (the games server's address) is in the environment. `FLASHTAP_GAMES_PAGE` is the address a
browser reaches it at, when that is another one, such as a path behind the same proxy. `Settings.games_every` spaces the
offers out, or stops them.
"""

import os
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from strata_python.http import Http

from flashtap import settings
from flashtap.engine import pathway
from flashtap.engine.model import Graph, fold
from flashtap.engine.policy import MASTERED, Action, Config, GameSlot
from flashtap.learners import store
from flashtap.learners.models import GamePlay, Sitting, utc
from flashtap.learners.store import Conflict, now

URL_VAR, PAGE_VAR = "FLASHTAP_GAMES_URL", "FLASHTAP_GAMES_PAGE"

AFTER = 6  # rounds into a session before a game is offered, or a third of a short one
ENOUGH = 3  # puzzles tried before a score says anything about the level (as strata-game's `runs.py`)
HARDER, SAME = 0.85, 0.5  # a score for going up a level, and for staying


@dataclass(frozen=True)
class Game:
    slug: str  # strata-game's
    title: str
    picture: str
    band: int  # the pathway band a learner has reached before it is offered
    rounds: int  # that it takes the place of


GAMES = {
    g.slug: g
    for g in (
        # Its first levels ask for two or three steps to be counted out, so once the first steps are shown.
        Game("post-island", "Post Island", "noto:postbox", band=1, rounds=2),
    )
}


class Unreachable(Exception):
    """The games server did not answer as it should."""


class GameOut(BaseModel):
    """A game offered to a learner, and where it is up to."""

    id: str
    game: str
    title: str
    picture: str
    state: Literal["offered", "declined", "playing", "over"]
    run: int | None
    url: str | None  # to show in a frame, once started
    level: int | None
    levels: int | None
    score: float | None


class GameStanding(BaseModel):
    """Where a learner is in one game, for the grown-up."""

    game: str
    title: str
    picture: str
    level: int  # the next one
    levels: int | None  # None: not played yet
    plays: int
    last_score: float | None
    last_played: datetime | None


@dataclass(frozen=True)
class Played:
    version: int  # of the game's levels
    level: int
    levels: int
    score: float


def server() -> str:
    return os.environ.get(URL_VAR, "").strip().rstrip("/")


def page() -> str:
    return os.environ.get(PAGE_VAR, "").strip().rstrip("/") or server()


def next_level(played: Sequence[Played], version: int, levels: int) -> int:
    """The level after these, oldest first, on the game's levels as they are now. Someone new goes up by twos until a
    score is less than easy, so that an able learner is not kept in the shallows. When a game's levels have changed
    since, a learner keeps their place on the way through them, not their number."""
    if not played:
        return 1
    last = played[-1]
    level = last.level
    if last.score >= HARDER:
        level += 2 if all(p.score >= HARDER for p in played) else 1
    elif last.score < SAME:
        level -= 1
    if last.version != version:
        level = round(level * levels / last.levels)
    return min(max(level, 1), levels)


def _ask(method: Literal["get", "post"], path: str, **kw: Any) -> dict[str, Any]:
    http = Http("flashtap", min_interval=0, attempts=1, timeout=20)
    url = f"{server()}{path}"
    reply = http.get(url, **kw) if method == "get" else http.post(url, **kw)
    if not reply.ok:
        raise Unreachable(f"The games server answered {reply.status}: {reply.error or reply.text()[:300]}")
    return reply.json()


def _out(x: GamePlay) -> GameOut:
    g = GAMES[x.game]
    state = "over" if x.ended_at else "playing" if x.started_at else "declined" if x.declined_at else "offered"
    return GameOut(
        id=x.id,
        game=x.game,
        title=g.title,
        picture=g.picture,
        state=state,
        run=x.run_id,
        url=f"{page()}/games/{x.game}?run={x.run_id}&from=flashtap" if x.run_id is not None else None,
        level=x.level,
        levels=x.levels,
        score=x.score,
    )


def _plays(db: Session, learner_id: str, game: str) -> list[GamePlay]:
    mine = select(GamePlay).where(GamePlay.learner_id == learner_id, GamePlay.game == game)
    return list(db.scalars(mine.order_by(GamePlay.offered_at, GamePlay.id)))


def _played(plays: Sequence[GamePlay]) -> list[Played]:
    return [
        Played(x.ladder_version, x.level, x.levels, x.score)
        for x in plays
        if x.score is not None and (x.tried or 0) >= ENOUGH and x.ladder_version and x.level and x.levels
    ]


def _new(
    db: Session, learner_id: str, game: Game, at: datetime, session_id: str | None = None, seq: int | None = None
) -> GamePlay:
    before = _plays(db, learner_id, game.slug)
    x = GamePlay(
        id=uuid.uuid4().hex,
        learner_id=learner_id,
        game=game.slug,
        player=before[-1].player if before else uuid.uuid4().hex,
        offered_at=at,
        session_id=session_id,
        seq=seq,
    )
    db.add(x)
    return x


def invite(
    db: Session, session_id: str, seq: int, action: Action, played: int, g: Graph, at: datetime | None = None
) -> GameOut | None:
    """The game that goes before decision `seq` of a session, if one is due: `played` rounds were played before it. The
    same one again when the decision is asked for again, until it is declined or over."""
    if not server():
        return None
    here = db.scalar(select(GamePlay).where(GamePlay.session_id == session_id))
    if here is not None:
        return _out(here) if here.seq == seq and not (here.declined_at or here.ended_at) else None
    sitting = db.get(Sitting, session_id)
    every = settings.games_every()
    if sitting is None or not every or action not in (Action.ROUND, Action.CHOICE):
        return None
    config = Config.model_validate(sitting.config)
    if played < max(1, min(AFTER, config.max_rounds // 3)):
        return None
    learner = sitting.learner_id
    for game in GAMES.values():
        if config.max_rounds - played <= game.rounds or not _due(db, learner, game, every):
            continue
        if _band(db, learner, g) < game.band:
            continue
        store.hold(db, learner)
        if db.scalar(select(GamePlay.id).where(GamePlay.session_id == session_id)) is not None:
            db.rollback()  # the same decision asked for twice at once: the other request made the offer
            return invite(db, session_id, seq, action, played, g, at)
        x = _new(db, learner, game, at or now(), session_id, seq)
        db.commit()
        return _out(x)
    return None


def open_at(db: Session, session_id: str, seq: int) -> GameOut | None:
    """The game already offered before decision `seq` and still to be played or turned down; never a new offer."""
    here = db.scalar(select(GamePlay).where(GamePlay.session_id == session_id))
    if here is None or here.seq != seq or here.declined_at or here.ended_at:
        return None
    return _out(here)


def _band(db: Session, learner_id: str, g: Graph) -> int:
    k = fold(store.events(db, learner_id), g, told=store.told(db, learner_id))
    return pathway.reached(lambda s: k.state(s).seen and k.p(s) >= MASTERED)


def _due(db: Session, learner_id: str, game: Game, every: int) -> bool:
    """Enough sessions since it was last offered, and one more when the answer was no."""
    last = db.scalar(
        select(GamePlay)
        .where(GamePlay.learner_id == learner_id, GamePlay.game == game.slug)
        .order_by(GamePlay.offered_at.desc())
        .limit(1)
    )
    if last is None:
        return True
    since = db.scalar(
        select(func.count())
        .select_from(Sitting)
        .where(Sitting.learner_id == learner_id, Sitting.policy.is_not(None), Sitting.started_at > last.offered_at)
    )
    return (since or 0) >= every + (last.declined_at is not None)


def open_for(db: Session, learner_id: str, slug: str, at: datetime | None = None) -> GameOut:
    """A game a grown-up opens for a learner, outside any session and whatever their band."""
    game = GAMES.get(slug)
    if game is None or not server():
        raise KeyError(f"There is no game {slug} to play here.")
    store.get_learner(db, learner_id)
    x = _new(db, learner_id, game, at or now())
    db.commit()
    return _out(x)


def _get(db: Session, play_id: str) -> GamePlay:
    x = db.get(GamePlay, play_id)
    if x is None:
        raise KeyError(f"No game {play_id} was offered.")
    return x


def decline(db: Session, play_id: str, at: datetime | None = None) -> GameOut:
    x = _get(db, play_id)
    store.hold(db, x.learner_id)
    db.refresh(x)
    if x.started_at is not None:
        db.rollback()
        raise Conflict("This game has been started, so it can no longer be turned down.")
    x.declined_at = x.declined_at or at or now()
    db.commit()
    return _out(x)


def start(db: Session, play_id: str, at: datetime | None = None) -> GameOut:
    """Has the game make a run at the learner's level. Asked again, it is the same run."""
    x = _get(db, play_id)
    if x.declined_at is not None:
        raise Conflict("This game was turned down.")
    if x.run_id is not None:
        return _out(x)
    before = _plays(db, x.learner_id, x.game)
    for left in before:
        if left.run_id is not None and left.ended_at is None:
            end(db, left.id, at)
    ladder = _ask("get", f"/api/games/{x.game}/ladder")
    version, levels = int(ladder["version"]), len(ladder["levels"])
    level = next_level(_played(before), version, levels)
    # No lock is held while the game makes its puzzles, which takes seconds. Two at once leave one run unused.
    db.rollback()
    run = _ask("post", f"/api/games/{x.game}/runs", json_body={"player": x.player, "level": level})
    store.hold(db, x.learner_id)
    db.refresh(x)
    if x.run_id is not None or x.declined_at is not None:
        db.rollback()
        return start(db, play_id, at)
    x.run_id, x.level, x.levels = int(run["id"]), int(run["level"]), int(run["levels"])
    x.ladder_version = int(run["ladder_version"])
    x.started_at = at or now()
    sitting = db.get(Sitting, x.session_id) if x.session_id is not None else None
    if sitting is not None and x.seq is not None:
        config = Config.model_validate(sitting.config)
        slot = GameSlot(seq=x.seq, rounds=GAMES[x.game].rounds)
        sitting.config = config.model_copy(update={"games": [*config.games, slot]}).model_dump()
    db.commit()
    return _out(x)


def end(db: Session, play_id: str, at: datetime | None = None) -> GameOut:
    """The game is over, or left: reads how it went from the games server, once."""
    x = _get(db, play_id)
    if x.run_id is None:
        raise Conflict("This game has not been started.")
    if x.ended_at is not None:
        return _out(x)
    run_id = x.run_id
    db.rollback()
    run = _ask("get", f"/api/runs/{run_id}")
    store.hold(db, x.learner_id)
    db.refresh(x)
    if x.ended_at is None:
        x.tried = sum(p["score"] is not None for p in run["puzzles"])
        x.finished = all(p["done"] for p in run["puzzles"])
        x.score = run["score"]
        x.ended_at = at or now()
    db.commit()
    return _out(x)


def standings(db: Session, learner_id: str) -> list[GameStanding]:
    """Every game there is to play here, and where the learner is in each. None where there is no games server."""
    store.get_learner(db, learner_id)
    out: list[GameStanding] = []
    for g in GAMES.values() if server() else ():
        plays = [x for x in _plays(db, learner_id, g.slug) if x.started_at is not None]
        scored = _played(plays)
        last = scored[-1] if scored else None
        out.append(
            GameStanding(
                game=g.slug,
                title=g.title,
                picture=g.picture,
                level=next_level(scored, last.version, last.levels) if last else 1,
                levels=last.levels if last else None,
                plays=len(plays),
                last_score=last.score if last else None,
                last_played=utc(plays[-1].started_at) if plays and plays[-1].started_at else None,
            )
        )
    return out
