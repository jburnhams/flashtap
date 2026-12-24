"""The sync between Flashtap and its player (docs/player.md, "Sync"): Flashtap calls out to the Worker's `/admin/*`
routes, so nothing on the owner's server is exposed.

- **Pull** (every hour): the player's activity, page by page, into the one log (`activity.import_activity`), then the
  ids Flashtap took, so the Worker drops them. A record Flashtap refused is not taken: it stays on the Worker, is
  tried again at the next pull and is named in each report until a person looks at it.
- **Push** (each night, after a pull, so the plan sees the day's answers): every learner (id and nickname), the clips
  the Worker lacks, then each learner's next journey. A journey with a line that has no generated clip is not sent
  (`Clips.ready`): the learner plays yesterday's, and the report says why. The Worker swaps a journey in at the
  learner's next visit, never in the middle of one.

The Worker's address and token come from the environment (`FLASHTAP_PLAYER_URL`, `FLASHTAP_PLAYER_TOKEN`), never
from the settings file or the repo: the token signs the sync in, and the address names the owner's own domain.
Requests go through strata-python's `Http` (a write is never replayed; reads and the idempotent writes are retried).
Batches are kept small (`CHUNK`): the Worker answers each within a free plan's limits on work per request.
"""

import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from strata_python.http import Http, HttpError

from flashtap import __version__, talk, voice
from flashtap.engine import model
from flashtap.learners import store
from flashtap.player import activity, journey

URL_VAR = "FLASHTAP_PLAYER_URL"
TOKEN_VAR = "FLASHTAP_PLAYER_TOKEN"  # noqa: S105 - the variable's name, not a token
PAGE = 1000  # records of each kind read per pull request; the Worker allows up to 5000
CHUNK = 100  # ids, files or learners per request: each becomes a D1 statement or an R2 lookup on the Worker


class NotConfigured(RuntimeError):
    """The player's address or token is not in the environment."""


class Player:
    """The Worker's admin routes. `http` is replaceable for a test's stand-in; every call raises `HttpError` when the
    Worker refuses or cannot be reached, so a sync stops where it failed and the next run starts again."""

    def __init__(self, url: str, token: str, http: Http | None = None) -> None:
        self.url = url.rstrip("/")
        self.http = http or Http(
            f"flashtap-sync/{__version__}", min_interval=0, timeout=60, headers={"Authorization": f"Bearer {token}"}
        )

    def _call(self, method: str, path: str, *, idempotent: bool | None = None, **kw: Any) -> Any:
        reply = self.http.request(method, self.url + path, idempotent=idempotent, **kw).raise_for_status()
        return reply.json() if reply.body else None

    def page(self, after: "Cursor | None" = None, limit: int = PAGE) -> "tuple[activity.Records, Cursor]":
        """A page of what the Worker holds, from `after` on, and where the next page starts."""
        at = after or Cursor()
        params = {"limit": limit, "attempts_after": at.attempts, "events_after": at.events}
        raw = self._call("GET", "/admin/activity", params=params)
        return activity.Records.model_validate(raw), Cursor.model_validate(raw.get("after") or {})

    def taken(self, ids: Sequence[str]) -> None:
        for part in _chunks(ids):  # dropping an id twice drops nothing more, so a retry is safe
            self._call("POST", "/admin/activity/taken", json_body={"taken": part}, idempotent=True)

    def learners(self, rows: Sequence[dict[str, Any]]) -> None:
        for part in _chunks(rows):
            self._call("PUT", "/admin/learners", json_body=part)

    def missing_clips(self, files: Sequence[str]) -> list[str]:
        out: list[str] = []
        for part in _chunks(files):
            out += self._call("POST", "/admin/clips/missing", json_body={"files": part}, idempotent=True)["missing"]
        return out

    def put_clip(self, name: str, data: bytes) -> None:
        self._call("PUT", f"/admin/clips/{name}", data=data, headers={"Content-Type": "audio/wav"})

    def put_journey(self, j: journey.Journey) -> None:
        self._call("PUT", f"/admin/journeys/{j.learner_id}", json_body=j.model_dump(mode="json"))


T = TypeVar("T")


def _chunks[T](items: Sequence[T], size: int = CHUNK) -> Iterator[list[T]]:
    for i in range(0, len(items), size):
        yield list(items[i : i + size])


def configured(env: Mapping[str, str] | None = None) -> Player:
    """The player named by the environment, or `NotConfigured` saying which variable is missing."""
    e = os.environ if env is None else env
    url, token = e.get(URL_VAR, "").strip(), e.get(TOKEN_VAR, "").strip()
    lacking = [name for name, v in ((URL_VAR, url), (TOKEN_VAR, token)) if not v]
    if lacking:
        raise NotConfigured(f"Set {' and '.join(lacking)} to sync with the Flashtap player.")
    return Player(url, token)


def is_configured(env: Mapping[str, str] | None = None) -> bool:
    try:
        configured(env)
    except NotConfigured:
        return False
    return True


class Cursor(BaseModel):
    """Where a page of the Worker's activity ended, in each of its tables: the next page starts after it, so records
    Flashtap refused (which stay on the Worker for a person) never hide the ones behind them (Codex on #88)."""

    attempts: int = 0
    events: int = 0


class Pulled(BaseModel):
    """What a pull logged, summed over its pages; `refused` stays on the Worker for a person to look at."""

    attempts: int = 0
    events: int = 0
    duplicates: int = 0
    refused: list[activity.Refused] = Field(default_factory=list[activity.Refused])
    disagreed: list[str] = Field(default_factory=list[str])


class Pushed(BaseModel):
    learners: int = 0
    journeys: list[str] = Field(default_factory=list[str])  # the nicknames whose next journey was sent
    kept: dict[str, str] = Field(default_factory=dict[str, str])  # nickname -> why their journey stays as it was
    clips: int = 0  # clips uploaded (the Worker had the rest)


class Synced(BaseModel):
    pulled: Pulled
    pushed: Pushed | None = None  # a pull alone pushes nothing

    @property
    def clean(self) -> bool:
        """Nothing for a person to look at: every record taken, Flashtap agreeing with each verdict, every journey sent."""
        p = self.pulled
        return not (p.refused or p.disagreed or (self.pushed and self.pushed.kept))


def pull(player: Player, db: Session) -> Pulled:
    """The player's activity into the log, a page at a time from the oldest, each page's taken ids posted back."""
    out = Pulled()
    seen: set[str] = set()
    after = Cursor()
    while True:
        page, after = player.page(after)
        if not (page.attempts or page.events):
            break
        done = activity.import_activity(db, page)
        out.attempts += done.attempts
        out.events += done.events
        out.duplicates += done.duplicates
        out.disagreed += done.disagreed
        out.refused += [r for r in done.refused if r.event_id not in seen]
        seen |= {r.event_id for r in done.refused}
        player.taken(done.taken)
        if len(page.attempts) < PAGE and len(page.events) < PAGE:
            break
    return out


Build = Callable[[Session, str, datetime], journey.Journey]


def build_journey(db: Session, learner_id: str, now: datetime, per_step: int = journey.PER_STEP) -> journey.Journey:
    """A learner's next journey (`flashtap player journey` and the push): the engine's graph and Flashtap's settings,
    the talk and clips on this server, the skills' titles from the packs."""
    from flashtap import content, kindstatus, rounds

    packs = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    return journey.build(
        db,
        learner_id,
        model.graph(),
        journey.config(kindstatus.live_modes(db)),
        now,
        book=talk.Store(voice.home()).read(),
        manifest=voice.Store(voice.home()).read(),
        titles={k.id: k.title for k in packs.skills},
        per_step=per_step,
    )


def push(player: Player, db: Session, now: datetime, *, build: Build = build_journey) -> Pushed:
    """Every learner, then the clips their journeys need, then the journeys whose every line has a clip."""
    out = Pushed()
    rows = store.list_learners(db)
    player.learners([{"id": r.id, "nickname": r.nickname} for r in rows])
    out.learners = len(rows)
    ready: list[journey.Journey] = []
    for r in rows:
        j = build(db, r.id, now)
        if j.clips.ready:
            ready.append(j)
        else:
            out.kept[r.nickname] = f"{len(j.clips.missing)} line(s) have no generated clip yet"
    wanted = sorted({f for j in ready for f in j.clips.files.values()})
    out.clips = upload_clips(player, wanted)
    for j in ready:
        player.put_journey(j)
        out.journeys.append(j.nickname)
    return out


def upload_clips(player: Player, files: Sequence[str], root: Path | None = None) -> int:
    """Upload the clips among `files` that the Worker lacks, from the voice store; the count uploaded. A clip named
    in a journey but gone from the store is an error: the journey was planned from the manifest a moment ago."""
    store_ = voice.Store(root or voice.home())
    paths = {Path(c.file).name: store_.root / c.file for c in store_.read().clips.values()}
    lacking = player.missing_clips(files)
    for name in lacking:
        player.put_clip(name, paths[name].read_bytes())
    return len(lacking)


def sync(player: Player, db: Session, now: datetime, *, full: bool, build: Build = build_journey) -> Synced:
    """A pull, and with `full` a push after it, so the journeys are planned from every answer the player holds."""
    pulled = pull(player, db)
    return Synced(pulled=pulled, pushed=push(player, db, now, build=build) if full else None)


def clear_password(player: Player, db: Session, nickname: str) -> store.LearnerRow:
    """Let a learner's name be claimed again on the player (a forgotten password): the Worker forgets the password
    and the wrong tries against it, and every device signed in as them is signed out. The learner, as Flashtap names them."""
    key = nickname.casefold().strip()
    row = next((r for r in store.list_learners(db) if r.nickname.casefold() == key), None)
    if row is None:
        raise KeyError(f"No learner is called {nickname}.")
    player.learners([{"id": row.id, "nickname": row.nickname, "clear_password": True}])
    return row


def describe(s: Synced) -> list[str]:
    p = s.pulled
    lines = [f"pulled {p.attempts} answer(s) and {p.events} move(s), {p.duplicates} already logged"]
    lines += [f"refused {r.event_id}: {r.reason} (left on the player)" for r in p.refused]
    lines += [f"judged otherwise by the player: {e} (Flashtap's judgement stands)" for e in p.disagreed]
    if s.pushed is not None:
        q = s.pushed
        lines.append(f"pushed {q.learners} learner(s), {len(q.journeys)} journey(s) and {q.clips} new clip(s)")
        lines += [f"kept {name}'s journey: {why}" for name, why in q.kept.items()]
    return lines


__all__ = ["HttpError", "NotConfigured", "Player", "Pulled", "Pushed", "Synced", "configured", "pull", "push", "sync"]
