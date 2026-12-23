"""What the Flashtap player recorded, imported into the one log (docs/player.md, "One log, two players").

The player (a Cloudflare Worker) plays journeys Flashtap made for it and keeps two kinds of record until the sync
collects them: the rounds answered, and its moves along the journey. Both come here as one `Activity` file.

- **Answers** land as ordinary attempts (`store.record`, asked "player"), so every estimate, replay, export and report
  covers both players with nothing else to change. Flashtap judges each one again from its rebuilt round, as it does a
  browser's: the player's own judgement (`player_correct`) only drove what the learner saw then. Where the two differ,
  Flashtap's stands, the round is logged as it would have gone (`_as_flashtap_saw_it`), and the import names the
  attempt, since the player judged it with a wrong key.
- **Moves** (step up or down, skip, topic done, restart, repeat, clip missing) go in `player_events`: evidence about
  the path for the nightly job that plans the next journey, never about a skill.

Every record carries the player's own id, so a file imported twice (a sync retried after it failed halfway) lands
once: the same record again is a duplicate; a different one under a used id is refused, as an event once logged is
never rewritten. One bad record, a malformed one included (`Records`), is refused alone and named in the report; the rest still land, so the player can
drop what was taken and keep the refused for a person to look at.
"""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from flashtap.learners import store
from flashtap.learners.models import Attempt, Learner, PlayerEvent, utc
from flashtap.learners.store import Conflict, IdOrNone, IdText, Move
from flashtap.mechanics import Mode

FORMAT = "flashtap-player-activity@1"


class PlayerAttempt(store.AttemptIn):
    """One round answered on the player: the browser's attempt, with what the player judged it at the time."""

    player_correct: bool


class PathEvent(BaseModel):
    """One move the player made along a learner's journey."""

    event_id: str = IdText
    learner_id: str = IdText
    session_id: str = IdText
    journey_id: str = IdText
    kind: Move
    mode: Mode | None = None  # the topic's kind of round
    step_from: int | None = Field(default=None, ge=0)
    step_to: int | None = Field(default=None, ge=0)
    attempt_id: str | None = IdOrNone  # the answer that led to it (a step, a skill skipped, a repeat's round)
    rule: dict[str, Any] = Field(default_factory=dict[str, Any])  # the step rule's settings, as the journey gave them
    detail: dict[str, Any] = Field(default_factory=dict[str, Any])  # e.g. {"line": ...} for a clip that failed
    at: AwareDatetime


class Activity(BaseModel):
    """`flashtap player import`: what the player recorded since the last sync collected it."""

    format: Literal["flashtap-player-activity@1"] = FORMAT
    attempts: list[PlayerAttempt] = Field(default_factory=list[PlayerAttempt])
    events: list[PathEvent] = Field(default_factory=list[PathEvent])


class Refused(BaseModel):
    event_id: str
    reason: str


class Imported(BaseModel):
    """What an import did: the ids the player may now drop (`taken`), and what it should keep and show a person."""

    attempts: int  # new attempts logged
    events: int  # new moves logged
    duplicates: int  # records already logged, unchanged
    taken: list[str]  # every id now in the log (new or duplicate): the player drops these
    refused: list[Refused]  # not logged, with why; the player keeps them
    disagreed: list[str]  # attempts the player judged otherwise than Flashtap (Flashtap's judgement stands)

    @property
    def clean(self) -> bool:
        return not self.refused and not self.disagreed


def _same(old: PlayerEvent, e: PathEvent) -> bool:
    sent = (e.learner_id, e.session_id, e.journey_id, e.kind.value, e.mode, e.step_from, e.step_to, e.attempt_id)
    kept = (old.learner_id, old.session_id, old.journey_id, old.kind, old.mode, old.step_from, old.step_to)
    return (
        sent == (*kept, old.attempt_id)
        and (e.rule, e.detail) == (old.rule, old.detail)
        and utc(old.at) == e.at.astimezone(UTC)
    )


def _event(db: Session, e: PathEvent, received: datetime) -> bool:
    """Log one move: True when new, False when it was already logged as it is. Raises Conflict or KeyError."""
    old = db.get(PlayerEvent, e.event_id)
    if old is not None:
        if not _same(old, e):
            raise Conflict(
                f"Event {e.event_id} is already logged with different contents; an event is never rewritten."
            )
        return False
    if db.get(Learner, e.learner_id) is None:
        raise KeyError(f"No learner {e.learner_id}")
    db.add(
        PlayerEvent(
            event_id=e.event_id,
            learner_id=e.learner_id,
            session_id=e.session_id,
            journey_id=e.journey_id,
            kind=e.kind.value,
            mode=e.mode.value if e.mode is not None else None,
            step_from=e.step_from,
            step_to=e.step_to,
            attempt_id=e.attempt_id,
            rule=e.rule,
            detail=e.detail,
            at=e.at.astimezone(UTC),
            received_at=received,
        )
    )
    db.commit()
    return True


def _reason(err: Exception) -> str:
    return err.args[0] if isinstance(err, KeyError) and err.args else str(err)


class Records(BaseModel):
    """An activity file read loosely: its envelope checked, each record left to be checked on its own, so one record
    the player wrote badly (a `tries` of 0, a time with no zone) is refused alone instead of stopping the whole file
    and every record after it on each sync. `flashtap player import` reads files this way."""

    format: Literal["flashtap-player-activity@1"] = FORMAT
    attempts: list[dict[str, Any]] = Field(default_factory=list[dict[str, Any]])
    events: list[dict[str, Any]] = Field(default_factory=list[dict[str, Any]])


def _id(raw: dict[str, Any]) -> str:
    named = raw.get("event_id")
    return named if isinstance(named, str) else "(no event_id)"


def _invalid(err: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'record'}: {e['msg']}" for e in err.errors())


def _as_flashtap_saw_it(db: Session, a: PlayerAttempt) -> tuple[store.AttemptIn, bool]:
    """The attempt to log, and whether Flashtap judges its first answer otherwise than the player did.

    The player's tries and outcome follow its own verdict: a wrong answer it cheered ends after one try "right", and a
    right one it refused goes on to more tries. Flashtap's verdict stands, so where the two differ the round is logged
    as it would have gone, one try, "right" or "missed", which keeps the first answer (the only evidence a skill
    gets) and drops what came after a wrong key. Logged already, the stored verdict is used: the packs may have moved
    on since, so the round may no longer rebuild."""
    sent = store.AttemptIn.model_validate(a.model_dump(exclude={"player_correct"}))
    old = db.get(Attempt, a.event_id)
    if old is not None:
        right = old.first_correct
    else:
        from flashtap.templates import native_body

        bind = db.get_bind()
        with native_body.use_engine_if_unscoped(lambda: bind if isinstance(bind, Engine) else bind.engine):
            right = store.first_right(sent)[1]
    if right == a.player_correct:
        return sent, False
    return sent.model_copy(update={"tries": 1, "outcome": "right" if right else "missed"}), True


def import_activity(db: Session, activity: Activity | Records, at: datetime | None = None) -> Imported:
    """Log the player's answers and moves; see the module's docstring for what lands and what is refused."""
    records = activity if isinstance(activity, Records) else Records.model_validate(activity.model_dump(mode="json"))
    new_attempts = new_events = duplicates = 0
    taken: list[str] = []
    refused: list[Refused] = []
    disagreed: list[str] = []
    answers: list[PlayerAttempt] = []
    moves: list[PathEvent] = []
    for raw in records.attempts:
        try:
            answers.append(PlayerAttempt.model_validate(raw))
        except ValidationError as err:
            refused.append(Refused(event_id=_id(raw), reason=_invalid(err)))
    for raw in records.events:
        try:
            moves.append(PathEvent.model_validate(raw))
        except ValidationError as err:
            refused.append(Refused(event_id=_id(raw), reason=_invalid(err)))
    for a in sorted(answers, key=lambda x: x.presented_at):  # in the order played, as a browser sends them
        if a.asked != "player":
            refused.append(Refused(event_id=a.event_id, reason="a player attempt is asked 'player'"))
            continue
        try:
            sent, otherwise = _as_flashtap_saw_it(db, a)
            ack = store.record(db, sent, at)
        except (ValueError, KeyError, Conflict) as err:
            db.rollback()
            refused.append(Refused(event_id=a.event_id, reason=_reason(err)))
            continue
        taken.append(a.event_id)
        if ack.duplicate:
            duplicates += 1
        else:
            new_attempts += 1
        if otherwise:
            disagreed.append(a.event_id)
    for e in sorted(moves, key=lambda x: x.at):
        try:
            logged = _event(db, e, at or store.now())
        except (KeyError, Conflict) as err:
            db.rollback()
            refused.append(Refused(event_id=e.event_id, reason=_reason(err)))
            continue
        taken.append(e.event_id)
        if logged:
            new_events += 1
        else:
            duplicates += 1
    return Imported(
        attempts=new_attempts,
        events=new_events,
        duplicates=duplicates,
        taken=taken,
        refused=refused,
        disagreed=disagreed,
    )
